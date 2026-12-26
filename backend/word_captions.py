"""Polish narration alignment and shared ASS events for preview and export."""
import re
import json
import hashlib
import tempfile
import unicodedata
import wave
from array import array
from difflib import SequenceMatcher
from pathlib import Path

from backend import acceleration
from backend.tool_resolver import resolve_tool, tool_environment
from backend.processes import run_command


def normalize(word):
    word = unicodedata.normalize("NFC",word).casefold()
    return re.sub(r"[^\w]","",word)


def matched_words(tokens, observed):
    spoken = [w for w in observed if normalize(w["text"])]
    matcher = SequenceMatcher(None,[normalize(t) for t in tokens],
                              [normalize(w["text"]) for w in spoken],autojunk=False)
    timed = {}
    for tag,a,b,c,d in matcher.get_opcodes():
        if tag=="equal":
            for i,j in zip(range(a,b),range(c,d)):
                timed[i] = spoken[j]
    return timed


def align(cue, observed):
    tokens = cue["text"].split()
    timed = matched_words(tokens,observed)
    if not timed:
        raise ValueError("Whisper nie rozpoznał słów sceny. Sprawdź nagranie i tekst.")
    groups = []
    start = 0
    for i,token in enumerate(tokens):
        if i>start and (i-start>=6 or len(" ".join(tokens[start:i+1]))>36 or
                        (i-start>=3 and tokens[i-1].endswith((",",".","!","?")))):
            if i in timed:
                groups.append((start,i))
                start = i
    groups.append((start,len(tokens)))
    result = []
    for a,b in groups:
        left = cue["start"] if a==0 else timed[a]["start"]
        right = cue["end"] if b==len(tokens) else timed[b]["start"]
        if right<=left:
            raise ValueError("Niepoprawne czasy słów Whisper.")
        words = [dict(timed[i],text=tokens[i],index=i-a) for i in range(a,b) if i in timed]
        result.append(dict(start=left,end=right,text=" ".join(tokens[a:b]),words=words))
    return result


def tail_signal(path, after):
    """Energy is evidence of sound, never evidence of a particular word."""
    with wave.open(str(path)) as wav:
        rate = wav.getframerate()
        if wav.getsampwidth()!=2:
            return None
        wav.setpos(min(wav.getnframes(),max(0,round(after*rate))))
        data = array("h",wav.readframes(wav.getnframes()-wav.tell()))
        return sum(abs(value)>260 for value in data) >= rate*wav.getnchannels()*.012


def tail_window(take, target, boundary):
    """A second independent decode, retaining speech context and a quiet right edge."""
    with wave.open(str(take)) as source, wave.open(str(target),"wb") as out:
        rate = source.getframerate()
        start = max(0,round((boundary-.74)*rate))
        source.setpos(start)
        out.setparams(source.getparams())
        out.writeframes(source.readframes(source.getnframes()-start))
        out.writeframes(bytes(rate*source.getsampwidth()*source.getnchannels()))
        return start/rate


def recover(tokens, words, retry, offset, duration):
    """Only accept independently recognized words with measured, nonoverlapping times."""
    matched = matched_words(tokens,words)
    recovered = []
    boundary = matched[max(matched)]["end"] if matched else 0
    for token in tokens[max(matched,default=-1)+1:]:
        candidate = next((w for w in retry if normalize(w["text"])==normalize(token)
                          and boundary<=w["start"]+offset<w["end"]+offset<=duration),None)
        if not candidate:
            break
        observed = dict(candidate,start=round(candidate["start"]+offset,4),end=round(candidate["end"]+offset,4))
        # A cropped decode may replace an overlapping ASR spelling error.
        words[:] = [w for w in words if w["end"]<=observed["start"]]
        words.append(observed)
        boundary = observed["end"]
        recovered.append(token)
    return recovered


