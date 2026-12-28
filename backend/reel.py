"""Reel Production Engine: compile typed inputs, render cached scenes and assemble the MP4."""
import hashlib
import json
import math
import os
import re
import shutil
import tempfile
from collections import defaultdict
from fractions import Fraction
from pathlib import Path
from threading import Lock
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from backend import acceleration, artifacts, blender_adapter, editorial, hyperframes_engine, media, narration, reel_audio, reel_fallback, reel_quality, reel_visual, remotion_adapter, scene_art, storyboard, visual_engine
from backend.tool_resolver import resolve_tool, tool_environment
from backend import resource_manager as resources
from backend import director
from backend.processes import Cancelled, check_cancelled, run_command

SECONDS = Annotated[float, Field(ge=0, le=600, allow_inf_nan=False)]
TRANSITIONS = {"fade": "fadeblack", "slide": "slideleft", "zoom": "zoomin", "crossfade": "fade"}
ROLE_TYPES = {"image": "image", "video": "video", "graphic": "image", "voice": "audio", "music": "audio",
              "effect": "audio", "subtitles": "subtitles", "words": "json"}
CACHE_LOCKS = [Lock() for _ in range(32)]


class Placement(BaseModel):
    model_config = ConfigDict(extra="forbid")
    scene: int = Field(ge=1, le=60, strict=True)
    role: Literal["image", "video", "graphic", "text", "caption", "voice", "music", "effect", "subtitles", "words"]
    source: str = Field(default="", pattern=r"^[a-zA-Z0-9_-]{0,80}$")
    text: str = Field(default="", max_length=500)
    start: SECONDS = 0
    end: SECONDS | None = None
    offset: SECONDS = 0
    gain: float = Field(default=1, ge=0, le=3, allow_inf_nan=False)
    fadeIn: SECONDS = 0
    fadeOut: SECONDS = 0
    muted: bool = False
    filename: str = Field(default="", pattern=r"^[a-zA-Z0-9_.-]{0,160}$")
    transform: visual_engine.Transform | None = None
    motion: visual_engine.Motion | None = None

    @model_validator(mode="after")
    def valid_bounds(self):
        if self.end is not None and self.end <= self.start:
            raise ValueError("Koniec warstwy musi wypadać po początku")
        if self.end is not None and self.fadeIn + self.fadeOut > self.end - self.start + 1e-8:
            raise ValueError("Narastanie i zanikanie przekraczają czas warstwy")
        return self


class SubtitleStyle(BaseModel):
    model_config = ConfigDict(extra="forbid")
    font: Literal["Arial", "Georgia", "Consolas", "Verdana"] = "Arial"
    color: str = Field(default="#ffffff", pattern=r"^#[0-9A-Fa-f]{6}$")
    activeColor: str = Field(default="#ffff00", pattern=r"^#[0-9A-Fa-f]{6}$")
    highlight: Literal["color","underline","outline"] = "color"
    size: float = Field(default=5, ge=2, le=12, allow_inf_nan=False)
    position: Literal["bottom", "center", "top"] = "bottom"
    outline: float = Field(default=0.36, ge=0, le=1, allow_inf_nan=False)


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    preset: Literal["cinematic", "kinetic", "documentary", "data", "product"] = "cinematic"
    format: Literal["9:16", "16:9", "1:1"] = "9:16"
    resolution: Literal[360, 720, 1080] = 720
    fps: Literal[24, 25, 30, 60] = 30
    encoder: Literal["cpu", "nvenc"] = "cpu"
    transition: Literal["preset", "cut", "fade", "slide", "zoom", "crossfade"] = "preset"
    camera: Literal["preset", "static", "pan", "zoom", "ken-burns"] = "preset"
    voice: Literal["none", "pl-PL", "en-US"] = "none"
    voiceGain: float = Field(default=1, ge=0, le=3, allow_inf_nan=False)
    syncNarration: bool = True
    ducking: bool = True
    subtitles: bool = True
    smartCaptions: bool = False
    fitSpeech: bool = False
    showTitles: bool = True
    editorial: bool = False
    animation2d: bool = False
    naturalSpeech: bool = False
    speech: narration.Voice = Field(default_factory=narration.Voice)
    captionStyle: SubtitleStyle = Field(default_factory=SubtitleStyle)
    placements: list[Placement] = Field(default_factory=list, max_length=120)


def dimensions(settings):
    short = settings.resolution
    long = short * 16 // 9
    return {"9:16": (short, long), "16:9": (long, short), "1:1": (short, short)}[settings.format]


def read_json(path: Path):
    if path.stat().st_size > 2_000_000:
        raise ValueError("Plik osi czasu lub napisów przekracza 2 MB")
    return json.loads(path.read_text(encoding="utf-8-sig"))


def timeline(board, clock=None):
    if not isinstance(board, dict) or board.get("version") != 1:
        raise ValueError("Podłącz storyboard w wersji 1")
    entries = board.get("scenes")
    scenes = storyboard.scenes_of(entries)
    if any(scene.id is None for scene in scenes):
        raise ValueError("Identyfikatory scen storyboardu są niespójne")
    if clock is None:
        return scenes
    _, expected = storyboard.build(entries, "")
    if clock != expected:
        tracks = clock.get("tracks") if isinstance(clock,dict) else None
        clips = tracks[0].get("clips") if isinstance(tracks,list) and tracks and isinstance(tracks[0],dict) else None
        clips = clips if isinstance(clips,list) else []
        index = next((i for i,clip in enumerate(expected["tracks"][0]["clips"])
                      if i>=len(clips) or clips[i]!=clip),0)
        raise reel_quality.SceneIssue(scenes[index].id,index+1,"timing_error",
            "Storyboard i oś czasu mają różne sceny lub czasy.",
            "Ponownie przygotuj oś czasu ze zmienionego storyboardu.")
    return scenes


def probe(path, ffprobe):
    return json.loads(run_command(
        [ffprobe, "-v", "error", "-protocol_whitelist", "file",
         "-show_entries", "stream=codec_type,codec_name,width,height,r_frame_rate,duration:format=duration",
         "-of", "json", str(path)], path.parent, timeout=30,
    ))


