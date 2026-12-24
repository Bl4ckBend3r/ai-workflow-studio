"""Resolve existing local executables for startup, diagnostics and adapters."""
import json
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STARTUP_TOOLS = ("ffmpeg", "ffprobe", "chrome", "node", "npm", "hyperframes")
OVERRIDES = dict(ffmpeg="STUDIO_FFMPEG_PATH", ffprobe="STUDIO_FFPROBE_PATH",
                 chrome="HYPERFRAMES_BROWSER_PATH", node="STUDIO_NODE_PATH", npm="STUDIO_NPM_PATH",
                 blender="STUDIO_BLENDER_PATH", **{"llama-server":"STUDIO_LLAMA_PATH"})


def data_roots():
    custom = os.getenv("STUDIO_DATA_DIR")
    return list(dict.fromkeys([Path(custom).resolve() if custom else ROOT/"studio-data",ROOT/"studio-data"]))


def windows_candidates(name):
    home = Path.home()
    local = Path(os.getenv("LOCALAPPDATA") or home/"AppData"/"Local")
    program_files = [Path(p) for key in ("ProgramW6432","ProgramFiles","ProgramFiles(x86)")
                     if (p := os.getenv(key))]
    if name in ("ffmpeg","ffprobe"):
        exe = name+".exe"
        if name == "ffprobe" and (ffmpeg := resolve_tool("ffmpeg")):
            yield Path(ffmpeg).with_name(exe)
        for folder in dict.fromkeys((local, home/"AppData"/"Local")):
            yield folder/"Microsoft"/"WinGet"/"Links"/exe
            yield from sorted((folder/"Programs"/"FFmpeg").glob(f"*/bin/{exe}"), reverse=True)
            packages = folder/"Microsoft"/"WinGet"/"Packages"
            for vendor in ("Gyan.FFmpeg", "BtbN.FFmpeg"):
                yield from sorted(packages.glob(f"{vendor}*/**/bin/{exe}"), reverse=True)
        for folder in program_files:
            yield folder/"ffmpeg"/"bin"/exe
        if data := os.getenv("ProgramData"):
            yield Path(data)/"chocolatey"/"bin"/exe
        yield home/"scoop"/"shims"/exe
    elif name == "blender":
        for folder in (*program_files, local/"Programs", *data_roots()):
            yield from sorted(folder.glob("Blender Foundation/Blender */blender.exe"),reverse=True)
            yield from sorted(folder.glob("blender-*-windows-x64/blender.exe"),reverse=True)
            yield from sorted(folder.glob("tools/blender-*/blender.exe"),reverse=True)
            yield folder/"blender"/"blender.exe"
    elif name == "llama-server":
        for folder in data_roots():
            yield from sorted(folder.glob("bielik-cuda-*/runtime/llama-server.exe"), reverse=True)
            yield folder/"llama.cpp"/"llama-server.exe"
            yield from sorted(folder.glob("llama-*/llama-server.exe"), reverse=True)
    elif name == "chrome":
        for folder in dict.fromkeys((*program_files,local,home/"AppData"/"Local")):
            yield folder/"Google"/"Chrome"/"Application"/"chrome.exe"
        import winreg
        key = r"Software\Microsoft\Windows\CurrentVersion\App Paths\chrome.exe"
        for hive in (winreg.HKEY_CURRENT_USER,winreg.HKEY_LOCAL_MACHINE):
            try:
                with winreg.OpenKey(hive,key) as entry:
                    yield Path(os.path.expandvars(winreg.QueryValue(entry,None)).strip('"'))
            except OSError:
                continue
    elif name in ("node","npm"):
        exe = "node.exe" if name == "node" else "npm.cmd"
        if name == "npm" and (node := resolve_tool("node")):
            yield Path(node).with_name(exe)
        if nvm := os.getenv("NVM_SYMLINK"):
            yield Path(nvm)/exe
        for folder in dict.fromkeys((*program_files,local/"Programs")):
            yield folder/"nodejs"/exe
        yield home/"scoop"/"shims"/exe
    if name not in ("chrome","npm"):
        yield ROOT/".venv"/"Scripts"/(name+".exe")


def resolve_tool(name: str) -> str | None:
    override = os.getenv(OVERRIDES.get(name, ""), "")
    if override:
        path = Path(override.strip('"')).expanduser()
        if path.is_absolute() and path.is_file():
            return str(path)
    if os.name == "nt":
        commands = ("npm.cmd","npm.exe") if name == "npm" else (name,)
    elif name == "chrome":
        commands = ("google-chrome","google-chrome-stable","chromium","chromium-browser","chrome")
    else:
        commands = (name,)
    for command in commands:
        if found := shutil.which(command):
            return os.path.abspath(found)
    if os.name == "nt":
        for candidate in windows_candidates(name):
            if candidate.is_file():
                return str(candidate)
    elif name == "blender" and sys.platform == "darwin":
        candidate = Path("/Applications/Blender.app/Contents/MacOS/Blender")
        if candidate.is_file():
            return str(candidate)
    elif name == "chrome" and sys.platform == "darwin":
        candidate = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
        if candidate.is_file():
            return str(candidate)
    return None


def tool_environment(*names):
    folders = [str(Path(path).parent) for name in names if (path := resolve_tool(name))]
    return dict(os.environ, PATH=os.pathsep.join([*dict.fromkeys(folders),os.environ.get("PATH","")]))


if __name__ == "__main__":
    print(json.dumps({name:resolve_tool(name) for name in STARTUP_TOOLS}))