def report(text, words, duration, signal, recovered):
    tokens = text.split()
    matched = matched_words(tokens,words)
    missing = [word for i,word in enumerate(tokens) if i not in matched]
    extras = [word["text"] for word in words if word not in matched.values()]
    valid = all(0<=word["start"]<word["end"]<=duration and
                (not i or words[i-1]["end"]<=word["start"]) for i,word in enumerate(words))
    if not missing:
        state = "recovered" if recovered else "complete"
    elif len(tokens)-1 not in matched and signal is False:
        state = "silentTail"
    else:
        state = "unverified"
    substitutions = []
    matcher = SequenceMatcher(None,list(map(normalize,tokens)),[normalize(w["text"]) for w in words],autojunk=False)
    for tag,a,b,c,d in matcher.get_opcodes():
        if tag=="replace":
            substitutions.append(dict(expected=" ".join(tokens[a:b]),observed=" ".join(w["text"] for w in words[c:d])))
    return dict(script=text,transcript=" ".join(w["text"] for w in words),substitutions=substitutions,
                coverage=round(len(matched)/max(1,len(tokens)),4),missing=missing,extra=extras,
                recovered=recovered,status=state,timingValid=valid)


def require_polish(check):
    if check.get("language")!="pl" or check.get("confidence",0)<.5:
        raise ValueError("Odrzucono narrację. Nie potwierdzono języka polskiego.")


def require_complete(check):
    require_polish(check)
    if (check.get("coverage")!=1 or not check.get("timingValid") or
            any(check.get(k) for k in ("extra","missing","substitutions","untimed"))):
        raise ValueError("Odrzucono narrację. Wymagane jest pełne dopasowanie słów i poprawne czasy.")


def corroborated(tokens, original, candidate, duration):
    """A prompt may disambiguate spelling, but cannot supply an absent utterance."""
    if len(original)!=len(candidate) or len(candidate)!=len(tokens):
        return False
    if any(normalize(t)!=normalize(w["text"]) for t,w in zip(tokens,candidate)):
        return False
    for i,(before,after) in enumerate(zip(original,candidate)):
        if not 0<=after["start"]<after["end"]<=duration or (i and candidate[i-1]["end"]>after["start"]):
            return False
        if min(before["end"],after["end"])<=max(before["start"],after["start"]):
            return False
        if SequenceMatcher(None,normalize(before["text"]),normalize(after["text"])).ratio()<.7:
            return False
    return True


def analyze_takes(binary, model, paths, folder, mode="gpu"):
    python = acceleration.whisper_python(binary)
    if not python:
        raise ValueError("Brak lokalnego Pythona Whisper.")
    device,_ = acceleration.whisper_device(mode,binary,folder)
    worker = Path(__file__).with_name("polish_whisper.py")
    run_command([python,"-I",str(worker),str(model),device,*map(str,paths)],folder,
                timeout=420,env=tool_environment("ffmpeg","ffprobe"))


JOINT_SECONDS = 28
CONFIDENT_OTHER = .8


def joint_groups(paths):
    """Consecutive takes with one WAV format, up to Whisper's 30 s detection window."""
    groups, seconds, params = [], 0, None
    for i,path in enumerate(paths):
        with wave.open(str(path),"rb") as take:
            length = take.getnframes()/take.getframerate()
            current = take.getparams()[:3]
        if not groups or current!=params or seconds+length>JOINT_SECONDS:
            groups.append([])
            seconds, params = 0, current
        groups[-1].append(i)
        seconds += length
    return groups