def length_of(info, kind):
    stream = next((s for s in info.get("streams", []) if s.get("codec_type") == kind), None)
    if not stream:
        raise ValueError(f"Plik nie ma ścieżki typu {kind}")
    duration = float(stream.get("duration") or info.get("format", {}).get("duration", 0))
    if not math.isfinite(duration) or not duration > 0:
        raise ValueError("Nie można ustalić czasu pliku w FFprobe")
    return duration


def local_asset(root, item):
    path = artifacts.locate(root, item)
    if item["type"] in ("image", "video", "audio"):
        suffix = path.suffix[1:]
        with path.open("rb") as file:
            if suffix not in media.SIGNATURES or not media.SIGNATURES[suffix][1](file.read(16)):
                raise ValueError(f"Nieprawidłowy plik źródłowy bloku {item['node']}")
    return path


def compile_scenes(settings, scenes, inputs, root, ffprobe, folder, board_entries=()):
    by_source, assigned, declared, descriptors = defaultdict(list), defaultdict(list), defaultdict(set), {}
    for _, item in inputs:
        by_source[item["node"]].append(item)

    def problem(index, code, message):
        action = ("Podepnij ponownie plik w edytorze sceny." if code=="missing_media" else
                  "Sprawdź początek, koniec i przesunięcie klipu na osi.")
        return reel_quality.SceneIssue(scenes[index-1].id or f"scene-{index:02}",index,code,message,action)

    def source_file(index, item):
        try:
            return local_asset(root,item)
        except (OSError,ValueError) as exc:
            raise problem(index,"missing_media",f"Scena {index}: plik źródłowy jest niedostępny lub nieprawidłowy.") from exc
    for placement in settings.placements:
        if placement.scene > len(scenes):
            raise ValueError(f"Nie ma sceny {placement.scene}")
        declared[placement.scene].add(placement.role)
        if placement.muted:
            continue
        layer = placement.model_dump(exclude={"scene", "source", "muted", "filename"})
        for field in ("transform","motion"):
            if layer[field] is None:
                del layer[field]
        if placement.role in {"text", "caption"}:
            if placement.source or not placement.text.strip():
                raise ValueError("Warstwa tekstu wymaga treści")
        else:
            group = [item for item in by_source[placement.source] if item["type"] == ROLE_TYPES[placement.role]]
            if placement.role == "words":
                group = [item for item in group if item["filename"].endswith("words.json")]
                if not group:
                    group = [item for item in by_source[placement.source] if item["type"] == "json"
                             and item["filename"] != "storyboard.json"]
            if placement.filename:
                group = [item for item in group if item["filename"] == placement.filename]
            elif len(group) > 1 and scenes[placement.scene-1].id:
                scene_id = scenes[placement.scene-1].id
                group = [item for item in group if item.get("metadata", {}).get("sceneId") == scene_id]
            if len(group) != 1:
                raise problem(placement.scene,"missing_media",
                              f"Scena {placement.scene}: podłącz jeden artefakt typu {placement.role} z bloku {placement.source}")
            layer["path"] = source_file(placement.scene,group[0])
            layer["node"] = placement.source
            if placement.role == "graphic":
                layer.update(role="image", graphic=True)
            if placement.role in {"video", "voice", "music", "effect"}:
                path = layer["path"]
                if path not in descriptors:
                    descriptors[path] = media.probe(path, path.suffix[1:])
                    # media.probe uses an allowlisted demuxer and FFprobe.
                info = descriptors[path]
                track = "video" if placement.role == "video" else "audio"
                layer["length"] = length_of(info, track)
        assigned[placement.scene].append(layer)

    visuals = {(item["node"], item["id"]): item for _, item in inputs if item["type"] in ("image","video")}
    for i, entry in enumerate(board_entries, 1):
        if declared[i] & {"image","video"}:
            continue
        if entry.get("mediaSource") and not entry.get("visualAsset"):
            matches = [item for (node,_),item in visuals.items() if node==entry["mediaSource"]]
            if len(matches)==1:
                item = matches[0]
                entry = dict(entry,visualAsset=dict(node=item["node"],id=item["id"]))
            else:
                raise problem(i,"missing_media",f"Scena {i}: brak jednoznacznego przypisanego obrazu lub wideo.")
        for field in ("visualAsset","motionAsset"):
            ref = entry.get(field)
            if ref is None:
                continue
            item = visuals.get((ref.get("node"), ref.get("id"))) if isinstance(ref, dict) and all(
                isinstance(ref.get(k), str) for k in ("node","id")) else None
            if not item or (field=="motionAsset" and item["type"]!="video"):
                raise problem(i,"missing_media",f"Scena {entry['id']}: połącz port obrazu lub wideo Generatora scen")
            path = source_file(i,item)
            layer = dict(role=item["type"], start=0, end=None, offset=0, gain=1,
                         fadeIn=0, fadeOut=0, path=path, node=item["node"])
            if item["type"]=="video":
                layer["length"] = length_of(media.probe(path,path.suffix[1:]),"video")
            assigned[i].append(layer)

    if settings.voice != "none":
        missing = [i for i in range(1, len(scenes)+1) if "voice" not in declared[i]]
        if missing:
            lines = [scenes[i-1].narration or scenes[i-1].text for i in missing]
            speeches = narration.synthesize(folder,lines,settings.voice,settings.speech if settings.editorial else None)
            lengths = [length_of(probe(path,ffprobe),"audio") for path in speeches]
            if settings.naturalSpeech or settings.fitSpeech:
                for i,length in zip(missing,lengths):
                    scene = scenes[i-1]
                    pause = settings.speech.pause if settings.naturalSpeech and i<len(scenes) else 0
                    spoken_duration = max(.5,math.ceil((length+pause)*settings.fps)/settings.fps)
                    scene.duration = spoken_duration if settings.naturalSpeech else max(scene.duration,spoken_duration)
                    for layer in assigned[i]:
                        if layer["role"] in {"music","effect"} and layer["end"] is not None:
                            layer["end"] = min(layer["end"],scene.duration)
                            layer["fadeIn"] = min(layer["fadeIn"],layer["end"]/3)
                            layer["fadeOut"] = min(layer["fadeOut"],layer["end"]/3)
            for i, path, length in zip(missing, speeches,lengths):
                assigned[i].append(dict(role="voice", start=0, end=None, offset=0, gain=1,
                                        fadeIn=0, fadeOut=0, path=path, length=length))
    preset = reel_visual.PRESETS[settings.preset]
    camera = preset.camera if settings.camera == "preset" else settings.camera
    output = []
    for i, scene in enumerate(scenes, 1):
        layers = assigned[i]
        duration = scene.duration
        for layer in layers:
            if layer["role"] == "voice" and layer["end"] is None:
                voice_end = layer["start"] + layer["length"] - layer["offset"]
                if settings.syncNarration:
                    duration = max(duration, voice_end)
        # Storyboard stores milliseconds, while the voice step allocates whole frames.
        frames = round(duration*settings.fps) if settings.animation2d else math.ceil(duration*settings.fps - 1e-8)
        if settings.animation2d:
            frames = max([frames]+[math.ceil((l["start"]+l["length"]-l["offset"])*settings.fps)
                                   for l in layers if l["role"]=="voice"])
        duration = frames / settings.fps
        if duration > 90:
            raise ValueError(f"Scena {i}: narracja może wydłużyć scenę najwyżej do 90 s")
        captions, words = [], []
        final_layers = []
        explicit_captions = bool(declared[i] & {"subtitles","caption"})
        for layer in layers:
            start, end = layer["start"], layer["end"]
            natural = layer.get("length")
            if natural is not None and layer["offset"] >= natural:
                raise problem(i,"timing_error",f"Scena {i}: przesunięcie przekracza długość pliku")
            if end is None:
                end = duration if natural is None else min(duration, start + natural - layer["offset"])
            if not start < end <= duration + 1e-8:
                raise problem(i,"timing_error",f"Scena {i}: warstwa wykracza poza czas sceny")
            if natural is not None and end-start > natural-layer["offset"]+0.001:
                raise problem(i,"timing_error",f"Scena {i}: warstwa jest dłuższa niż nagranie")
            if layer["fadeIn"] + layer["fadeOut"] > end-start + 1e-8:
                raise problem(i,"timing_error",f"Scena {i}: zanikanie jest dłuższe niż warstwa")
            layer["end"] = end
            if layer["role"] == "voice":
                layer["gain"] *= settings.voiceGain
            if scene.qualityFixes and layer["role"] in {"voice","music","effect"}:
                layer["gain"] *= scene.qualityFixes.audioGain
            if layer["role"] == "caption":
                captions.append(dict(start=start, end=end, text=layer["text"]))
            elif layer["role"] == "subtitles":
                if layer["path"].stat().st_size > 2_000_000:
                    raise ValueError("Plik SRT przekracza 2 MB")
                cues = reel_audio.parse_srt(layer["path"].read_text(encoding="utf-8-sig"))
                captions.extend(reel_audio.local_cues(cues, start, end, layer["offset"]))
            elif layer["role"] == "words":
                if layer["path"].stat().st_size > 2_000_000:
                    raise ValueError("Plik znaczników przekracza 2 MB")
                words.extend(reel_audio.local_cues(reel_audio.parse_words(layer["path"]), start, end, layer["offset"]))
            else:
                final_layers.append(layer)
        if settings.subtitles and not explicit_captions:
            spoken = [layer for layer in final_layers if layer["role"] == "voice"]
            if spoken:
                captions = [dict(start=min(x["start"] for x in spoken), end=max(x["end"] for x in spoken),
                                 text=scene.narration or scene.text)]
            elif words:
                captions = [dict(start=min(w["start"] for w in words), end=max(w["end"] for w in words),
                                 text=" ".join(w["text"] for w in words))]
        if not settings.subtitles:
            captions = []
        # A spoken introduction can contain the entire title, e.g. "Czy wiesz, ...".
        duplicate = settings.smartCaptions and any(
            re.search(r"(?<!\w)" + re.escape(scene.text.casefold()) + r"(?!\w)", cue["text"].casefold())
            for cue in captions)
        if settings.showTitles and "text" not in declared[i] and not duplicate:
            final_layers.append(dict(role="text", start=0, end=duration, text=scene.text))
        for cue in captions:
            cue["words"] = [w for w in words if cue["start"] <= w["start"] < cue["end"]]
        compiled = dict(scene=i,id=scene.id or f"scene-{i:02}",duration=duration,frames=frames,camera=camera,
                        captions=sorted(captions,key=lambda cue:cue["start"]),
                        layers=sorted(final_layers,key=lambda layer: bool(layer.get("graphic"))))
        if (settings.smartCaptions and captions) or (scene.qualityFixes and scene.qualityFixes.captionFit):
            compiled["qcCaptionFit"] = True
        if scene.visual is not None or settings.editorial or scene.productionMode or scene.direction:
            options = scene.visual or visual_engine.Options()
            mode = visual_engine.production_mode(dict(scene.model_dump(exclude_none=True),index=i),
                next((layer["role"] for layer in final_layers if layer["role"] in {"image","video"}),None)
                if scene.mediaSource else None)
            if scene.direction and all(s.reference for s in scene.direction.shots):
                mode = "hybrid"
            if settings.editorial or mode or scene.direction:
                options = visual_engine.direct(options,scene.narration,scene.visualPrompt,i,mode)
            if mode and mode!="hybrid":
                if mode=="documentary" and not any(x["role"]=="video" for x in final_layers):
                    raise ValueError(f"Scena {i}: brak nagrania dokumentalnego.")
                if mode=="generative" and not any(x["role"]=="video" for x in final_layers):
                    raise ValueError(f"Scena {i}: brak wygenerowanego klipu.")
                if mode=="comic" and not any(x["role"]=="image" for x in final_layers):
                    raise ValueError(f"Scena {i}: komiks wymaga obrazu.")
                if mode=="3d" and options.blender.template=="product" and not any(x["role"]=="image" for x in final_layers):
                    raise ValueError(f"Scena {i}: wybierz obraz produktu.")
                compiled["productionMode"] = mode
                compiled["subject"] = visual_engine.subject(scene.narration+" "+scene.visualPrompt)
                compiled["story"] = scene.narration or scene.text
                if scene.stockLicense:
                    compiled["stockLicense"] = scene.stockLicense
            visual = visual_engine.resolve(options,scene.text,scene.visualPrompt)
            if scene.direction:
                compiled["subject"] = visual_engine.subject(scene.narration+" "+scene.visualPrompt)
                compiled["story"] = scene.narration or scene.text
            transition = visual.pop("transition")
            compiled.update(visual=visual,camera=visual["camera"],
                            transition=transition if options.transition or settings.transition=="preset" else settings.transition)
        if scene.illustration:
            compiled["illustration"] = scene.illustration.model_dump(exclude_none=True)
            compiled["story"] = scene.narration or scene.text
            compiled["variation"] = scene.variation
            compiled["visual"]["overlay"] = "none"
            compiled["layers"] = [layer for layer in final_layers if layer["role"]!="text"]
            if scene.illustration.style=="code":
                from backend import code_video
                if compiled["visual"].get("renderer") not in {"hyperframes-2","remotion"}:
                    raise ValueError("Komponenty kodowe wymagają HyperFrames lub Remotion.")
                component = scene.illustration.code or code_video.Component()
                compiled["illustration"]["code"] = component.model_dump()
                kind = component.resolve(compiled["story"])
                if kind=="block" and compiled["visual"]["renderer"]!="hyperframes-2":
                    raise ValueError("Bloki HyperFrames wymagają renderera HyperFrames.")
                if kind=="character":
                    path = code_video.image(root,component)
                    if path.suffix not in (".png",".webp") or compiled["visual"]["renderer"]!="hyperframes-2":
                        raise ValueError("Postać wymaga PNG lub WebP z przezroczystym tłem i renderera HyperFrames.")
                    compiled["layers"].append(dict(role="image",path=path,start=0,end=duration,node="code-image"))
                if kind=="image":
                    path = code_video.image(root,component)
                    compiled["layers"].append(dict(role="image",path=path,start=0,end=duration,node="code-image"))
                    compiled["visual"]["motion"]["media"] = visual_engine.Motion(keyframes=[
                        {"at":0,"scale":1.1,"x":-3},{"at":1,"scale":1.22,"x":3}]).model_dump()
        if compiled.get("transition")=="match" and output:
            previous = output[-1]
            for shot in (previous,compiled):
                visual = shot.get("visual",{})
                if "motion" in visual and shot.get("productionMode") not in {"2d","whiteboard","motion"}:
                    # End and begin on the same centre and framing at the edit.
                    keys = [{"at":0,"scale":1.04},{"at":1,"scale":1.12}] if shot is previous else [
                        {"at":0,"scale":1.12},{"at":1,"scale":1.04}]
                    visual["motion"]["media"] = visual_engine.Motion(keyframes=keys).model_dump()
        output.append(compiled)
    if sum(s["duration"] for s in output) > storyboard.MAX_SECONDS:
        raise ValueError("Gotowa rolka przekracza 600 s")
    return output


