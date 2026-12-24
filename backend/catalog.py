"""Read-only local inventory and pinned HyperFrames package staging."""
import base64
import ctypes
import hashlib
import http.client
import json
import os
import platform
import subprocess
import sys
import tarfile
import tempfile
import tomllib
from dataclasses import dataclass
from pathlib import Path

from backend.tool_resolver import resolve_tool

PACKAGE = dict(version="0.10.51", license="Apache-2.0", size=9254176,
               source="https://registry.npmjs.org/hyperframes/-/hyperframes-0.10.51.tgz",
               integrity="xisvCo1tConaM5m7MqtyM2opWgg7eKb7BPvj8OTVIERwBkt3tcNC4kaZLrrYHo0fqfvVoBEpw0NXSz+qxfenoA==")


@dataclass(frozen=True)
class Adapter:
    name: str
    source: str
    capability: str = "Tylko wykrywanie CLI"
    requirements: tuple[str,...] = ()

    def report(self):
        paths = {tool:resolve_tool(tool) for tool in (self.name,*self.requirements)}
        missing = [tool for tool,path in paths.items() if not path]
        if self.name=="whisper" and not (Path.home()/".cache/whisper/base.pt").is_file():
            missing.append("base.pt")
        return dict(name=self.name,source=self.source,installed=self.name not in missing,ready=not missing,
                    path=paths[self.name],dependencyPaths={tool:paths[tool] for tool in self.requirements},
                    missing=missing,capability=self.capability,authenticated=None,tested=False)


def catalog(sources):
    descriptions = {
        "claude":("Tekst i planowanie po zgodzie",()),
        "codex":("Tekst i planowanie po zgodzie",()),
        "whisper":("Transkrypcja PL · model lokalny",("ffmpeg",)),
        "ffmpeg":("PNG i wideo",("ffprobe",)),
        "ffprobe":("Metadane filmów",()),
        "hyperframes":("Sceny HTML · Node ≥22.19",("node","ffmpeg","ffprobe","chrome")),
        "chrome":("Przeglądarka do renderowania",()),
        "blender":("Render 3D · Cycles GPU lub CPU",("ffmpeg","ffprobe")),
        "npm":("Kompilacja frontendu",("node",)),
    }
    return [Adapter(name,url,*descriptions.get(name,())).report() for name,url in sources.items()]


def hardware():
    info = dict(os=platform.platform(),cpu=platform.processor() or platform.machine(),
                threads=os.cpu_count(),python=platform.python_version(),ram=None,gpus=[])
    if sys.platform=="win32":
        stats=(ctypes.c_ulonglong*8)()
        stats[0]=64
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(stats):
            info["ram"]=round(stats[1]/2**30,1)
        import winreg
        key=r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
        for i in range(32):
            try:
                with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,key+f"\\{i:04}") as k:
                    name=winreg.QueryValueEx(k,"DriverDesc")[0]
                    try:
                        size=round(winreg.QueryValueEx(k,"HardwareInformation.qwMemorySize")[0]/2**30,1)
                    except (OSError,TypeError):
                        size=None
                    info["gpus"].append(dict(name=name,vram=size))
            except OSError:
                continue
    elif hasattr(os,"sysconf"):
        try:
            info["ram"]=round(os.sysconf("SC_PHYS_PAGES")*os.sysconf("SC_PAGE_SIZE")/2**30,1)
        except (ValueError,OSError):
            pass
    return info


def inventory():
    home=Path.home()
    info=hardware()
    info.update(skills=[],plugins=[],mcp=[],models=[])
    for key,pattern in (("skills",".agents/skills/*/SKILL.md"),("skills",".claude/skills/*/SKILL.md"),
                        ("plugins",".codex/plugins/cache/*/*"),("plugins",".claude/plugins/cache/*/*"),
                        ("models",".cache/whisper/*.pt")):
        try:
            info[key].extend(p.parent.name if key=="skills" else p.name for p in home.glob(pattern))
        except OSError:
            continue
    for filename,key in ((".codex/config.toml","mcp_servers"),(".claude.json","mcpServers")):
        try:
            path=home/filename
            if path.stat().st_size>4_000_000:
                continue
            obj=(tomllib if filename.endswith("toml") else json).loads(path.read_text(encoding="utf-8"))
            if isinstance(obj,dict) and isinstance(obj.get(key),dict):
                info["mcp"].extend(obj[key].keys())
        except (ValueError,OSError):
            continue
    return dict(info,package=PACKAGE)


def versions():
    result={}
    for name in ("node","ffmpeg","ffprobe","blender"):
        exe=resolve_tool(name)
        if not exe:
            continue
        try:
            flag="-version" if name.startswith("ff") else "--version"
            value=subprocess.run([exe,flag],shell=False,timeout=8,capture_output=True,
                                 check=True,encoding="utf-8",errors="replace").stdout.splitlines()[0][:100]
            if name=="node":
                ok=tuple(map(int,value.strip("v").split("."))) >= (22,19,0)
                value+=" · zgodna" if ok else " · wymaga ≥22.19.0"
            result[name]=value
        except (ValueError,OSError,IndexError,subprocess.SubprocessError):
            result[name]="Błąd odczytu wersji"
    return result


def verify(path):
    if path.stat().st_size!=PACKAGE["size"] or hashlib.sha512(path.read_bytes()).digest()!=base64.b64decode(PACKAGE["integrity"]):
        raise ValueError("Niezgodny rozmiar lub SHA-512")
    with tarfile.open(path,"r:gz") as archive:
        manifest=json.load(archive.extractfile("package/package.json"))
        if manifest["name"]!="hyperframes" or any(manifest[k]!=PACKAGE[k] for k in ("version","license")):
            raise ValueError("Niezgodna licencja lub wersja")


def stage(data,progress):
    conn=http.client.HTTPSConnection("registry.npmjs.org",timeout=15)
    target=data/"hyperframes-0.10.51.tgz"
    try:
        conn.request("GET","/hyperframes/-/hyperframes-0.10.51.tgz")
        response=conn.getresponse()
        if response.status!=200:
            raise ValueError(f"npm HTTP {response.status}")
        with tempfile.TemporaryDirectory(dir=data) as tmp:
            path=Path(tmp)/"package.tgz"
            with path.open("wb") as file:
                while chunk:=response.read(65536):
                    file.write(chunk)
                    if file.tell()>PACKAGE["size"]:
                        raise ValueError("Przekroczono rozmiar pakietu")
                    progress["bytes"]=file.tell()
            verify(path)
            path.replace(target)
    finally:
        conn.close()
