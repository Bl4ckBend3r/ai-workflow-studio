"""Local quality checks for rendered reels and their compiled scene timeline."""
import math
import re
import unicodedata

from pydantic import BaseModel, ConfigDict, Field

from backend.processes import Cancelled, run_command


class Fixes(BaseModel):
    model_config = ConfigDict(extra="forbid")
    captionFit: bool = False
    audioGain: float = Field(default=1, ge=.25, le=1, allow_inf_nan=False)


def finding(code, severity, message, action, *, start=None, end=None, fix=None):
    result = dict(code=code,severity=severity,message=message,action=action)
    if start is not None:
        result.update(start=round(start,3),end=round(end,3))
    if fix:
        result["fix"] = fix
    return result


def scene_report(scene_id, index, findings):
    return dict(scene=scene_id,index=index,findings=findings)


def report(rows):
    return dict(version=1,scenes=rows,counts={level:sum(
        note["severity"]==level for row in rows for note in row["findings"]
    ) for level in ("error","warning","info")})


class SceneIssue(ValueError):
    def __init__(self, scene, index, code, message, action):
        super().__init__(message)
        self.quality_report = report([scene_report(scene,index,[finding(code,"error",message,action)])])


EVENTS = re.compile(r"(black_start|black_end|freeze_start|freeze_end):\s*(-?\d+(?:\.\d+)?)")
PEAK = re.compile(r"lavfi\.astats\.Overall\.Peak_level=(-?\d+(?:\.\d+)?)")
PTS = re.compile(r"pts_time:\s*(-?\d+(?:\.\d+)?)")


def video_events(log, duration):
    pending = {}
    for event, time in EVENTS.findall(log):
        kind, edge = event.split("_")
        time = min(duration,max(0,float(time)))
        if edge=="start":
            pending[kind] = time
        elif kind in pending:
            yield kind,pending.pop(kind),time
    for kind, start in pending.items():
        yield kind,start,duration


def audio_events(log):
    start = None
    last = None
    time = None
    for line in log.splitlines():
        if match := PTS.search(line):
            time = float(match[1])
        elif time is not None and (peak := PEAK.search(line)) and float(peak[1])>=-.05:
            if last is not None and time-last>.101:
                yield "clipping",start,last+.1
                start = None
            start = time if start is None else start
            last = time
    if last is not None:
        yield "clipping",start,last+.1


def text_width(text, pixels):
    return pixels*sum(
        0 if unicodedata.combining(char) else 1 if unicodedata.east_asian_width(char) in {"W","F"} else
        .33 if char.isspace() else .4 if char in "ilI!.,:;|'" else .84 if char in "MW@%#" else .64
        for char in text)


def text_extent(text, pixels, width):
    widest, lines = 0, 0
    for paragraph in text.split("\n"):
        widths = [text_width(word,pixels) for word in paragraph.split()]
        line = 0
        lines += 1
        for word in widths:
            if line and line+word+pixels*.33>width:
                lines += 1
                line = 0
            line += word+(pixels*.33 if line else 0)
            widest = max(widest,line)
    return widest,lines*pixels*1.25


def caption_metrics(scene, size, style):
    width,height = size
    pixels = round(min(size)*style.size/100)
    position = style.position
    safe = height>width and scene.get("visual",{}).get("safeZones",False)
    fixed = scene.get("qcCaptionFit",False)
    if fixed:
        position = "bottom"
        safe = height>width
        for candidate in range(pixels, max(7,round(min(size)*.02))-1,-1):
            pixels = candidate
            if all(w<=width*.74 and h<=height*.22 for w,h in
                   (text_extent(cue["text"],pixels,width*.74) for cue in scene["captions"])):
                break
    return pixels,position,safe,fixed