def fingerprint(path, known):
    if path not in known:
        digest = hashlib.sha256()
        with path.open("rb") as file:
            while chunk := file.read(1024 * 1024):
                check_cancelled()
                digest.update(chunk)
        known[path] = digest.hexdigest()
    return known[path]


def scene_key(scene, settings, versions, known):
    visual = [{**{k:v for k,v in layer.items() if k not in ("path","node","length")},
               **({"digest":fingerprint(layer["path"],known)} if layer.get("path") else {})}
              for layer in scene["layers"] if layer["role"] in {"video","image","text"}]
    config = dict(layers=visual, duration=scene["duration"], camera=scene["camera"],
                  captions=[] if settings.editorial else scene["captions"], preset=settings.preset, style=settings.captionStyle.model_dump(),
                  size=dimensions(settings), fps=settings.fps,
                  tools={name: version for name,version in versions.items() if name not in {"remotion","blender"}})
    if scene.get("direction"):
        config.update(direction=scene["direction"],subject=scene.get("subject"))
    if scene.get("illustration"):
        config.pop("style")
        config["tools"].pop("pipeline",None)
        config.update(illustration=scene["illustration"],variation=scene["variation"],story=scene.get("story",""),
                      art=versions.get("illustration"))
        if "beat" in scene:
            config["beat"] = scene["beat"]
    if scene.get("renderMode") == "ffmpeg":
        config["renderer"] = "ffmpeg"
        config["tools"].pop("hyperframes", None)
        config["tools"].pop("browser", None)
    elif scene.get("renderMode") in {"remotion","blender"}:
        renderer = scene["renderMode"]
        config.update(renderer=renderer, runtime=versions.get(renderer))
    if scene.get("qcCaptionFit"):
        config["qcCaptionFit"] = True
    if scene.get("productionMode"):
        config.update(productionMode=scene["productionMode"],subject=scene["subject"],story=scene["story"])
        config["art"] = versions.get("art")
        if scene.get("visual",{}).get("composition"):
            config["composition"] = versions.get("composition")
    if "visual" in scene:
        controls = scene["visual"]
        config["visual"] = dict(controls,colors=visual_engine.CATALOG["palettes"][controls["palette"]]["colors"],
                                font=visual_engine.CATALOG["typography"][controls["typography"]]["font"])
    return hashlib.sha256(json.dumps(config,sort_keys=True,ensure_ascii=False).encode()).hexdigest()


