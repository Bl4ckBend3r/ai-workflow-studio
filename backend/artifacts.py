"""Common artifact model. Files are referenced relative to the local data directory."""
import uuid
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

FORMATS = {
    "txt": ("text", "text/plain; charset=utf-8"), "html": ("text", "text/html; charset=utf-8"),
    "json": ("json", "application/json"), "srt": ("subtitles", "text/plain; charset=utf-8"),
    "png": ("image", "image/png"), "jpg": ("image", "image/jpeg"), "webp": ("image", "image/webp"),
    "mp4": ("video", "video/mp4"), "mov": ("video", "video/quicktime"), "webm": ("video", "video/webm"),
    "wav": ("audio", "audio/wav"), "mp3": ("audio", "audio/mpeg"), "m4a": ("audio", "audio/mp4"),
    "ogg": ("audio", "audio/ogg"), "flac": ("audio", "audio/flac"),
}


class Artifact(BaseModel):
    id: str = Field(default_factory=lambda: uuid.uuid4().hex)
    type: Literal["text", "json", "image", "video", "audio", "subtitles", "timeline"]
    format: str
    metadata: dict = Field(default_factory=dict)
    path: str
    node: str
    filename: str
    size: int
    created: float
    url: str = ""


def describe(root: Path, path: Path, run_id: str, node: str, metadata=None, kind=None, **extra):
    """Describe an existing file as a JSON-ready artifact of the given run step."""
    suffix = path.suffix[1:].lower()
    stat = path.stat()
    item = Artifact(type=kind or FORMATS[suffix][0], format=suffix, metadata=metadata or {}, node=node,
                    path=path.relative_to(root).as_posix(), filename=path.name,
                    size=stat.st_size, created=stat.st_mtime, **extra)
    item.url = f"/api/runs/{run_id}/artifacts/{node}?artifact={item.id}"
    return item.model_dump()


def of_step(root: Path, run_id: str, node: str, step: dict):
    """Artifacts of a step. Runs stored before typed artifacts only recorded a file name."""
    result = step.get("result", {})
    if "artifacts" in result or not result.get("filename"):
        return result.get("artifacts", [])
    path = root / "runs" / run_id / node / Path(result["filename"]).name
    if path.suffix[1:] not in FORMATS or not path.is_file():
        return []
    return [describe(root, path, run_id, node, result.get("metadata"), id="main")]


def locate(root: Path, item: dict) -> Path:
    """Resolve a reference and refuse anything outside run outputs and imported media."""
    path = root / item["path"]
    if (path.resolve() != path or not path.is_file() or path.suffix[1:] not in FORMATS
            or not any(path.is_relative_to(root / folder) for folder in ("runs", "media"))):
        raise FileNotFoundError(item["filename"])
    return path
