"""Populate a storyboard with local ComfyUI images and explicit media bindings."""
import hashlib
import json

from pydantic import BaseModel, ConfigDict, Field

from backend import artifacts, comfyui, reel, storyboard
from backend.processes import Cancelled, check_cancelled


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    style: str = Field(default="", max_length=900)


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


def populate(root, run_id, node, board, inputs, settings, style, notify, selected=None):
    """Selected IDs apply only to a previously populated board and use its linked images."""
    populated, timeline = storyboard.build(board.get("scenes"), "")
    folder = root / "runs" / run_id / node
    available = {(item["node"], item["id"]): item for item in inputs if item["type"] in ("image", "video")}
    previous = {entry["id"]: entry for entry in board["scenes"]} if selected is not None else {}
    bound = {}
    client = None

    for entry in populated["scenes"]:
        notify(entry, "pending")
    for entry in populated["scenes"]:
        check_cancelled()
        sid, index = entry["id"], entry["index"]
        try:
            variation = previous.get(sid, {}).get("variation", 0)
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
                                          filename=filename)
                item = artifacts.describe(root, folder / filename, run_id, node, dict(
                    sceneId=sid, seed=params.seed, model=params.model, cacheHit=cached,
                    streams=[dict(width=params.width, height=params.height)]))
                phase = "cached" if cached else "generated"
            entry["visualAsset"] = {key: item[key] for key in ("id", "node")}
            entry["variation"] = variation
            bound[(item["node"], item["id"])] = item
            notify(entry, phase, artifact=item)
        except Cancelled:
            raise
        except (ValueError, KeyError, OSError, comfyui.ComfyError) as exc:
            message = str(exc) if isinstance(exc, (ValueError, comfyui.ComfyError)) else "Brak lokalnego pliku sceny"
            notify(entry, "failed", error=message)
            raise ValueError(f"Scena {sid}: {message}") from exc
    return populated, timeline, list(bound.values())