def stage_visuals(scene, directory, ffmpeg, settings):
    layers = []
    for layer in scene["layers"]:
        role = layer["role"]
        if role not in {"image","video","text"}:
            continue
        if role == "text":
            layers.append(layer)
            continue
        source = layer["path"]
        extension = "png" if role == "image" else "mp4"
        name = f"visual-{len(layers):02}.{extension}"
        args = [ffmpeg,"-v","error","-y","-protocol_whitelist","file","-f",media.SIGNATURES[source.suffix[1:]][0],
                "-i",str(source),"-map","0:v:0","-an","-map_metadata","-1"]
        # Canonical browser-readable files and local, generated names.
        width, height = dimensions(settings)
        scale = f"scale={width}:{height}:force_original_aspect_ratio=decrease:force_divisible_by=2"
        if role == "video":
            args += ["-ss",str(layer["offset"]),"-t",str(layer["end"]-layer["start"]),
                     "-vf",f"{scale},fps={settings.fps},format=yuv420p",
                     "-c:v","libx264","-preset","veryfast","-movflags","+faststart"]
        else:
            args += ["-vf",scale,"-frames:v","1","-c:v","png"]
        run_command(args+[name], directory, timeout=180)
        layers.append(dict(layer,file=name))
    return dict(scene,layers=layers)