def detect_languages(scenes,folder,device="auto"):
    """Judge the narration language on joined takes. A 2-4 s clip alone is too short for
    Whisper base: the same Polish voice was reported as Ukrainian at random. A take still
    fails when it is confidently another language on its own."""
    binary = resolve_tool("whisper")
    model = Path.home()/".cache/whisper/base.pt"
    if not binary or not model.is_file():
        raise ValueError("Kontrola języka wymaga lokalnego Whisper base.")
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        cwd = Path(temp)
        paths = []
        for i,scene in enumerate(scenes):
            local = cwd/f"take-{i:02}.wav"
            local.write_bytes(scene["layers"][0]["path"].read_bytes())
            local.with_suffix(".detect").touch()
            paths.append(local)
        groups = joint_groups(paths)
        joints = []
        for g,members in enumerate(groups):
            joint = cwd/f"joint-{g:02}.wav"
            with wave.open(str(joint),"wb") as out:
                for i in members:
                    with wave.open(str(paths[i]),"rb") as take:
                        if i==members[0]:
                            out.setparams(take.getparams())
                        out.writeframes(take.readframes(take.getnframes()))
            joint.with_suffix(".detect").touch()
            joints.append(joint)
        analyze_takes(binary,model,paths+joints,cwd,"cpu" if device=="cpu" else "auto")
        for members,joint in zip(groups,joints):
            shared = json.loads(joint.with_suffix(".json").read_text(encoding="utf-8"))
            for i in members:
                alone = json.loads(paths[i].with_suffix(".json").read_text(encoding="utf-8"))
                language, confidence = shared["language"], shared["confidence"]
                if alone["language"]!="pl" and alone["confidence"]>=CONFIDENT_OTHER:
                    language, confidence = alone["language"], alone["confidence"]
                scenes[i]["speechCheck"].update(language=language,confidence=confidence,languageScope="joint",
                                                takeLanguage=alone["language"],takeConfidence=alone["confidence"])


def check_reference(path,folder):
    binary = resolve_tool("whisper")
    model = Path.home()/".cache/whisper/base.pt"
    if not binary or not model.is_file():
        raise ValueError("Sprawdzenie języka wzorca wymaga lokalnego Whisper CUDA.")
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        local = Path(tmp)/"reference.wav"
        local.write_bytes(path.read_bytes())
        analyze_takes(binary,model,[local],local.parent)
        require_polish(json.loads(local.with_suffix(".json").read_text(encoding="utf-8")))


