"""Polish narration alignment. The optional runtime lives outside the Studio environment."""
import hashlib
import json
import tempfile
import unicodedata
import wave
from array import array
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from backend import word_captions
from backend.processes import run_command
from backend.tool_resolver import data_roots, tool_environment

MODEL = "jonatasgrosman/wav2vec2-large-xlsr-53-polish"
REVISION = "6b1cea36bd8bc5f65ec8081667cd9c0207d51970"
WORKER = Path(__file__).with_name("forced_worker.py")


class Correction(BaseModel):
    model_config = ConfigDict(extra="forbid",allow_inf_nan=False)
    index: int = Field(ge=0,le=499,strict=True)
    start: float = Field(ge=0)
    end: float = Field(gt=0)


def runtime():
    for root in data_roots():
        home = root/"whisperx-pl"
        python = home/".venv"/"Scripts"/"python.exe"
        if python.is_file() and (home/"model"/"pytorch_model.bin").is_file() and (home/"verified.json").is_file():
            return home,python
    return None


def voiced(path,start,end):
    """Reject silence, including manually selected silent intervals."""
    with wave.open(str(path)) as wav:
        rate = wav.getframerate()
        if wav.getsampwidth()!=2 or not 0<=start<end<=wav.getnframes()/rate:
            return False
        wav.setpos(round(start*rate))
        data = array("h",wav.readframes(round(end*rate)-wav.tell()))
        # A short fricative can have fewer than 8 ms of peaks above the
        # threshold while still carrying substantial energy throughout.
        return (len(data)>=.02*rate*wav.getnchannels() and
                sum(x*x for x in data)>=len(data)*130**2)


def evaluate(text,path,duration,observations,manual=()):
    tokens = unicodedata.normalize("NFC",text).split()
    if len(tokens)!=len(observations):
        raise ValueError("Niepełny wynik wyrównania.")
    corrections = {c.index:c for c in manual}
    if len(corrections)!=len(manual) or any(i>=len(tokens) for i in corrections):
        raise ValueError("Niepoprawny indeks korekty słowa.")
    words, unresolved = [], []
    with wave.open(str(path)) as wav:
        duration = min(duration,wav.getnframes()/wav.getframerate())
    for i,token in enumerate(tokens):
        entry = observations[i]
        start,end = entry.get("start"),entry.get("end")
        reason = entry.get("reason")
        # WhisperX's final CTC frame can extend one 20 ms stride past EOF.
        if i==len(tokens)-1 and isinstance(end,(float,int)) and duration<end<=duration+.021:
            end = duration
        if not reason and (not isinstance(start,(float,int)) or not isinstance(end,(float,int))
                           or not 0<=start<end<=duration):
            reason = "boundary"
        if not reason and not voiced(path,start,end):
            reason = "silence"
        if i in corrections:
            if not reason or reason=="silence":
                raise ValueError("Korekta dotyczy tylko nierozstrzygniętego słowa z mową.")
            start,end = corrections[i].start,corrections[i].end
            if end>duration or not voiced(path,start,end):
                raise ValueError("Korekta wykracza poza nagranie lub wskazuje ciszę.")
            reason = None
        if reason:
            unresolved.append(dict(index=i,text=token,reason=reason))
        else:
            words.append(dict(text=token,start=start,end=end,index=i,manual=i in corrections))
    if any(a["end"]>b["start"] for a,b in zip(words,words[1:])):
        raise ValueError("Znaczniki słów nachodzą na siebie.")
    return words,unresolved


def align(scenes, folder, cache, device="auto"):
    """Keep automatic observations separate from user edits and the final subtitle clock."""
    cache.mkdir(parents=True,exist_ok=True)
    worker_hash = hashlib.sha256(WORKER.read_bytes()).hexdigest()
    batch = []
    records = []
    for scene in scenes:
        audio = next(l["path"] for l in scene["layers"] if l["role"]=="voice")
        cue, = scene["captions"]
        text = cue["text"]
        with audio.open("rb") as source:
            digest = hashlib.file_digest(source,"sha256").hexdigest()
        key = hashlib.sha256(f"{REVISION}:{device}:{digest}:{text}:{worker_hash}".encode()).hexdigest()
        target = cache/(key+".json")
        records.append((scene,audio,cue,target))
        if not target.is_file():
            batch.append((target,dict(path=str(audio),text=text)))
    if batch:
        installed = runtime()
        if not installed:
            raise ValueError("WhisperX PL niedostępny. Wybierz Whisper lub zainstaluj lokalny model.")
        home,python = installed
        env = dict(tool_environment("ffmpeg"),HF_HUB_OFFLINE="1",TRANSFORMERS_OFFLINE="1",
                   HF_HUB_DISABLE_TELEMETRY="1",HF_HOME=str(home/"cache"),HF_HUB_DISABLE_PROGRESS_BARS="1")
        with tempfile.TemporaryDirectory(dir=folder) as temp:
            cwd = Path(temp)
            run_command([str(python),"-I",str(WORKER),str(home)],cwd,timeout=420,env=env,
                        stdin=json.dumps(dict(device=device,takes=[row for _,row in batch]),ensure_ascii=False))
            result = json.loads((cwd/"alignment.json").read_text(encoding="utf-8"))
            for i,((target,_),rows) in enumerate(zip(batch,result["results"],strict=True)):
                output = cwd/f"{i}.json"
                output.write_text(json.dumps(dict(device=result["device"],rows=rows)),encoding="utf-8")
                output.replace(target)
    for scene,audio,cue,target in records:
        result = json.loads(target.read_text(encoding="utf-8"))
        words,unresolved = evaluate(cue["text"],audio,cue["end"],result["rows"])
        scene["speechCheck"] = dict(adapter="whisperx",device=result["device"],script=cue["text"],
            observations=result["rows"],unresolved=unresolved,missing=[w["text"] for w in unresolved],
            extra=[],substitutions=[],untimed=[],transcript="",coverage=len(words)/len(result["rows"]),
            timingValid=True,status="unverified" if unresolved else "complete")
        scene["captions"] = word_captions.align(cue,words) if words else [cue]


def correct(check, path, duration, corrections=()):
    words, unresolved = evaluate(check["script"],path,duration,check["observations"],corrections)
    if unresolved:
        raise ValueError("Pozostały nierozstrzygnięte słowa. Sprawdź nagranie i czasy.")
    return dict(check,coverage=1,missing=[],unresolved=[],status="complete",words=words,
                corrections=[c.model_dump() for c in corrections])