class SceneRenderError(RuntimeError):
    pass


def cached_scene(cachedir, scene, settings, tools, versions, env, known):
    key = scene_key(scene, settings, versions, known)
    target = cachedir / (key+".mp4")
    with CACHE_LOCKS[int(key[:2],16)%len(CACHE_LOCKS)]:
        check_cancelled()
        if target.is_file() and target.resolve()==target and target.stat().st_size:
            try:
                verify_video(target, tools["ffprobe"], settings, scene["duration"], False)
                return target, True
            except Cancelled:
                raise
            except (ValueError, StopIteration, KeyError, RuntimeError):
                pass
        with tempfile.TemporaryDirectory(dir=cachedir) as temporary:
            working = Path(temporary)
            staged = stage_visuals(scene, working, tools["ffmpeg"], settings)
            if settings.editorial:
                staged["captions"] = []
            renderer = scene.get("renderMode", "hyperframes")
            preset = reel_visual.PRESETS[settings.preset]
            output = working/"scene.mp4"
            try:
                if renderer == "ffmpeg":
                    reel_fallback.render(staged, working, tools["ffmpeg"], dimensions(settings), settings.fps,
                                         preset, settings.captionStyle)
                elif renderer == "remotion":
                    remotion_adapter.render(staged, working, tools["remotion"], dimensions(settings), settings.fps,
                                            preset, settings.captionStyle)
                elif renderer == "blender":
                    blender_adapter.render(staged,working,tools,dimensions(settings),settings.fps,
                                           preset,settings.captionStyle)
                else:
                    source = reel_visual.composition(staged, *dimensions(settings), preset, settings.captionStyle)
                    (working/"index.html").write_text(source, encoding="utf-8")
                    args = [tools["hyperframes"],"render",".","--fps",str(settings.fps),
                            "--workers","1","--output","scene.mp4"]
                    if settings.resolution == 360:
                        args.extend(["--quality","draft"])
                    run_command(args, working, env=env, timeout=420)
                verify_video(output, tools["ffprobe"], settings, scene["duration"], False)
            except Cancelled:
                raise
            except (ValueError, StopIteration, KeyError, RuntimeError, OSError) as exc:
                raise SceneRenderError(f"{renderer}, scena {scene['scene']}: {exc}") from exc
            if renderer=="blender":
                (working/"device.txt").replace(target.with_suffix(".device"))
            output.replace(target)
    return target, False


def render_scenes(folder, cachedir, scenes, settings, tools, versions, env):
    known, clips, hits = {}, [], 0
    cachedir.mkdir(parents=True, exist_ok=True)
    for scene in scenes:
        visual = scene.get("visual", {})
        renderer = visual.get("renderer", "classic")
        candidates, failures = [], []
        hyperframes_scene = scene
        if renderer == "blender":
            if tools.get("blender"):
                candidates.append(("blender",dict(scene,renderMode="blender")))
            else:
                failures.append("Blender jest niedostępny")
            renderer = "hyperframes-2"
            visual = dict(visual,renderer=renderer)
            visual.pop("blender")
            hyperframes_scene = dict(scene,visual=visual)
        if renderer == "remotion":
            runtime = tools["remotion"]
            if runtime["missing"]:
                failures.append("Remotion: brakuje " + ", ".join(runtime["missing"]))
            else:
                candidates.append(("remotion", dict(scene, renderMode="remotion")))
            renderer = "hyperframes-2"
            visual = dict(visual, renderer=renderer)
            hyperframes_scene = dict(scene, visual=visual)
        if renderer != "ffmpeg" and tools.get("hyperframes"):
            candidates.append((renderer, hyperframes_scene))
        elif renderer != "ffmpeg":
            failures.append("HyperFrames lub Chrome jest niedostępny")
        if renderer == "hyperframes-2" and tools.get("hyperframes") and not scene.get("direction") and not scene.get("illustration"):
            classic = {key: value for key, value in visual.items()
                       if key not in {"renderer", "safeZones", "motion", "counter", "treatment"}}
            candidates.append(("classic", dict(scene, visual=classic)))
        if not scene.get("illustration") and (not scene.get("direction") or scene["layers"]):
            candidates.append(("ffmpeg", dict(scene, renderMode="ffmpeg")))
        if not candidates:
            raise ValueError("Brak dostępnego silnika kompozycji ujęcia.")
        for renderer, candidate in candidates:
            try:
                target, cached = cached_scene(cachedir, candidate, settings, tools, versions, env, known)
                break
            except SceneRenderError as exc:
                if renderer == candidates[-1][0]:
                    raise
                failures.append(str(exc))
        if failures:
            scene["renderFallback"] = " · ".join(failures)
        scene["renderer"] = renderer
        if renderer=="blender" and target.with_suffix(".device").is_file():
            scene["device"] = target.with_suffix(".device").read_text(encoding="utf-8").strip()
        hits += int(cached)
        if cached:
            resources.hit("scene")
        clip = folder/f"clip-{scene['scene']:02}.mp4"
        clip.unlink(missing_ok=True)
        try:
            os.link(target, clip)
        except OSError:
            shutil.copyfile(target, clip)
        clips.append(clip)
    return clips, hits


def verify_video(path, ffprobe, settings, duration, audio):
    result = probe(path, ffprobe)
    stream = next(s for s in result["streams"] if s["codec_type"]=="video")
    if (stream["width"],stream["height"]) != dimensions(settings):
        raise ValueError("FFprobe: wynik ma niewłaściwą rozdzielczość")
    if (stream["codec_name"] != "h264" or Fraction(stream["r_frame_rate"]) != settings.fps
            or abs(length_of(result,"video")-duration) > 1/settings.fps + 0.005):
        raise ValueError("FFprobe: niezgodny kodek, klatkaż lub długość filmu")
    if audio and (abs(length_of(result,"audio")-duration)>0.12
                  or not any(s.get("codec_name")=="aac" for s in result["streams"])):
        raise ValueError("FFprobe: niezgodna długość lub format audio")
    return result


