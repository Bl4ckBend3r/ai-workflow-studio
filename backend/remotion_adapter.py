"""Use a locally provisioned Remotion runtime with the shared Visual Engine."""
import json
import os
import shutil
from pathlib import Path

from backend import reel_visual
from backend.processes import run_command
from backend.tool_resolver import resolve_tool

SOURCE = Path(__file__).with_name("remotion")
PACKAGES = ("remotion", "@remotion/bundler", "@remotion/renderer", "react", "react-dom")


def detect(node=None, chrome=None):
    root = Path(os.environ.get("STUDIO_REMOTION_ROOT") or SOURCE.parents[1]/"frontend").resolve()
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
    return dict(name="remotion", installed=not status["missing"], authenticated=None, tested=False,
                missing=status["missing"], path=str(status["root"]) if status["versions"] else None,
                capability="Kompozycje React · render lokalny", source="https://www.remotion.dev/docs/",
                dependencyPaths={"Node.js":status["node"], "Chrome":status["chrome"]})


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
