"""Populate a storyboard with local ComfyUI images and explicit media bindings."""
import hashlib
import json
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from backend import artifacts, comfyui, image_video, model_manager, reel, storyboard
from backend.processes import Cancelled, check_cancelled


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    style: str = Field(default="", max_length=900)
    production: Literal["fast","quality","premium"] | None = None


MOTION_MODELS = {"quality":"ltxv-2b","premium":"wan22-5b"}
SDXL = next(model for model in model_manager.REGISTRY if model.name=="SDXL Base 1.0")


def load(root, item):
    path = artifacts.locate(root, item)
    if path.stat().st_size > 1_000_000:
        raise ValueError("Storyboard przekracza 1 MB")
    board = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(board, dict) or board.get("version") != 1 or not board.get("scenes"):
        raise ValueError("Podłącz storyboard JSON w wersji 1")
    return board


def seed_for(base, scene_id, variation):
    digest = hashlib.sha256(f"{base}:{scene_id}:{variation}".encode()).digest()
    return int.from_bytes(digest[:8], "big") % 2**53


def populate(root, run_id, node, board, inputs, settings, style, notify, selected=None, *, production=None):
    """Selected IDs apply only to a previously populated board and use its linked images."""
    populated, timeline = storyboard.build(board.get("scenes"), "")
    folder = root / "runs" / run_id / node
    available = {(item["node"], item["id"]): item for item in inputs if item["type"] in ("image", "video")}
    previous = {entry["id"]: entry for entry in board["scenes"]} if selected is not None else {}
    bound = {}
    stills = {}
    client = None

    for entry in populated["scenes"]:
        notify(entry, "pending")
    for entry in populated["scenes"]:
        check_cancelled()
        sid, index = entry["id"], entry["index"]
        try:
            variation = previous.get(sid, entry).get("variation", 0)
            source = entry.get("mediaSource")
            if source or (selected is not None and sid not in selected):
                if selected is None:
                    matches = [item for (name, _), item in available.items() if name == source]
                    if len(matches) != 1:
                        raise ValueError(f"Podłącz jeden obraz lub klip z bloku {source}")
                    item = matches[0]
                else:
                    ref = previous[sid]["visualAsset"]
                    item = available[(ref["node"], ref["id"])]
                reel.local_asset(root, item)
                phase = "preserved"
            else:
                prompt = entry.get("visualPrompt", "")
                if not prompt or not settings.model:
                    raise ValueError("Uzupełnij prompt wizualny sceny i wybierz checkpoint")
                if selected is not None:
                    variation += 1
                params = settings.model_copy(update={
                    "prompt": "\n".join(filter(None, (prompt, style))),
                    "seed": seed_for(settings.seed, sid, variation),
                })
                if client is None:
                    client = comfyui.Client()
                notify(entry, "starting")
                filename = f"scene-{index:02}.png"
                cached = comfyui.generate(params, client, folder, root / "cache" / "comfyui",
                                          lambda phase, position: notify(entry, phase, queue=position),
                                          filename=filename, minimum_vram=SDXL.vram_gib if production else None)
                item = artifacts.describe(root, folder / filename, run_id, node, dict(
                    sceneId=sid, seed=params.seed, model=params.model, cacheHit=cached,
                    streams=[dict(width=params.width, height=params.height)]))
                phase = "cached" if cached else "generated"
            entry["visualAsset"] = {key: item[key] for key in ("id", "node")}
            entry["variation"] = variation
            bound[(item["node"], item["id"])] = item
            stills[sid] = item
            details = {"artifact":item}
            if selected is not None and sid not in selected:
                if ref := previous[sid].get("motionAsset"):
                    clip = available[(ref["node"],ref["id"])]
                    reel.local_asset(root,clip)
                    entry["motionAsset"] = ref
                    bound[(clip["node"],clip["id"])] = clip
                    details["motion"] = clip
                if previous[sid].get("motionFallback"):
                    entry["motionFallback"] = True
            notify(entry, phase, **details)
        except Cancelled:
            raise
        except (ValueError, KeyError, OSError, comfyui.ComfyError) as exc:
            message = str(exc) if isinstance(exc, (ValueError, comfyui.ComfyError)) else "Brak lokalnego pliku sceny"
            notify(entry, "failed", error=message)
            raise ValueError(f"Scena {sid}: {message}") from exc
    model = MOTION_MODELS.get(production)
    if model:
        # Generate all stills first. One or two marked scenes get motion on the same local model.
        motion = [entry for entry in populated["scenes"] if entry.get("motionPrompt") and not entry.get("mediaSource")]
        limit = min(2, max(1,len(populated["scenes"])//2))
        for entry in motion[:limit]:
            sid = entry["id"]
            if selected is not None and sid not in selected:
                continue
            item = stills[sid]
            check_cancelled()
            duration = min(2.0,max(1.0,entry["duration"]))
            width, height = (320,512) if settings.width<settings.height else (
                (512,320) if settings.width>settings.height else (384,384))
            params = image_video.Settings(model=model,prompt=entry["motionPrompt"],duration=duration,
                                          width=width,height=height,steps=10,
                                          seed=seed_for(settings.seed,sid,entry["variation"]))
            filename = f"motion-{entry['index']:02}.mp4"
            try:
                notify(entry,"motion_starting",artifact=item)
                info = image_video.generate(
                    params,client,root,folder,item,
                    lambda phase, position: notify(entry,"motion_"+phase,artifact=item,queue=position),
                    release_retained=True,filename=filename)
                clip = artifacts.describe(root,folder/filename,run_id,node,dict(info,sceneId=sid,model=model))
                entry["motionAsset"] = {key:clip[key] for key in ("id","node")}
                bound[(clip["node"],clip["id"])] = clip
                notify(entry,"motion_cached" if info["cacheHit"] else "motion_generated",artifact=item,motion=clip)
            except Cancelled:
                raise
            except (ValueError,RuntimeError,OSError) as exc:
                entry["motionFallback"] = True
                notify(entry,"motion_fallback",artifact=item,error=str(exc)[:400])
    return populated, timeline, list(bound.values())
