"""Use a locally provisioned Remotion runtime with the shared Visual Engine."""
import json
import os
import shutil
from pathlib import Path

from backend import reel_visual
from backend.processes import run_command
from backend.tool_resolver import data_roots, resolve_tool

SOURCE = Path(__file__).with_name("remotion")
PACKAGES = ("remotion", "@remotion/bundler", "@remotion/renderer", "react", "react-dom")


def detect(node=None, chrome=None):
    if configured := os.environ.get("STUDIO_REMOTION_ROOT"):
        roots = [Path(configured).resolve()]
    else:
        roots = [SOURCE.parents[1]/"frontend"]
        for data in data_roots():
            roots.extend(sorted(data.glob("remotion-*"),reverse=True))
            roots.append(data/"remotion")
    best = None
    for root in roots:
        status = inspect_runtime(root,node,chrome)
        if not status["missing"]:
            return status
        if best is None or len(status["missing"])<len(best["missing"]):
            best = status
    return best


def inspect_runtime(root,node,chrome):
    versions, missing = {}, []
    for package in PACKAGES:
        try:
            manifest = json.loads((root/"node_modules"/package/"package.json").read_text(encoding="utf-8"))
            version = manifest["version"]
            if not isinstance(version, str):
                raise ValueError("Invalid package version")
            versions[package] = version
        except (OSError, ValueError, KeyError, TypeError):
            missing.append(package)
    if not missing:
        remotion = versions["remotion"]
        if not remotion.startswith("4.") or any(versions[name] != remotion for name in PACKAGES[1:3]):
            missing.append("Zgodne wersje Remotion 4.x")
    if not node:
        missing.append("Node.js")
    if not chrome:
        missing.append("Chrome")
    return dict(root=root, node=node, chrome=chrome, versions=versions, missing=missing)


def diagnostics():
    status = detect(resolve_tool("node"), resolve_tool("chrome"))
    root = status["root"]
    entry = root/"node_modules"/"@remotion"/"renderer"/"dist"/"index.js"
    dependencies = {"Node.js":status["node"],"Chrome":status["chrome"],
                    "FFmpeg":resolve_tool("ffmpeg"),"FFprobe":resolve_tool("ffprobe")}
    missing = status["missing"]+[name for name in ("FFmpeg","FFprobe") if not dependencies[name]]
    if status["versions"].get("remotion") and not entry.is_file():
        missing.append("Moduł renderera")
    return dict(name="remotion", installed=bool(status["versions"].get("remotion")), authenticated=None,
                tested=False, ready=not missing, version=status["versions"].get("remotion"),
                missing=missing, path=str(entry) if entry.is_file() else None,
                capability="Kompozycje React · render lokalny", source="https://www.remotion.dev/docs/",
                dependencyPaths=dependencies)


def render(scene, folder, runtime, size, fps, preset, subtitles):
    css, markup, script, layers = reel_visual.composition(scene, *size, preset, subtitles, react=True)
    public = folder/"public"
    public.mkdir()
    for layer in layers:
        (folder/layer["file"]).replace(public/layer["file"])
    data = dict(css=css, markup=markup, layers=layers, fps=fps, width=size[0], height=size[1], frames=scene["frames"])
    (folder/"scene-data.js").write_text(
        f"export const data = {json.dumps(data)};\nexport function initialize() {{ {script}\nreturn seek; }}",
        encoding="utf-8")
    for filename in ("scene.jsx","render.cjs"):
        shutil.copyfile(SOURCE/filename, folder/filename)
    run_command([runtime["node"],str(folder/"render.cjs"),str(runtime["root"]),runtime["chrome"]],
                folder,timeout=420)
