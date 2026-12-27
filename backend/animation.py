"""Local illustration and narration bindings for the 2D project."""
import math
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from backend import editorial, local_llm, narration, code_video
from backend.processes import run_command
from backend.tool_resolver import resolve_tool


Style = Literal["flat","parallax","cartoon","motion","paper","infographic","editorial","code"]


class Illustration(BaseModel):
    model_config = ConfigDict(extra="forbid")
    style: Style = "flat"
    action: Literal["arrive","nectar","collect","flight","transfer","seed","explore","explain","compare"] = "explore"
    anchor: str | None = Field(default=None,max_length=64)
    expression: Literal["happy","curious","focused"] = "happy"
    pose: Literal["fly","hover","land"] = "fly"
    design: editorial.Design | None = None
    code: code_video.Component | None = None


class Studio(BaseModel):
    model_config = ConfigDict(extra="forbid")
    duration: int = Field(default=15,ge=4,le=60,strict=True)
    style: Style = "flat"
    local: local_llm.Settings | None = None
    motion: editorial.MotionStyle = "editorial-animation"
    director: editorial.Director | None = None

    @model_validator(mode="after")
    def editorial_reel(self):
        if self.director and (self.style!="editorial" or self.local):
            raise ValueError("Creative Director działa w stylu Editorial bez lokalnego planera.")
        if self.style=="editorial" and self.duration!=editorial.SECONDS:
            raise ValueError("Rolka Editorial trwa dokładnie 30 s.")
        return self


class Voice(BaseModel):
    model_config = ConfigDict(extra="forbid")
    alignment: Literal["whisper","whisperx"] = "whisper"
    alignmentDevice: Literal["auto","cpu","cuda"] = "auto"
    speech: narration.Voice = Field(default_factory=lambda:narration.Voice(provider="piper",piperVoice="darkman"))
    asset: str | None = Field(default=None,pattern=r"^[a-f0-9]{32}$")
    referenceAsset: str | None = Field(default=None,pattern=r"^[a-f0-9]{32}$")
    referenceApproved: bool = Field(default=False,strict=True)
    cuts: list[float] = Field(default_factory=list,max_length=11)
    # Timing grid of the takes; a fixed-length reel (fit) never cuts speech: it reads faster or asks for less text.
    fps: Literal[24,30] = 24
    fit: bool = Field(default=False,strict=True)

    @model_validator(mode="after")
    def explicit_voice(self):
        if self.speech.provider=="auto":
            raise ValueError("Wybierz konkretny głos do odsłuchu.")
        if self.referenceAsset and (self.asset or self.speech.provider!="chatterbox" or not self.referenceApproved):
            raise ValueError("Potwierdź zgodę na użycie nagrania referencyjnego w Chatterbox.")
        return self


def script(config, entries, topic, plan):
    from backend import storyboard
    if not topic.strip():
        raise ValueError("Wpisz temat animacji.")
    # A director without consent keeps the scenes typed in the block.
    if config.local or (config.director and config.director.consent):
        entries = plan(config,topic)
    if not entries or len(entries)>12:
        raise ValueError("Wpisz od 1 do 12 scenariuszowych kwestii lub wybierz lokalny planer.")
    scenes = []
    for i,entry in enumerate(entries):
        line = entry.get("narration") or entry["text"]
        art = dict(entry.get("illustration") or {},style=config.style)
        if "action" not in art:
            art["action"] = ("explore","explain","compare")[i%3]
        bars = (entry.get("visual") or {}).get("bars",[])
        visual = dict(renderer="hyperframes-2" if i%2==0 else "remotion",
                      template="cinematic-storytelling",overlay="none",transition="cut",bars=bars)
        if config.style=="code":
            params = code_video.Component.model_validate(art.get("code") or {})
            art = dict(style="code",code=params.model_dump(),anchor=art.get("anchor"))
            chosen = entry.get("visual") or {}
            visual.update(renderer=chosen.get("renderer") if chosen.get("renderer")=="remotion" else "hyperframes-2",
                          transition=chosen.get("transition") or "cut",bars=[])
        if config.style=="editorial":
            # Narration timing is unknown here; layer times are fixed after the takes.
            base = editorial.default_design(i,entry["text"],line,config.motion).model_dump()
            design = dict(base,**{k:v for k,v in (art.get("design") or {}).items() if v not in (None,[],"")})
            art = dict(style="editorial",anchor=art.get("anchor"),design=design)
            visual.update(renderer="hyperframes-2",transition=design["transition"])
        if art.get("anchor") and art.get("action")=="seed":
            visual["transition"]="crossfade"
        if config.style=="infographic" and bars:
            art["action"]="compare"
        elif config.style=="motion":
            art["action"]="explain"
        scenes.append(dict(text=entry["text"],narration=line,duration=config.duration/len(entries),
                           visualPrompt=entry.get("visualPrompt",""),illustration=art,visual=visual))
    return storyboard.build(scenes,"")


