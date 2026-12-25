"""Deterministic storyboard: split text or JSON into scenes with individual durations. No AI model."""
import json
import re

from pydantic import BaseModel, Field
from backend.visual_engine import Options, ProductionMode
from backend.director import Direction
from backend.animation import Illustration
from backend.reel_quality import Fixes

MAX_SCENES = 60
MAX_SECONDS = 600
SCENE_ID = r"^[a-zA-Z0-9_-]{1,80}$"


class Scene(BaseModel):
    text: str = Field(min_length=1, max_length=500)
    duration: float = Field(ge=0.5, le=60, allow_inf_nan=False)
    id: str | None = Field(default=None, pattern=SCENE_ID)
    visualPrompt: str = Field(default="", max_length=3000)
    motionPrompt: str = Field(default="", max_length=1500)
    mediaSource: str | None = Field(default=None, pattern=SCENE_ID)
    productionMode: ProductionMode | None = None
    direction: Direction | None = None
    illustration: Illustration | None = None
    stockLicense: str = Field(default="",max_length=300)
    narration: str = Field(default="", max_length=500)
    variation: int = Field(default=0, ge=0, le=1000000)
    qualityFixes: Fixes | None = None
    visual: Options | None = None


def reading_time(text):
    return min(12.0, max(2.0, round(len(text.split()) / 2.5 + 0.5, 1)))


def parse(text):
    """Accept JSON scenes or one scene per line, optionally ending with '| seconds'."""
    try:
        value = json.loads(text)
    except ValueError:
        value = None
    if isinstance(value, dict):
        value = value.get("scenes")
    if isinstance(value, list):
        return [dict(x, duration=x.get("duration") or reading_time(str(x.get("text", ""))))
                if isinstance(x, dict) else x for x in value]
    scenes = []
    for line in filter(None, map(str.strip, text.splitlines())):
        match = re.fullmatch(r"(.+?)\s*\|\s*(\d+(?:[.,]\d+)?)\s*s?", line)
        scenes.append(dict(text=match[1], duration=float(match[2].replace(",", "."))) if match
                      else dict(text=line, duration=reading_time(line)))
    return scenes


def scenes_of(items):
    if not isinstance(items, list) or not 1 <= len(items) <= MAX_SCENES:
        raise ValueError(f"Storyboard wymaga od 1 do {MAX_SCENES} scen")
    try:
        scenes = [Scene.model_validate(item) for item in items]
    except ValueError as exc:
        raise ValueError("Niepoprawne pola sceny (tekst, czas, ID, prompt lub źródło obrazu)") from exc
    if any(not scene.text.strip() for scene in scenes):
        raise ValueError("Scena wymaga tekstu do 500 znaków i czasu od 0,5 do 60 s")
    if sum(scene.duration for scene in scenes) > MAX_SECONDS:
        raise ValueError(f"Storyboard może trwać do {MAX_SECONDS} s")
    ids = [scene.id or f"scene-{index:02}" for index, scene in enumerate(scenes, 1)]
    if len(set(ids)) != len(ids):
        raise ValueError("Identyfikatory scen muszą być unikalne")
    return scenes


def build(board, text):
    """Return the scene list and its timeline. Scenes edited in the block win over the input text."""
    scenes = scenes_of(board or parse(text))
    listed, clips, start = [], [], 0.0
    for index, scene in enumerate(scenes, 1):
        sid, length = scene.id or f"scene-{index:02}", round(scene.duration, 3)
        entry = dict(id=sid, index=index, text=scene.text.strip(), duration=length)
        if scene.visualPrompt.strip():
            entry["visualPrompt"] = scene.visualPrompt.strip()
        if scene.motionPrompt.strip():
            entry["motionPrompt"] = scene.motionPrompt.strip()
        if scene.mediaSource:
            entry["mediaSource"] = scene.mediaSource
        if scene.productionMode:
            entry["productionMode"] = scene.productionMode
        if scene.direction:
            entry["direction"] = scene.direction.model_dump(exclude_none=True)
        if scene.illustration:
            entry["illustration"] = scene.illustration.model_dump()
        if scene.stockLicense:
            entry["stockLicense"] = scene.stockLicense
        if scene.narration.strip():
            entry["narration"] = scene.narration.strip()
        if scene.variation:
            entry["variation"] = scene.variation
        if scene.qualityFixes and (fixes := scene.qualityFixes.model_dump(exclude_defaults=True)):
            entry["qualityFixes"] = fixes
        if scene.visual is not None:
            entry["visual"] = scene.visual.model_dump(exclude_none=True,exclude_defaults=True)
        listed.append(entry)
        clips.append(dict(scene=sid, start=start, end=round(start + length, 3), duration=length))
        start = clips[-1]["end"]
    return (dict(version=1, duration=start, scenes=listed),
            dict(version=1, duration=start, tracks=[dict(type="scenes", clips=clips)]))
