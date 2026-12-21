"""Import local images, recordings and audio: allowlist, signature, size limit and FFprobe check."""
import json
import re
import shutil
import uuid
from pathlib import Path

from backend.artifacts import FORMATS
from backend.processes import run_command

MB = 1024 * 1024
LIMITS = {"image": 30 * MB, "audio": 200 * MB, "video": 1024 * MB}
ASSET = re.compile(r"[0-9a-f]{32}")
# extension: (FFprobe demuxer, signature check). A fixed demuxer keeps playlists from being followed.
SIGNATURES = {
    "png": ("png_pipe", lambda b: b.startswith(b"\x89PNG\r\n\x1a\n")),
    "jpg": ("jpeg_pipe", lambda b: b.startswith(b"\xff\xd8\xff")),
    "webp": ("webp_pipe", lambda b: b[:4] == b"RIFF" and b[8:12] == b"WEBP"),
    "mp4": ("mov", lambda b: b[4:8] == b"ftyp"),
    "mov": ("mov", lambda b: b[4:8] == b"ftyp"),
    "m4a": ("mov", lambda b: b[4:8] == b"ftyp"),
    "webm": ("matroska", lambda b: b.startswith(b"\x1a\x45\xdf\xa3")),
    "wav": ("wav", lambda b: b[:4] == b"RIFF" and b[8:12] == b"WAVE"),
    "mp3": ("mp3", lambda b: b[:3] == b"ID3" or len(b) > 1 and b[0] == 0xFF and b[1] & 0xE0 == 0xE0),
    "ogg": ("ogg", lambda b: b.startswith(b"OggS")),
    "flac": ("flac", lambda b: b.startswith(b"fLaC")),
}


def extension(name: str) -> str:
    suffix = Path(name).suffix[1:].lower()
    suffix = "jpg" if suffix == "jpeg" else suffix
    if suffix not in SIGNATURES:
        raise ValueError("Obsługiwane pliki: PNG, JPG, WEBP, MP4, MOV, WEBM, WAV, MP3, M4A, OGG, FLAC")
    return suffix


def probe(path: Path, suffix: str) -> dict:
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        raise ValueError("Import wymaga FFprobe w PATH")
    kind = FORMATS[suffix][0]
    try:
        info = json.loads(run_command(
            [ffprobe, "-v", "error", "-protocol_whitelist", "file", "-f", SIGNATURES[suffix][0], "-show_entries",
             "stream=codec_type,codec_name,width,height,r_frame_rate:format=duration", "-of", "json", path.name],
            path.parent, timeout=30))
        streams = info.get("streams", [])
        main = next(s for s in streams if s.get("codec_type") == ("audio" if kind == "audio" else "video"))
        if kind != "audio" and not 0 < main["width"] * main["height"] <= 50_000_000:
            raise ValueError
        if kind != "image" and not float(info["format"]["duration"]) > 0:
            raise ValueError
    except (RuntimeError, ValueError, KeyError, StopIteration) as exc:
        raise ValueError("Plik jest uszkodzony lub ma nieobsługiwaną zawartość") from exc
    streams.sort(key=lambda s: s is not main)
    return dict(streams=streams, format=info["format"] if kind != "image" else {})


def store(root: Path, temporary: Path, name: str) -> dict:
    """Verify a received file and move it under a server-generated name."""
    suffix = extension(name)
    with temporary.open("rb") as handle:
        if not SIGNATURES[suffix][1](handle.read(16)):
            raise ValueError("Zawartość pliku nie pasuje do rozszerzenia")
    metadata = probe(temporary, suffix)
    asset = uuid.uuid4().hex
    path = root / "media" / f"{asset}.{suffix}"
    record = dict(asset=asset, type=FORMATS[suffix][0], format=suffix, size=temporary.stat().st_size,
                  name=re.sub(r"[\x00-\x1f\x7f]", "", name.replace("\\", "/").split("/")[-1])[-120:], metadata=metadata)
    path.with_suffix(".meta").write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")
    temporary.replace(path)
    return record


def find(root: Path, asset) -> tuple[Path, dict]:
    if not isinstance(asset, str) or not ASSET.fullmatch(asset):
        raise ValueError("Zaimportuj plik w bloku Import mediów")
    try:
        record = json.loads((root / "media" / f"{asset}.meta").read_text(encoding="utf-8"))
        path = root / "media" / f"{asset}.{record['format']}"
        if not path.is_file():
            raise FileNotFoundError
    except (OSError, ValueError, KeyError) as exc:
        raise ValueError("Brak zaimportowanego pliku na tym komputerze. Zaimportuj go ponownie.") from exc
    return path, record