def recordings(root, folder, board, voice):
    """Keep the original takes. Imported audio uses explicit cuts, never a tempo filter."""
    from backend import reel, storyboard, media
    scenes = board["scenes"]
    lines = [s["narration"] for s in scenes]
    reference = None
    if voice.asset:
        path, item = media.find(root,voice.asset)
        if item["type"]!="audio":
            raise ValueError("Wybierz nagranie lektora.")
        length = reel.length_of(media.probe(path,path.suffix[1:]),"audio")
        cuts = [0,*voice.cuts,length]
        if len(cuts)!=len(lines)+1 or not all(a<b for a,b in zip(cuts,cuts[1:])):
            raise ValueError("Podaj czasy cięć nagrania w sekundach, po jednym między scenami.")
        tracks = []
        for i,(start,end) in enumerate(zip(cuts,cuts[1:])):
            target = folder/f"voice-{i:02}.wav"
            run_command([resolve_tool("ffmpeg"),"-v","error","-y","-protocol_whitelist","file",
                         "-i",str(path),"-ss",str(start),"-t",str(end-start),"-vn","-c:a","pcm_s16le",
                         str(target)],folder,timeout=90)
            tracks.append(target)
    else:
        if voice.referenceAsset:
            reference,item = media.find(root,voice.referenceAsset)
            if item["type"]!="audio" or reference.suffix!=".wav":
                raise ValueError("Nagranie referencyjne musi być plikiem WAV.")
            length = reel.length_of(media.probe(reference,"wav"),"audio")
            if not 3<=length<=30:
                raise ValueError("Nagranie referencyjne musi trwać od 3 do 30 sekund.")
            from backend.word_captions import check_reference
            check_reference(reference,folder)
        if any(s.get("illustration",{}).get("style")=="code" for s in scenes):
            tracks = code_video.cached_speech(root,folder,lines,voice.speech,reference)
        else:
            tracks = narration.synthesize(folder,lines,"pl-PL",voice.speech,reference=reference)
    def measure(tracks):
        lengths = [reel.length_of(reel.probe(p,resolve_tool("ffprobe")),"audio") for p in tracks]
        frames = [max(12,math.ceil(d*rate)) for d in lengths]
        if voice.speech.provider in ("chatterbox","xtts","canora") and not voice.asset:
            for i in range(len(frames)-1):
                frames[i] += round(voice.speech.pause*rate)
        return lengths, frames
    rate = voice.fps
    lengths, frames = measure(tracks)
    target = round(board["duration"]*rate)
    editorial_reel = any((s.get("illustration") or {}).get("style")=="editorial" for s in scenes)
    if sum(frames)>target and (editorial_reel or voice.fit):
        # A fixed-length reel never cuts speech: synthesize faster (at most twice, since engines speed up
        # less than the tempo factor and pauses keep their length), then ask for a shorter script.
        for _ in range(2):
            speed = min(1.25,voice.speech.speed*sum(frames)/target*1.03)
            # Chatterbox has no tempo control (its pace follows the voice prompt), so a retake would not help.
            if sum(frames)<=target or voice.asset or speed<=voice.speech.speed or voice.speech.provider=="chatterbox":
                break
            voice = voice.model_copy(update={"speech":voice.speech.model_copy(update={"speed":round(speed,3)})})
            tracks = narration.synthesize(folder,lines,"pl-PL",voice.speech,reference=reference)
            lengths, frames = measure(tracks)
        if sum(frames)>target:
            extra = (sum(frames)-target)/rate
            raise ValueError(f"Narracja trwa {sum(frames)/rate:.1f} s przy tempie {voice.speech.speed:g}, a rolka "
                             f"{target/rate:g} s. Skróć scenariusz o około {math.ceil(extra*editorial.WORDS_PER_SECOND)} słów.")
    spare = max(0,target-sum(frames))
    # An editorial reel reads one continuous narration: scenes cut where the next sentence starts,
    # and the spare time goes to the closing scene instead of silences at every cut.
    continuous = editorial_reel or voice.fit
    elapsed = 0
    for i,scene in enumerate(scenes):
        extra = (spare if i==len(scenes)-1 else 0) if continuous else \
            round((i+1)*spare/len(scenes))-round(i*spare/len(scenes))
        start = round(elapsed*1000/rate)
        elapsed += frames[i]+extra
        scene["duration"] = (round(elapsed*1000/rate)-start)/1000
    timed, _ = storyboard.build(scenes,"")
    files = [(p,"audio",dict(sceneId=s["id"],duration=d)) for p,s,d in zip(tracks,scenes,lengths)]
    if not voice.asset and voice.speech.provider=="chatterbox":
        import json
        metrics = json.loads((tracks[0].parent/"metrics.json").read_text(encoding="utf-8"))
        for _,_,meta in files:
            meta["voice"] = {key:metrics[key] for key in ("provider","model","language","token","voice","style")}
    return timed, files


def approved(edited, original):
    """Visual edits can reuse a take, but changing its script requires another audition."""
    if not edited:
        return original
    if len(edited)!=len(original):
        raise ValueError("Zmień liczbę scen w scenariuszu i ponów odsłuch.")
    result = []
    for item,source in zip(edited,original):
        if item.get("narration")!=source["narration"]:
            raise ValueError("Zmień tekst w scenariuszu i ponów odsłuch.")
        result.append(dict(source,**{k:item[k] for k in ("visual","illustration","variation") if k in item}))
    return result


def synchronize(scene):
    """Anchor a visual action to an observed word, without changing speech or caption timing."""
    from backend.word_captions import normalize
    anchor = scene["illustration"].get("anchor")
    if not anchor:
        return
    word = next((w for cue in scene["captions"] for w in cue.get("words",[])
                 if normalize(w["text"])==normalize(anchor)),None)
    if word:
        scene["beat"] = round(word["start"],3)
