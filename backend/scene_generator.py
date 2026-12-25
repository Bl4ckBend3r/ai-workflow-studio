"""Populate a storyboard with local ComfyUI images and explicit media bindings."""
import hashlib
import json
import tempfile
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from backend import artifacts, comfyui, image_video, model_manager, reel, storyboard, visual_engine
from backend.processes import Cancelled, check_cancelled, run_command
from backend.tool_resolver import resolve_tool


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    style: str = Field(default="", max_length=900)
    production: Literal["fast","quality","premium"] | None = None
    autoCheck: bool = False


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


def check_still(path, seen):
    """Decode even cached PNGs and reject blank or repeated shots."""
    ffmpeg = resolve_tool("ffmpeg")
    if not ffmpeg:
        raise ValueError("Kontrola obrazu wymaga FFmpeg.")
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        raw = Path(tmp)/"shot.rgb"
        run_command([ffmpeg,"-v","error","-xerror","-protocol_whitelist","file","-i",str(path),
                     "-vf","scale=64:64:flags=area","-frames:v","1","-pix_fmt","rgb24",
                     "-f","rawvideo",str(raw)],Path(tmp),timeout=15)
        pixels = raw.read_bytes()
    if len(pixels)!=64*64*3 or max(pixels)<20 or min(pixels)>235:
        raise ValueError("Pusty obraz.")
    if max(max(pixels[i::3])-min(pixels[i::3]) for i in range(3))<12:
        raise ValueError("Jednolity obraz.")
    if any(sum(abs(a-b) for a,b in zip(pixels,other)) < len(pixels)*3 for other in seen):
        raise ValueError("Powtórzone ujęcie.")
    seen.append(pixels)


def verify_motion(image, clip, params):
    """Reject broken decodes and obvious loss of the reference composition."""
    ffmpeg = resolve_tool("ffmpeg")
    if not ffmpeg:
        raise ValueError("Brak FFmpeg do kontroli klipu.")
    width, height, _, count = params.geometry()
    size = 64*64*3
    with tempfile.TemporaryDirectory(dir=clip.parent) as tmp:
        raw = Path(tmp)/"frames.rgb"
        def decode(path, limit):
            run_command([ffmpeg,"-v","error","-xerror","-y","-protocol_whitelist","file","-i",str(path),
                         "-an","-vf",f"scale={width}:{height}:force_original_aspect_ratio=increase,"
                         f"crop={width}:{height},scale=64:64:flags=area","-frames:v",str(limit),
                         "-pix_fmt","rgb24","-f","rawvideo",str(raw)],Path(tmp),timeout=30)
            return raw.read_bytes()
        reference = decode(image,1)
        frames = decode(clip,count+1)
    if len(reference)!=size or len(frames)!=count*size:
        raise ValueError("Niepełny klip wideo.")
    diffs = []
    for start in range(0,len(frames),size):
        frame = frames[start:start+size]
        if max(frame)<20 or min(frame)>235:
            raise ValueError("Pusta klatka wideo.")
        diffs.append(sum(abs(a-b) for a,b in zip(frame,reference))/size)
    # Selective I2V is a small movement over a still, not a cut to a new shot.
    # Prefer the source image when the decoded shot drifts substantially.
    if sum(diffs)/count>30 or max(diffs)>60:
        raise ValueError("Klip utracił zgodność z obrazem źródłowym.")
    if frames[:size]*(count)==frames:
        raise ValueError("Klip zawiera tylko powtórzone klatki.")


