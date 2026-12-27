"""Runs only inside the isolated Chatterbox Python environment."""
import json
import re
import sys
import time
import unicodedata
from pathlib import Path


PROSODY = {
    "calm": (.34,.65,.55),
    "natural": (.5,.75,.5),
    "expressive": (.78,.82,.4),
}
# With a Polish voice prompt, low CFG keeps the prompt's accent instead of the model's English prior.
# 0.3 is the lowest value that still keeps a 30 s reel's pace (CFG 0 speaks ~45% slower).
POLISH = {
    "calm": (.34,.65,.3),
    "natural": (.45,.75,.3),
    "expressive": (.6,.8,.3),
}


def trim_tail(samples, rate):
    """Keep 180 ms beyond the last audible block, including weak consonants."""
    import numpy as np
    step = max(1,rate//100)
    if samples.size<step or not np.isfinite(samples).all():
        raise ValueError("Niepoprawne próbki Chatterbox.")
    blocks = np.pad(samples,(0,-samples.size%step)).reshape(-1,step)
    audible = np.flatnonzero((np.max(np.abs(blocks),axis=1)>.0015) |
                             (np.mean(blocks**2,axis=1)>.0004**2))
    if not audible.size:
        raise ValueError("Chatterbox zwrócił ciszę.")
    end = int(audible[-1]+1)*step
    return samples[:end+round(.18*rate)] if samples.size-end>rate*.35 else samples


def drawled(samples, rate, text):
    """True for a take spoken at under ~8 letters per second (normal Polish is 12-14)."""
    letters = sum(ch.isalnum() for ch in text)
    return len(samples)/rate > max(1.6,letters/8)


def tighten(samples, rate, longest=.3, keep=.16):
    """Shorten mid-phrase silences (below -38 dBFS) longer than `longest` to `keep` seconds.
    Sentence pauses are added separately, so any long gap inside a phrase is a sampling artefact."""
    import numpy as np
    step = max(1,rate//100)
    blocks = np.pad(samples,(0,-samples.size%step)).reshape(-1,step)
    quiet = np.max(np.abs(blocks),axis=1)<.0126
    parts, start, i = [], 0, 0
    while i<len(quiet):
        if quiet[i]:
            j = i
            while j<len(quiet) and quiet[j]:
                j += 1
            if i>0 and j<len(quiet) and (j-i)*step>longest*rate:
                half = round(keep*rate/2)
                parts.append(samples[start:i*step+half])
                start = j*step-half
            i = j
        else:
            i += 1
    parts.append(samples[start:])
    return np.concatenate(parts)


def trim_head(samples, rate):
    """Drop leading silence, keeping 60 ms before the first audible block."""
    import numpy as np
    step = max(1,rate//100)
    blocks = np.pad(samples,(0,-samples.size%step)).reshape(-1,step)
    audible = np.flatnonzero(np.max(np.abs(blocks),axis=1)>.0015)
    start = max(0,int(audible[0])*step-round(.06*rate)) if audible.size else 0
    return samples[start:]


def phrases(line):
    # Keep Polish abbreviations, decimal points and the punctuation that guides prosody.
    text = unicodedata.normalize("NFC"," ".join(line.split()))
    return re.split(r"(?<!np\.)(?<!dr\.)(?<!itd\.)(?<!itp\.)(?<=[.!?…])\s+",text,flags=re.I)


def main():
    home = Path(sys.argv[1])
    sys.path.insert(0,str(home/"src"))
    import numpy as np
    import soundfile
    import torch
    from chatterbox.mtl_tts import ChatterboxMultilingualTTS

    payload = json.loads(sys.stdin.buffer.read().decode("utf-8"))  # -I ignores PYTHONUTF8; stdin would use the ANSI code page
    if not torch.cuda.is_available() or torch.cuda.mem_get_info()[0]<6*1024**3:
        raise RuntimeError("Chatterbox wymaga CUDA i 6 GiB wolnej pamięci GPU.")
    torch.manual_seed(42)
    start = time.monotonic()
    model = ChatterboxMultilingualTTS.from_local(home/"model","cuda",t3_model="v3")
    language = "pl"
    language_token = model.tokenizer.tokenizer.token_to_id("[pl]")
    if language_token is None:
        raise ValueError("Brak polskiego tokenu Chatterbox.")
    expression,temperature,cfg = (POLISH if payload.get("polish") else PROSODY)[payload["style"]]
    reference = payload["reference"]
    if reference:
        model.prepare_conditionals(reference,exaggeration=expression)
    durations = []
    for i,line in enumerate(payload["lines"]):
        parts = phrases(line)
        clips = []
        for part in parts:
            if clips:
                clips.append(np.zeros(round(payload["pause"]*model.sr),dtype=np.float32))
            tokens = model.tokenizer.text_to_tokens(part,language_id=language)
            if tokens.flatten()[0].item()!=language_token:
                raise ValueError("Niepoprawny token języka Chatterbox.")
            takes = []
            # Sampling occasionally drawls a phrase; resample up to twice and keep the shortest take.
            for _ in range(3):
                samples = model.generate(part,language_id=language,cfg_weight=cfg,exaggeration=expression,
                                         temperature=temperature).cpu().numpy().reshape(-1)
                takes.append(tighten(trim_head(trim_tail(samples,model.sr),model.sr),model.sr))
                if not drawled(takes[-1],model.sr,part):
                    break
            clips.append(min(takes,key=len))
        wav = np.concatenate(clips)
        soundfile.write(f"scene-{i:02}.wav",wav,model.sr,subtype="PCM_16")
        durations.append(len(wav)/model.sr)
    Path("metrics.json").write_text(json.dumps(dict(device=torch.cuda.get_device_name(),
        provider="chatterbox",model="t3_mtl23ls_v3.safetensors",language=language,token=language_token,
        voice=("polish-reference" if payload.get("polish") else "authorized-reference") if reference else "conds.pt",style=payload["style"],
        seconds=time.monotonic()-start,peakBytes=torch.cuda.max_memory_reserved(),durations=durations)))


if __name__=="__main__":
    main()