def assemble(folder, clips, scenes, settings, audio, ffmpeg, caption_scenes=None):
    transition = settings.transition
    if transition == "preset":
        transition = reel_visual.PRESETS[settings.preset].transition
    transitions = [scene.get("transition",transition) for scene in scenes[1:]]
    transitions = ["cut" if mode=="match" else mode for mode in transitions]
    base = [ffmpeg,"-v","error","-y"]
    # Packet concatenation assumes a shared time base. Remotion and HyperFrames
    # can deliver the same FPS with different clock units.
    mixed = len({scene.get("renderer") for scene in scenes})>1
    if not settings.animation2d and not mixed and all(mode=="cut" for mode in transitions):
        (folder/"clips.txt").write_text("".join(f"file '{p.name}'\n" for p in clips), encoding="ascii")
        inputs = ["-f","concat","-safe","1","-i","clips.txt"]
        video_filter, video_map, audio_index = [], ["-map","0:v:0"], 1
        default_encoder = "copy"
    else:
        inputs, filters, cumulative = [], [], 0
        for i, clip in enumerate(clips):
            inputs += ["-i",clip.name]
            trim = f"trim=end_frame={scenes[i]['frames']}," if settings.animation2d else ""
            filters.append(f"[{i}:v:0]{trim}settb=AVTB,setpts=PTS-STARTPTS,setsar=1,format=yuv420p[v{i}]")
        current = "v0"
        for i, (previous, following, mode) in enumerate(zip(scenes,scenes[1:],transitions),1):
            cumulative += previous["duration"]
            if mode=="cut":
                filters.append(f"[{current}][v{i}]concat=n=2:v=1:a=0,settb=AVTB[join{i}]")
                current = f"join{i}"
                continue
            fade_frames = min(round(settings.fps*0.33), following["frames"]//2, previous["frames"]//2)
            fade = fade_frames/settings.fps
            filters.extend([f"[{current}]tpad=stop_mode=clone:stop={fade_frames}[pad{i}]",
                            f"[pad{i}][v{i}]xfade=transition={TRANSITIONS[mode]}:"
                            f"duration={fade:.9f}:offset={cumulative:.9f}[join{i}]"])
            current = f"join{i}"
        video_filter = ["-filter_complex_threads","1","-filter_complex",";".join(filters)]
        video_map = ["-map",f"[{current}]"]
        default_encoder = "libx264"
        audio_index = len(clips)
    if settings.editorial and reel_audio.write_ass(caption_scenes or scenes,folder/"captions.ass",dimensions(settings),
                                                    settings.captionStyle if settings.animation2d else None):
        if video_filter:
            video_filter[-1] += f";[{current}]ass=captions.ass[captioned]"
            video_map = ["-map","[captioned]"]
        else:
            video_filter = ["-vf","ass=captions.ass"]
        default_encoder = "libx264"
    audio_args = ["-map",f"{audio_index}:a:0","-c:a","aac"] if audio else ["-an"]
    if audio:
        inputs.extend(["-i", audio.name])
    options = {
        "copy":["-c:v","copy"],
        "libx264":["-c:v","libx264","-preset","veryfast","-pix_fmt","yuv420p"],
        "h264_nvenc":["-c:v","h264_nvenc","-preset","p4","-pix_fmt","yuv420p"],
    }

    def encode(name):
        run_command(base+inputs+video_filter+video_map+options[name]+audio_args+
                    ["-t",f"{sum(s['duration'] for s in scenes):.9f}","-movflags","+faststart","video.mp4"],
                    folder, timeout=420)

    if settings.encoder == "cpu":
        encode(default_encoder)
        return dict(encoder=default_encoder, encoderFallback=False)
    if acceleration.nvenc_status(ffmpeg,folder)["state"] == "ready":
        try:
            with resources.measure("gpuSeconds"):
                encode("h264_nvenc")
            return dict(encoder="h264_nvenc", encoderFallback=False)
        except Cancelled:
            raise
        except RuntimeError:
            (folder/"video.mp4").unlink(missing_ok=True)
    encode("libx264")
    return dict(encoder="libx264", encoderFallback=True)


def render(settings, received, root, folder, *, selected=None):
    inputs = [(t,item) for t,item in received if t in ("timeline","json")]
    boards = [item for _,item in inputs if item["filename"]=="storyboard.json"]
    clocks = [item for t,item in inputs if t=="timeline" and item["type"]=="timeline"]
    if not boards and len(clocks)==1:
        boardpath = local_asset(root, clocks[0]).with_name("storyboard.json")
        # A timeline and its storyboard are sibling outputs of the same block.
        boardpath = artifacts.locate(root, dict(clocks[0], path=boardpath.relative_to(root).as_posix()))
    elif len(boards)==1:
        boardpath = local_asset(root,boards[0])
    else:
        raise ValueError("Podłącz jedną oś czasu bloku Storyboard")
    if len(clocks)>1:
        raise ValueError("Podłącz tylko jedną oś czasu")
    board = read_json(boardpath)
    scenes = timeline(board, read_json(local_asset(root,clocks[0])) if clocks else None)
    if settings.animation2d or any(s.illustration for s in scenes):
        if not settings.animation2d or not all(s.illustration and s.visual and
                s.visual.renderer in {"hyperframes-2","remotion"} and not s.direction for s in scenes):
            raise ValueError("Animacja 2D wymaga ilustracji i silnika HyperFrames lub Remotion.")
        if selected and (not 1<=selected[0]<=len(scenes) or not selected[1].illustration or
                         selected[1].narration!=scenes[selected[0]-1].narration):
            raise ValueError("Zmieniono narrację. Wykonaj ponowny odsłuch.")
        placements = [p for p in settings.placements if p.role=="caption"]
        for i,scene in enumerate(scenes,1):
            takes = [item for _,item in received if item["type"]=="audio" and
                     item.get("metadata",{}).get("sceneId")==scene.id]
            if len(takes)!=1:
                raise ValueError("Brak zatwierdzonego nagrania dla sceny "+scene.id)
            placements.append(Placement(scene=i,role="voice",source=takes[0]["node"],filename=takes[0]["filename"]))
        # Code reels may render at 30 fps; editorial and illustrated 2D reels keep their 24 fps timing.
        code = all(s.illustration.style=="code" for s in scenes)
        settings = settings.model_copy(update=dict(editorial=True,voice="none",showTitles=False,subtitles=True,
                                                  placements=placements,smartCaptions=True,
                                                  fps=settings.fps if code and settings.fps in (24,30) else 24))
    if selected:
        index, edited = selected
        if not 1 <= index <= len(scenes):
            raise ValueError("Wybranej sceny nie ma w storyboardzie wykonania")
        previous = board["scenes"][index-1]
        if edited.id and edited.id != previous["id"]:
            raise ValueError("Kolejność storyboardu jest inna niż w wykonaniu źródłowym")
        entry = dict(storyboard.build([edited.model_copy(update={"id":previous["id"]})],"")[0]["scenes"][0])
        entry.update({key:previous[key] for key in ("visualAsset","motionAsset") if key in previous})
        if edited.mediaSource and edited.mediaSource != previous.get("mediaSource"):
            matches = [item for _,item in received if item["node"]==edited.mediaSource and item["type"] in ("image","video")]
            if len(matches) != 1:
                raise ValueError("Wybrane media sceny nie są dostępne w wykonaniu źródłowym")
            item = matches[0]
            entry.pop("motionAsset",None)
            entry["visualAsset"] = dict(node=item["node"],id=item["id"])
        board = dict(board, scenes=[entry])
        scenes = storyboard.scenes_of([entry])
        settings = settings.model_copy(update={"placements":[placement.model_copy(update={"scene":1})
            for placement in settings.placements if placement.scene==index]})
    tools = {name:resolve_tool(name) for name in ("ffmpeg","ffprobe","hyperframes")}
    if not tools["ffmpeg"] or not tools["ffprobe"]:
        raise ValueError("Produkcja rolki wymaga FFmpeg i FFprobe")
    chrome = resolve_tool("chrome")
    env = {}
    versions = {"template": fingerprint(Path(reel_visual.__file__),{}), "pipeline":fingerprint(Path(__file__),{}),
                "hyperframesEngine": fingerprint(Path(hyperframes_engine.__file__),{}),
                "ffmpegFallback": fingerprint(Path(reel_fallback.__file__),{})}
    compiled = compile_scenes(settings, scenes, received, root, tools["ffprobe"], folder, board["scenes"])
    editorial_reel = settings.animation2d and any(s.illustration and s.illustration.style=="editorial" for s in scenes)
    if editorial_reel and not all(s.illustration.style=="editorial" for s in scenes):
        raise ValueError("Wszystkie sceny rolki Editorial wymagają kompozycji Editorial.")
    if settings.animation2d:
        from backend import illustration
        versions["illustration"] = fingerprint(Path(illustration.__file__),{})
        if any(s.illustration.style=="code" for s in scenes):
            from backend import code_video
            versions["illustration"] = [versions["illustration"],fingerprint(Path(code_video.__file__),{}),
                                        *[fingerprint(f,{}) for f in sorted(code_video.BLOCKS.glob("*"))]]
        if editorial_reel:
            versions["illustration"] = [versions["illustration"],fingerprint(Path(editorial.__file__),{}),
                                        fingerprint(Path(editorial.__file__).with_name("editorial.json"),{})]
    shots = compiled
    if any(scene.direction for scene in scenes):
        settings = settings.model_copy(update={"editorial":True})
        references = {}
        for scene in scenes:
            for shot in scene.direction.shots if scene.direction else ():
                for name in (shot.reference,shot.foreground):
                    if not name or name in references:
                        continue
                    matches = [item for _,item in received if item["node"]==name and item["type"] in ("image","video")]
                    if len(matches)!=1:
                        raise ValueError(f"Ujęcie wymaga jednego obrazu lub filmu z bloku {name}.")
                    item = matches[0]
                    path = local_asset(root,item)
                    layer = dict(role=item["type"],path=path,node=name,offset=0,gain=1,fadeIn=0,fadeOut=0)
                    if item["type"]=="video":
                        layer["length"] = length_of(media.probe(path,path.suffix[1:]),"video")
                    references[name] = layer
        shots = director.expand(compiled,scenes,settings.fps,references)
        versions["director"] = fingerprint(Path(director.__file__),{})
    if any(scene.get("productionMode") for scene in compiled):
        versions["art"] = fingerprint(Path(scene_art.__file__),{})
    if any(scene.get("visual",{}).get("composition") for scene in compiled):
        from backend import scene_composition
        versions["composition"] = fingerprint(Path(scene_composition.__file__),{})
    if any(scene.get("visual",{}).get("renderer")=="blender" for scene in shots):
        tools["blender"] = resolve_tool("blender")
        if tools["blender"]:
            versions["blender"] = dict(binary=Path(tools["blender"]).stat().st_mtime_ns,
                templates=[fingerprint(path,{}) for path in (Path(blender_adapter.__file__),blender_adapter.SCRIPT)])
    if any(scene.get("visual",{}).get("renderer")=="remotion" for scene in shots):
        runtime = tools["remotion"] = remotion_adapter.detect(resolve_tool("node"), chrome)
        if not runtime["missing"]:
            versions["remotion"] = dict(packages=runtime["versions"], templates=[
                fingerprint(path,{}) for path in (Path(remotion_adapter.__file__),
                    remotion_adapter.SOURCE/"scene.jsx",remotion_adapter.SOURCE/"render.cjs")],
                chrome=Path(chrome).stat().st_mtime_ns, node=Path(runtime["node"]).stat().st_mtime_ns)
    if chrome and tools["hyperframes"] and any(scene.get("visual",{}).get("renderer")!="ffmpeg" for scene in shots):
        env = dict(tool_environment("node","ffmpeg","ffprobe"), HYPERFRAMES_BROWSER_PATH=chrome,
                   HYPERFRAMES_NO_TELEMETRY="1", HYPERFRAMES_CHROME_SANDBOX="1")
        try:
            versions["hyperframes"] = run_command([tools["hyperframes"],"--version"],folder,env=env,timeout=15)
            browser = Path(chrome).stat()
            versions["browser"] = (browser.st_size, browser.st_mtime_ns)
        except Cancelled:
            raise
        except (OSError, RuntimeError):
            tools["hyperframes"] = None
    else:
        tools["hyperframes"] = None
    for name in ("ffmpeg","ffprobe"):
        versions[name] = run_command([tools[name],"-version"],folder,timeout=15).splitlines()[0]
    if settings.animation2d:
        from backend import animation, word_captions
        approvals = {item["metadata"]["sceneId"]:item["metadata"]["speechCheck"]
                     for _,item in received if item["type"]=="audio" and
                     item.get("metadata",{}).get("speechCheck",{}).get("adapter")=="whisperx"}
        if approvals:
            for scene in compiled:
                check = approvals.get(scene["id"])
                if not check or len(scene["captions"])!=1 or scene["captions"][0]["text"]!=check["script"]:
                    raise ValueError("Napisy muszą odpowiadać zatwierdzonej narracji.")
                scene["speechCheck"] = check
                scene["captions"] = word_captions.align(scene["captions"][0],check["words"])
        else:
            word_captions.transcribe(compiled,folder/"sound.wav",root/"cache"/"word-captions")
        for scene in compiled:
            word_captions.require_complete(scene["speechCheck"])
            animation.synchronize(scene)
        if editorial_reel:
            for i,scene in enumerate(compiled):
                editorial.synchronize(scene,final=i==len(compiled)-1)
            editorial.soundtrack(compiled,folder,root/"cache"/"editorial-audio",tools["ffmpeg"])
            editorial.gate(compiled,settings)
    clips, hits = render_scenes(folder,root/"cache"/"reel-v3",shots,settings,tools,versions,env)
    audio = reel_audio.mix_audio(folder,compiled,tools["ffmpeg"],settings.ducking,normalize=settings.editorial)
    if not settings.animation2d and settings.editorial and audio and settings.subtitles and settings.voice=="pl-PL":
        reel_audio.align_speech(compiled,audio)
    encoding = assemble(folder,clips,shots,settings,audio,tools["ffmpeg"],compiled)
    duration = sum(s["duration"] for s in compiled)
    try:
        info = verify_video(folder/"video.mp4",tools["ffprobe"],settings,duration,audio is not None)
    except ValueError as exc:
        last = compiled[-1]
        raise reel_quality.SceneIssue(last["id"],last["scene"],"timing_error",str(exc),
                                     "Sprawdź ustawienia FPS i długości końcowej sceny.") from exc
    info["qualityReport"] = reel_quality.analyze(folder/"video.mp4",compiled,dimensions(settings),
                                                settings.captionStyle,settings.fps,info,tools["ffmpeg"])
    if editorial_reel:
        info["qualityReport"]["editorial"] = editorial.verify(folder/"video.mp4",tools["ffprobe"],folder,compiled)
    if settings.editorial:
        info["qualityReport"]["scope"] = "technical"
        info["qualityReport"]["visualReview"] = "manual"
    if settings.animation2d:
        info["qualityReport"]["speechChecks"] = [dict(scene=s["id"],**s["speechCheck"]) for s in compiled]
    info.update(**encoding,cacheHits=hits,scenes=len(compiled),quality="preview" if settings.resolution==360 else "final")
    clips, start = [], 0
    for scene in compiled:
        group = [s for s in shots if s.get("parent",s["id"])==scene["id"]]
        scene["renderer"] = group[0]["renderer"]
        end = start+scene["duration"]
        layers = [{k:v for k,v in x.items() if k not in ("path","length")} for x in scene["layers"]]
        clip = dict(scene=scene["id"],start=start,end=end,duration=scene["duration"],layers=layers,
                    renderer=scene["renderer"])
        if "renderFallback" in scene:
            clip["renderFallback"] = scene["renderFallback"]
        if "device" in scene:
            clip["device"] = scene["device"]
        for field in ("productionMode","stockLicense"):
            if field in scene:
                clip[field] = scene[field]
        if scene.get("visual"):
            clip.update(visual=scene["visual"],transition=scene["transition"])
        if scene.get("illustration"):
            clip.update(illustration=scene["illustration"],beat=scene.get("beat"),captions=scene["captions"])
        if group[0].get("direction"):
            clip["shots"] = [dict(s["direction"],frames=s["frames"],renderer=s["renderer"],
                                  transition=s["transition"],sources=[l.get("node") for l in s["layers"]])
                             for s in group]
        clips.append(clip)
        start = end
    chart = dict(version=1, duration=start, tracks=[dict(type="scenes",clips=clips)])
    info["sceneRenderers"] = [s["renderer"] for s in shots]
    if shots is not compiled:
        info["shots"] = len(shots)
    info["rendererFallbacks"] = sum("renderFallback" in s for s in shots)
    chart_path = folder/"reel-timeline.json"
    chart_path.write_text(json.dumps(chart,ensure_ascii=False,indent=2),encoding="utf-8")
    quality_path = folder/"quality-report.json"
    quality_path.write_text(json.dumps(info["qualityReport"],ensure_ascii=False,indent=2),encoding="utf-8")
    outputs = [(chart_path,"timeline",None),(quality_path,"json",None)]
    width, height = dimensions(settings)
    for scene in shots:
        clip = scene
        if scene.get("visual", {}).get("renderer") in {"hyperframes-2", "remotion", "blender","ffmpeg"} or clip["renderer"] == "ffmpeg":
            outputs.append((folder/f"clip-{scene['scene']:02}.mp4", "video",
                            {"scenePreview": True, "scene": scene["id"], "shot":scene.get("shot"), "duration": scene["duration"],
                             "renderer": clip["renderer"], "width": width, "height": height}))
    srt = folder/"captions.srt"
    if reel_audio.write_srt(compiled,srt):
        outputs.append((srt,"subtitles",None))
    if audio:
        outputs.append((audio,"audio",None))
    return info, outputs
