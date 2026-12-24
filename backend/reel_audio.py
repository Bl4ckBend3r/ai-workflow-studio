"""Subtitle timing and deterministic audio mixing for a reel."""
import json
import math
import re
from pathlib import Path

from backend.processes import run_command

CLOCK = re.compile(r"(\d{2}):([0-5]\d):([0-5]\d)[,.](\d{3})")
TIMING = re.compile(r"(\S+)\s+-->\s+(\S+)(?:\s+.*)?")


def timestamp(value):
    match = CLOCK.fullmatch(value)
    if not match:
        raise ValueError("Niepoprawny znacznik czasu SRT")
    hours, minutes, seconds, millis = map(int, match.groups())
    return hours * 3600 + minutes * 60 + seconds + millis / 1000


def parse_srt(text):
    cues = []
    text = text.replace("\r\n","\n").replace("\r","\n")
    for block in re.split(r"\n[ \t]*\n", text.strip()):
        lines = block.splitlines()
        if not lines:
            continue
        if lines[0].strip().isdigit():
            lines.pop(0)
        timing = TIMING.fullmatch(lines[0].strip()) if len(lines) > 1 else None
        if not timing or len(cues) >= 3000:
            raise ValueError("Niepoprawny lub zbyt obszerny plik SRT")
        start, end = map(timestamp, timing.groups())
        if start >= end:
            raise ValueError("Koniec napisu SRT musi wypadać po jego początku")
        cues.append(dict(start=start, end=end, text="\n".join(lines[1:])[:500]))
    return cues


def parse_words(path):
    value = json.loads(path.read_text(encoding="utf-8-sig"))
    if isinstance(value, dict):
        if "words" in value:
            value = value["words"]
        else:
            segments = value.get("segments")
            if not isinstance(segments, list) or not all(isinstance(s, dict) and isinstance(s.get("words", []), list) for s in segments):
                raise ValueError("Znaczniki słów wymagają tablicy words w pliku JSON")
            value = [word for segment in segments for word in segment.get("words", [])]
    if not isinstance(value, list) or len(value) > 3000:
        raise ValueError("Znaczniki słów wymagają tablicy words w pliku JSON")
    words = []
    for item in value:
        if not isinstance(item, dict):
            raise ValueError("Niepoprawny znacznik słowa")
        start, end = item.get("start"), item.get("end")
        text = item.get("word", item.get("text", ""))
        if (type(start) not in (int, float) or type(end) not in (int, float)
                or not math.isfinite(start) or not math.isfinite(end)
                or not 0 <= start < end or not isinstance(text, str) or not text.strip()):
            raise ValueError("Niepoprawny znacznik słowa")
        words.append(dict(start=start, end=end, text=text.strip()[:100]))
    return sorted(words, key=lambda word: word["start"])


def local_cues(items, start, end, offset):
    """Trim asset-local cue times to the placement, then place on the scene clock."""
    for cue in items:
        first, last = cue["start"] - offset + start, cue["end"] - offset + start
        if last > start and first < end:
            yield dict(cue, start=max(start, first), end=min(end, last))


def fmt_time(value):
    rounded = round(value * 1000)
    seconds, ms = divmod(rounded, 1000)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02}:{minutes:02}:{seconds:02},{ms:03}"


def write_srt(scenes, target):
    lines, offset = [], 0
    for scene in scenes:
        for cue in scene["captions"]:
            a, b = fmt_time(offset + cue["start"]), fmt_time(offset + cue["end"])
            if a != b:
                lines.append(f'{len(lines)+1}\n{a} --> {b}\n{cue["text"]}')
        offset += scene["duration"]
    if lines:
        target.write_text("\n\n".join(lines) + "\n", encoding="utf-8")
    return bool(lines)


def mix_audio(folder, scenes, tool, ducking):
    args = [tool, "-v", "error", "-y"]
    filters, groups, offset, index = [], {"voice": [], "music": [], "effect": []}, 0, 0
    for scene in scenes:
        for layer in scene["layers"]:
            role = layer["role"]
            if role not in groups:
                continue
            args.extend(["-protocol_whitelist", "file", "-i", str(layer["path"])])
            length = layer["end"] - layer["start"]
            label = f"a{index}"
            chain = (
                f"[{index}:a:0]atrim=start={layer['offset']}:duration={length},asetpts=PTS-STARTPTS,"
                f"aformat=sample_rates=48000:channel_layouts=stereo,volume={layer['gain']}"
            )
            if layer["fadeIn"]:
                chain += f",afade=t=in:st=0:d={layer['fadeIn']}"
            if layer["fadeOut"]:
                chain += f",afade=t=out:st={length-layer['fadeOut']}:d={layer['fadeOut']}"
            delay = round((offset + layer["start"]) * 48000)
            filters.append(f"{chain},adelay={delay}S:all=1,apad,atrim=duration={sum(s['duration'] for s in scenes)}[{label}]")
            groups[role].append(label)
            index += 1
        offset += scene["duration"]
    if not index:
        return None

    def mix(labels, target):
        source = "".join(f"[{label}]" for label in labels)
        operation = f"amix=inputs={len(labels)}:normalize=0" if len(labels)>1 else "anull"
        filters.append(f"{source}{operation}[{target}]")
        return target

    groups = {role: mix(labels, role) for role, labels in groups.items() if labels}
    if ducking and {"voice","music"} <= groups.keys():
        filters.extend(["[voice]asplit[spoken][sidechain]",
                        "[music][sidechain]sidechaincompress=threshold=0.025:ratio=8:attack=15:release=280[ducked]"])
        groups.update(voice="spoken", music="ducked")
    mixed = mix(groups.values(), "mixed")
    filters.append(f"[{mixed}]alimiter=limit=0.95:latency=1[out]")
    target = folder / "sound.wav"
    run_command(args + ["-filter_complex", ";".join(filters), "-map", "[out]",
                        "-c:a", "pcm_s16le", str(target)], folder, timeout=180)
    return target
