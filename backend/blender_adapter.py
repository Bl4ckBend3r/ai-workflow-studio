"""Pass validated scene data to a fixed, local Blender script."""
import json
from pathlib import Path

from backend import reel_fallback, visual_engine
from backend.processes import run_command

SCRIPT = Path(__file__).with_name("blender_scene.py")


def render(scene, folder, tools, size, fps, preset, subtitles):
    visual = scene["visual"]
    colors = visual_engine.CATALOG["palettes"][visual["palette"]]["colors"]
    data = dict(width=size[0],height=size[1],fps=fps,frames=scene["frames"],colors=colors,
                options=visual["blender"],bars=visual["bars"],counter=visual["counter"],
                motion=visual["motion"],safeZones=visual["safeZones"],
                titles=[layer for layer in scene["layers"] if layer["role"]=="text"])
    if data["options"]["template"]=="product":
        data["productImage"] = next((layer["file"] for layer in scene["layers"]
                                     if layer["role"]=="image" and not layer.get("graphic")),None)
    (folder/"scene.json").write_text(json.dumps(data),encoding="utf-8")
    args = [tools["blender"],"--background","--factory-startup","--disable-autoexec",
            "--python-exit-code","1","--python",str(SCRIPT)]
    run_command(args,folder,timeout=420)
    if not all((folder/f"frame-{n:04}.png").is_file() for n in range(1,scene["frames"]+1)):
        raise ValueError("Blender nie dostarczył wszystkich klatek")
    reel_fallback.render(scene,folder,tools["ffmpeg"],size,fps,preset,subtitles,foreground=True)
