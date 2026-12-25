"""Subtitle timing and deterministic audio mixing for a reel."""
import json
import math
import re
import tempfile
from difflib import SequenceMatcher
from pathlib import Path

from backend import acceleration
from backend.processes import Cancelled, run_command
from backend.tool_resolver import resolve_tool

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


def aligned_cues(cue, words):
    """Keep the original spelling, using only observed speech boundaries."""
    tokens = cue["text"].split()
    def normalized(text):
        return re.sub(r"[^\w]","",text.casefold())
    matcher = SequenceMatcher(None,list(map(normalized,tokens)),[normalized(w["text"]) for w in words])
    matched = {i+n:words[j+n] for i,j,count in matcher.get_matching_blocks() for n in range(count)}
    if not matched:
        return [cue]
    # Prefer clause boundaries. Don't orphan a reflexive particle or a preposition.
    candidates = [i for i in matched if 1<i<len(tokens)-1 and tokens[i].casefold()!="się"
                  and tokens[i-1].casefold() not in {"w","z","do","na","od","po","i","a","o"}]
    split = min(candidates,key=lambda i:(not tokens[i-1].endswith((",",":",";")),abs(i-len(tokens)/2)),default=None)
    if len(tokens)<5 or split is None:
        split = len(tokens)
    cues = []
    for left,right in ((0,split),(split,len(tokens))):
        if left==right:
            continue
        start = cue["start"] if left==0 else matched[left]["start"]
        end = cue["end"] if right==len(tokens) else matched[right]["start"]
        if end-start<.28:
            return [cue]
        cues.append(dict(start=start,end=end,text=" ".join(tokens[left:right]),
                         words=[dict(matched[i],text=tokens[i]) for i in range(left,right) if i in matched]))
    return cues


def align_speech(scenes, audio):
    binary = resolve_tool("whisper")
    model = Path.home()/".cache/whisper/base.pt"
    if not binary or not model.is_file():
        return
    try:
        with tempfile.TemporaryDirectory(dir=audio.parent) as tmp:
            folder = Path(tmp)
            acceleration.transcribe(binary,audio,model,folder,"auto")
            words = parse_words(folder/(audio.stem+".json"))
    except Cancelled:
        raise
    except (RuntimeError,ValueError,OSError,KeyError):
        return
    offset = 0
    for scene in scenes:
        for cue in scene["captions"]:
            local = [dict(w,start=max(cue["start"],w["start"]-offset),end=min(cue["end"],w["end"]-offset))
                     for w in words if cue["start"]<=w["start"]-offset<cue["end"]]
            if local and len(scene["captions"])==1:
                scene["captions"] = aligned_cues(cue,local)
                break
        offset += scene["duration"]


def write_ass(scenes, target, size, word_style=None):
    width,height = size
    font = round(min(size)*.055)
    lines = ["[Script Info]","ScriptType: v4.00+",f"PlayResX: {width}",f"PlayResY: {height}",
             "WrapStyle: 0","[V4+ Styles]",
             "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
             f"Style: Main,Segoe UI,{font},&H00FFFFFF,&H00FFFFFF,&H90171717,&H60000000,-1,0,0,0,100,100,0,0,1,{font*.065:.1f},2,2,{width//10},{width//10},{round(height*.18)},1",
             "[Events]","Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]
    def clock(seconds):
        return fmt_time(seconds).replace(",",".")[:-1]
    if word_style:
        from backend import word_captions
        font = round(min(size)*word_style.size/100)
        position = {"top":8,"center":5,"bottom":2}[word_style.position]
        color = word_captions.ass_color(word_style.color)[:-1]
        lines[4] = (f"Style: Main,{word_style.font},{font},{color},{color},&H90171717,&H60000000,"
                    f"-1,0,0,0,100,100,0,0,1,{width*word_style.outline/100:.1f},2,{position},"
                    f"{width//10},{width//10},{round(height*.18)},1")
    offset = 0
    count = 0
    for scene in scenes:
        for cue in scene["captions"]:
            if word_style:
                for start,end,content in word_captions.events(cue,word_style):
                    a,b = clock(offset+start),clock(offset+end)
                    if a!=b:
                        lines.append(f'Dialogue: 0,{a},{b},Main,,0,0,0,,{content}')
                        count += 1
                continue
            # Only the fixed style tags below are interpreted by libass.
            words = re.sub(r"[{}\\]","",cue["text"]).split()
            if not words:
                continue
            emphasis = max(range(len(words)), key=lambda i:(
                bool(re.match(r"chlorofil|karotenoid|antocyjan|purpur|pomarańcz|żółt|czerwień",words[i],re.I)),
                len(words[i])))
            keyword = words[emphasis].casefold().strip(".,!?")
            spoken = next((w for w in cue.get("words",[]) if w["text"].casefold().strip(".,!?")==keyword),None)
            highlight = r"{\c&H0067D9FF&}"
            if spoken:
                at = max(0,round((spoken["start"]-cue["start"])*1000))
                highlight = "{\\t("+str(at)+","+str(at+100)+r",\c&H0067D9FF&)}"
            words[emphasis] = highlight+words[emphasis]+r"{\c&H00FFFFFF&}"
            content = r"{\fad(85,65)\fscx94\fscy94\t(0,125,\fscx100\fscy100)}"+" ".join(words)
            lines.append(f'Dialogue: 0,{clock(offset+cue["start"])},{clock(offset+cue["end"])},Main,,0,0,0,,{content}')
            count += 1
        offset += scene["duration"]
    if count:
        target.write_text("\n".join(lines)+"\n",encoding="utf-8")
    return bool(count)


def mix_audio(folder, scenes, tool, ducking, *, normalize=False):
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
    level = "loudnorm=I=-16:LRA=7:TP=-2,aresample=48000," if normalize else ""
    limiter = "alimiter=limit=0.95:latency=1" + (":level=0" if normalize else "")
    filters.append(f"[{mixed}]{level}{limiter}[out]")
    target = folder / "sound.wav"
    run_command(args + ["-filter_complex", ";".join(filters), "-map", "[out]",
                        "-c:a", "pcm_s16le", str(target)], folder, timeout=180)
    return target