def populate(root, run_id, node, board, inputs, settings, style, notify, selected=None, *, production=None, auto_check=False):
    """Selected IDs apply only to a previously populated board and use its linked images."""
    populated, timeline = storyboard.build(board.get("scenes"), "")
    folder = root / "runs" / run_id / node
    available = {(item["node"], item["id"]): item for item in inputs if item["type"] in ("image", "video")}
    previous = {entry["id"]: entry for entry in board["scenes"]} if selected is not None else {}
    bound = {}
    stills = {}
    seen = []
    client = None

    for entry in populated["scenes"]:
        notify(entry, "pending")
    for entry in populated["scenes"]:
        check_cancelled()
        sid, index = entry["id"], entry["index"]
        try:
            variation = previous.get(sid, entry).get("variation", 0)
            source = entry.get("mediaSource")
            mode = visual_engine.production_mode(entry)
            shots = entry.get("direction",{}).get("shots",[])
            for shot in shots:
                for name in (shot.get("reference"),shot.get("foreground")):
                    if not name:
                        continue
                    matches = [item for (block,_),item in available.items() if block==name]
                    if len(matches)!=1:
                        raise ValueError(f"Podłącz jeden obraz lub klip z bloku {name}")
                    item = matches[0]
                    bound[(name,item["id"])] = item
            if shots and all(s.get("reference") for s in shots):
                notify(entry,"preserved")
                continue
            if shots and mode in {"2d","whiteboard","motion","3d"} and not source:
                visual = entry.get("visual",{})
                story = entry.get("narration","")+" "+entry.get("visualPrompt","")
                if not (visual.get("bars") or visual.get("composition",{}).get("process") not in {None,"auto"}
                        or visual_engine.process_for(story) or (mode=="3d" and visual_engine.subject(story))):
                    mode = entry["productionMode"] = "hybrid"
            if not source and mode in {"2d","whiteboard","motion","3d"}:
                if mode=="3d" and not (entry.get("visual",{}).get("bars") or
                         entry.get("visual",{}).get("composition",{}).get("process") not in {None,"auto","data"} or
                         visual_engine.process_for(entry.get("narration","")+" "+entry.get("visualPrompt","")) or
                         visual_engine.subject(entry.get("narration","")+" "+entry.get("visualPrompt",""))):
                    raise ValueError("Wybierz obiekt 3D (liść, planeta, książka, kropla, słońce), wykres lub obraz produktu.")
                notify(entry,"procedural")
                continue
            if mode=="documentary" and not source:
                raise ValueError("Przypisz lokalne nagranie do sceny dokumentalnej.")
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
                if mode=="documentary" and item["type"]!="video":
                    raise ValueError("Scena dokumentalna wymaga filmu.")
                if mode=="comic" and item["type"]!="image":
                    raise ValueError("Komiks wymaga obrazu.")
                if mode=="generative" and item["type"]!="video":
                    raise ValueError("Wybierz klip wideo lub usuń przypisanie, aby wygenerować film.")
                phase = "preserved"
            elif mode=="generative":
                if client is None:
                    client = comfyui.Client()
                model = MOTION_MODELS.get(production,"ltxv-2b")
                params = image_video.TextSettings(model=model,seed=seed_for(settings.seed,sid,variation),
                    prompt="\n".join(filter(None,(entry.get("visualPrompt"),entry.get("motionPrompt"),style))),
                    duration=min(5.,max(1.,entry["duration"])),width=320,height=512,steps=10 if production=="fast" else 20)
                filename = f"scene-{index:02}.mp4"
                info = image_video.generate(params,client,root,folder,None,
                    lambda phase, position: notify(entry,phase,queue=position),release_retained=True,filename=filename)
                item = artifacts.describe(root,folder/filename,run_id,node,dict(info,sceneId=sid,model=model))
                phase = "cached" if info["cacheHit"] else "generated"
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
                for attempt in range(3 if auto_check else 1):
                    try:
                        cached = comfyui.generate(params, client, folder, root / "cache" / "comfyui",
                                                  lambda phase, position: notify(entry, phase, queue=position),
                                                  filename=filename, minimum_vram=SDXL.vram_gib if production else None)
                        if auto_check:
                            check_still(folder/filename, seen)
                        break
                    except (ValueError,RuntimeError) as exc:
                        if not auto_check or attempt==2 or isinstance(exc,Cancelled):
                            raise
                        if isinstance(exc,comfyui.ComfyError) and "PNG" not in str(exc):
                            raise
                        notify(entry,"replacing",error=str(exc))
                        variation += 1
                        params = params.model_copy(update={"seed":seed_for(settings.seed,sid,variation)})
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
        motion = [entry for entry in populated["scenes"] if entry.get("motionPrompt") and not entry.get("mediaSource")
                  and entry["id"] in stills and stills[entry["id"]]["type"]=="image"]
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
                verify_motion(artifacts.locate(root,item),folder/filename,params)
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