def transcribe(scenes, audio, cache=None):
    from backend.reel_audio import parse_words
    binary = resolve_tool("whisper")
    model = Path.home()/".cache/whisper/base.pt"
    if not binary or not model.is_file():
        raise ValueError("Napisy słowo po słowie wymagają Whisper CUDA i lokalnego modelu base.pt.")
    # The approved takes are the final voice track. Mixing adds gain, silence and
    # offsets, but does not touch the speech clock. Run Whisper once for the batch.
    takes = [next((l["path"] for l in scene["layers"] if l["role"]=="voice"),None) for scene in scenes]
    if not all(takes):
        raise ValueError("Brak nagrania lektora do synchronizacji.")
    if cache:
        cache.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=audio.parent) as tmp:
        folder = Path(tmp)
        paths = []
        targets = []
        requests = []
        for i,take in enumerate(takes):
            with take.open("rb") as source:
                digest = hashlib.file_digest(source,"sha256").hexdigest()
            key = hashlib.sha256(f"pl-base-v2:{model.stat().st_mtime_ns}:{digest}".encode()).hexdigest()
            target = cache/(key+".json") if cache else None
            targets.append(target)
            if target and target.is_file():
                paths.append(target)
                continue
            local = folder/f"take-{i:02}.wav"
            local.write_bytes(take.read_bytes())
            requests.append(local)
            paths.append(local.with_suffix(".json"))
        if requests:
            analyze_takes(binary,model,requests,folder)
        metadata = [json.loads(path.read_text(encoding="utf-8")) for path in paths]
        transcripts = [parse_words(path) for path in paths]
        retries = []
        contexts = {}
        tails = {}
        checks = []
        for i,(scene,take,words) in enumerate(zip(scenes,takes,transcripts)):
            text = " ".join(cue["text"] for cue in scene["captions"])
            tokens = text.split()
            duration = max(cue["end"] for cue in scene["captions"])
            matched = matched_words(tokens,words)
            signal = None
            if words and len(words)==len(tokens) and len(matched)<len(tokens) and not metadata[i]["untimed"]:
                local = folder/f"context-{i:02}.wav"
                local.write_bytes(take.read_bytes())
                local.with_suffix(".prompt").write_text(text,encoding="utf-8")
                target = targets[i]
                saved = target.with_name(target.stem+"-"+hashlib.sha256(text.encode()).hexdigest()+".json") if target else None
                if saved and saved.is_file():
                    contexts[i] = (saved,None)
                else:
                    retries.append(local)
                    contexts[i] = (local.with_suffix(".json"),saved)
            elif words and tokens and len(tokens)-1 not in matched:
                boundary = matched[max(matched)]["end"] if matched else 0
                signal = tail_signal(take,boundary)
                if signal:
                    tail = folder/f"tail-{i:02}.wav"
                    offset = tail_window(take,tail,boundary)
                    target = targets[i]
                    saved = target.with_name(target.stem+"-tail-v4.json") if target else None
                    if saved and saved.is_file():
                        tails[i] = (saved,offset,None)
                    else:
                        retries.append(tail)
                        tails[i] = (tail.with_suffix(".json"),offset,saved)
            checks.append((text,duration,signal))
        if cache:
            for path,target,words in zip(paths,targets,transcripts):
                if path.parent!=folder:
                    continue
                path.replace(target)
        if retries:
            analyze_takes(binary,model,retries,folder)
        for i,(text,duration,signal) in enumerate(checks):
            recovered = []
            raw = " ".join(w["text"] for w in transcripts[i])
            if i in contexts:
                path,saved = contexts[i]
                second = json.loads(path.read_text(encoding="utf-8"))
                candidate = parse_words(path)
                if (second["language"]=="pl" and second["confidence"]>=.5 and not second["untimed"]
                        and corroborated(text.split(),transcripts[i],candidate,duration)):
                    recovered = [t for t,w in zip(text.split(),transcripts[i]) if normalize(t)!=normalize(w["text"])]
                    transcripts[i] = candidate
                if saved:
                    path.replace(saved)
            if i in tails:
                path,offset,saved = tails[i]
                tail = json.loads(path.read_text(encoding="utf-8"))
                if tail["language"]=="pl" and tail["confidence"]>=.5 and not tail["untimed"]:
                    recovered = recover(text.split(),transcripts[i],parse_words(path),offset,duration)
                if saved:
                    path.replace(saved)
            scenes[i]["speechCheck"] = report(text,transcripts[i],duration,signal,recovered)
            scenes[i]["speechCheck"]["originalTranscript"] = raw
            scenes[i]["speechCheck"].update({k:metadata[i][k] for k in ("language","confidence","untimed")})
            if metadata[i]["language"]!="pl" or metadata[i]["confidence"]<.5:
                scenes[i]["speechCheck"]["status"] = "language"
    for scene,words in zip(scenes,transcripts):
        cues = []
        for cue in scene["captions"]:
            local = [dict(w,end=min(cue["end"],w["end"])) for w in words if cue["start"]<=w["start"]<cue["end"]]
            cues.extend(align(cue,local) if matched_words(cue["text"].split(),local) else [cue])
        scene["captions"] = cues


def ass_color(value):
    return "&H"+(value[5:7]+value[3:5]+value[1:3]).upper()+"&"


def events(cue,style):
    """Nonoverlapping intervals preserve the full line during pauses."""
    tokens = [re.sub(r"[{}\\]","",word) for word in cue["text"].split()]
    plain = " ".join(tokens)
    cursor = cue["start"]
    tag = r"\1c"+ass_color(style.activeColor)
    if style.highlight=="underline":
        tag += r"\u1"
    elif style.highlight=="outline":
        tag += r"\3c"+ass_color(style.activeColor)+r"\bord4"
    for word in cue.get("words",[]):
        start = max(cursor,word["start"])
        end = min(cue["end"],word["end"])
        if end<=start or not 0<=word["index"]<len(tokens):
            continue
        if cursor<start:
            yield cursor,start,plain
        index = word["index"]
        active = tokens.copy()
        active[index] = "{"+tag+"}"+active[index]+r"{\r}"
        yield start,end," ".join(active)
        cursor = end
    if cursor<cue["end"]:
        yield cursor,cue["end"],plain
