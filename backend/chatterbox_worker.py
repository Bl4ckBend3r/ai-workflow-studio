"""Runs only inside the isolated Chatterbox Python environment."""
import json
import re
import sys
import time
from pathlib import Path


def main():
    home = Path(sys.argv[1])
    sys.path.insert(0,str(home/"src"))
    import numpy as np
    import soundfile
    import torch
    from chatterbox.mtl_tts import ChatterboxMultilingualTTS

    payload = json.load(sys.stdin)
    if not torch.cuda.is_available() or torch.cuda.mem_get_info()[0]<6*1024**3:
        raise RuntimeError("Chatterbox wymaga CUDA i 6 GiB wolnej pamięci GPU.")
    torch.manual_seed(42)
    start = time.monotonic()
    model = ChatterboxMultilingualTTS.from_local(home/"model","cuda",t3_model="v3")
    expression,temperature = {"natural":(.5,.75),"calm":(.32,.65),"expressive":(.72,.85)}[payload["style"]]
    reference = payload["reference"]
    if reference:
        model.prepare_conditionals(reference,exaggeration=expression)
    durations = []
    for i,line in enumerate(payload["lines"]):
        parts = re.split(r"(?<=[.!?])\s+",line.strip())
        clips = []
        for part in parts:
            if clips:
                clips.append(np.zeros(round(payload["pause"]*model.sr),dtype=np.float32))
            samples = model.generate(part,language_id="pl",cfg_weight=.5,exaggeration=expression,
                                     temperature=temperature).cpu().numpy().reshape(-1)
            if not np.isfinite(samples).all() or not samples.size:
                raise ValueError("Niepoprawne próbki Chatterbox.")
            clips.append(samples)
        wav = np.concatenate(clips)
        soundfile.write(f"scene-{i:02}.wav",wav,model.sr,subtype="PCM_16")
        durations.append(len(wav)/model.sr)
    Path("metrics.json").write_text(json.dumps(dict(device=torch.cuda.get_device_name(),
        seconds=time.monotonic()-start,peakBytes=torch.cuda.max_memory_reserved(),durations=durations)))


if __name__=="__main__":
    main()