def text_findings(scene, size, style):
    width,height = size
    pixels,position,safe,fixed = caption_metrics(scene,size,style)
    for cue in scene["captions"]:
        w,h = text_extent(cue["text"],pixels,width*(.74 if safe or fixed else .86))
        canvas_width = width*(.74 if safe or fixed else .86)
        if w>canvas_width or h>height*.22:
            yield finding("caption_overflow","warning","Szacowane przepełnienie napisu.",
                          "Dopasuj napisy lub podziel długi napis na krótsze bloki.",
                          start=cue["start"],end=cue["end"],fix=None if fixed else "fit_captions")
        if height>width and ((position!="center" and not safe) or h>height*.5):
            yield finding("unsafe_caption","warning","Napis może wychodzić poza bezpieczną strefę pionową.",
                          "Przenieś napisy do bezpiecznej strefy.",
                          start=cue["start"],end=cue["end"],fix=None if fixed else "fit_captions")
    if height<=width:
        return
    for layer in scene["layers"]:
        if layer["role"]!="text":
            continue
        base = layer.get("transform") or {}
        keys = (layer.get("motion") or {}).get("keyframes") or [{}]
        text_pixels = max(8,round(min(size)*.084))
        w,h = text_extent(layer["text"],text_pixels,width*.74)
        for key in keys:
            scale = base.get("scale",1)*key.get("scale",1)
            x = (base.get("x",0)+key.get("x",0))*width*.008
            y = (base.get("y",0)+key.get("y",0))*h*.01
            angle = math.radians(base.get("rotation",0)+key.get("rotation",0))
            half_w = scale*(abs(w*math.cos(angle))+abs(h*math.sin(angle)))/2
            half_h = scale*(abs(w*math.sin(angle))+abs(h*math.cos(angle)))/2
            if abs(x)+half_w>width*.38 or abs(y)+half_h>height*.27:
                yield finding("unsafe_text","warning","Transformacja tekstu może przekroczyć bezpieczną strefę.",
                              "Skróć tekst albo sprawdź położenie, skalę i obrót warstwy.",
                              start=layer["start"],end=layer["end"])
                break


def analyze(path, scenes, size, style, fps, probe, ffmpeg):
    duration = sum(scene["duration"] for scene in scenes)
    events, incomplete = [], False
    # Downscale only the diagnostic stream. Keep original timestamps and frame rate.
    commands = [
        (["-v","info","-vf","scale=320:-2,blackdetect=d=0.25:pix_th=0.10:pic_th=0.98,freezedetect=n=-55dB:d=0.65",
          "-an"],lambda log:video_events(log,duration)),
    ]
    audio = next((stream for stream in probe["streams"] if stream.get("codec_type")=="audio"),None)
    if audio:
        commands.append((["-v","error","-vn","-af",
                          "aresample=48000,asetnsamples=n=4800:p=0,astats=metadata=1:reset=1,"
                          "ametadata=mode=print:key=lavfi.astats.Overall.Peak_level:file=-"],audio_events))
    for flags, parse in commands:
        log_level, *filters = flags[1:]
        try:
            log = run_command([ffmpeg,"-v",log_level,"-nostats","-hide_banner","-protocol_whitelist","file",
                               "-i",str(path),*filters,"-f","null","-"],path.parent,
                              timeout=150,merge_output=True)
            events.extend(parse(log))
        except Cancelled:
            raise
        except (RuntimeError,OSError):
            incomplete = True
    rows, offset = [], 0
    video = next(stream for stream in probe["streams"] if stream.get("codec_type")=="video")
    measured = float(video.get("duration") or probe["format"]["duration"])
    for index,scene in enumerate(scenes,1):
        length = scene["duration"]
        findings = list(text_findings(scene,size,style))
        seen = set()
        for kind,start,end in events:
            left,right = max(start,offset),min(end,offset+length)
            if right-left < {"black":.24,"freeze":.64,"clipping":.09}[kind] or kind in seen:
                continue
            if kind=="freeze" and not any(
                layer["role"]=="video" and min(right-offset,layer.get("end",length))
                - max(left-offset,layer.get("start",0))>=.64 for layer in scene["layers"]
            ):
                continue
            seen.add(kind)
            if kind=="black":
                note = finding("black_frames","warning","Czarne klatki.","Sprawdź tło lub zakres klipu.",
                               start=left-offset,end=right-offset)
            elif kind=="freeze":
                note = finding("frozen_frames","warning","Wykryto nieruchomy fragment w scenie z wideo.",
                               "Sprawdź zakres i przesunięcie klipu.",start=left-offset,end=right-offset)
            else:
                note = finding("audio_clipping","warning","Szczyty audio blisko 0 dBFS.",
                               "Obniż głośność miksu tej sceny.",start=left-offset,end=right-offset,
                               fix="lower_audio")
            findings.append(note)
        if index==len(scenes) and abs(measured-duration)>1/fps+.005:
            findings.append(finding("timing_error","error","Długość MP4 odbiega od osi czasu.",
                                    "Sprawdź klatkaż oraz koniec ostatniej sceny."))
        if incomplete:
            findings.append(finding("analysis_incomplete","info","Część pomiarów FFmpeg jest niedostępna.",
                                    "Sprawdź konfigurację FFmpeg."))
        rows.append(scene_report(scene["id"],scene["scene"],findings[:40]))
        offset += length
    return report(rows)
