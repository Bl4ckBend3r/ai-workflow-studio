"""Runs only inside the isolated XTTS v2 Python environment."""
import json
import sys
import time
from pathlib import Path

# Shared, dependency-free audio helpers (the worker runs with -I, so add its own folder explicitly).
sys.path.insert(0,str(Path(__file__).parent))
from chatterbox_worker import drawled, phrases, tighten, trim_head, trim_tail  # noqa: E402


def main():
    model_dir = Path(sys.argv[1])
    import numpy as np
    import soundfile
    import torch
    from TTS.tts.configs.xtts_config import XttsConfig
    from TTS.tts.models.xtts import Xtts

    payload = json.loads(sys.stdin.buffer.read().decode("utf-8"))  # -I ignores PYTHONUTF8; stdin would use the ANSI code page
    if not torch.cuda.is_available() or torch.cuda.mem_get_info()[0]<4*1024**3:
        raise RuntimeError("XTTS v2 wymaga CUDA i 4 GiB wolnej pamięci GPU.")
    torch.manual_seed(42)
    start = time.monotonic()
    config = XttsConfig()
    config.load_json(str(model_dir/"config.json"))
    model = Xtts.init_from_config(config)
    model.load_checkpoint(config,checkpoint_dir=str(model_dir),use_deepspeed=False)
    model.cuda().eval()
    rate = config.audio.output_sample_rate
    if payload.get("reference"):
        latent,speaker = model.get_conditioning_latents(audio_path=[payload["reference"]])
    else:
        voices = model.speaker_manager.speakers
        if payload["speaker"] not in voices:
            raise ValueError("Nieznany głos XTTS v2.")
        latent,speaker = voices[payload["speaker"]]["gpt_cond_latent"],voices[payload["speaker"]]["speaker_embedding"]
    durations = []
    for i,line in enumerate(payload["lines"]):
        clips = []
        for part in phrases(line):
            if clips:
                clips.append(np.zeros(round(payload["pause"]*rate),dtype=np.float32))
            takes = []
            # Sampling occasionally drawls a phrase; resample up to twice and keep the shortest take.
            for _ in range(3):
                out = model.inference(part,"pl",latent,speaker,temperature=payload["temperature"],
                                      speed=payload["speed"],enable_text_splitting=False)
                samples = np.asarray(out["wav"],dtype=np.float32).reshape(-1)
                takes.append(tighten(trim_head(trim_tail(samples,rate),rate),rate))
                if not drawled(takes[-1],rate,part):
                    break
            clips.append(min(takes,key=len))
        wav = np.concatenate(clips)
        soundfile.write(f"scene-{i:02}.wav",wav,rate,subtype="PCM_16")
        durations.append(len(wav)/rate)
    Path("metrics.json").write_text(json.dumps(dict(device=torch.cuda.get_device_name(),provider="xtts",
        model="XTTS-v2",language="pl",voice=payload.get("speaker") if not payload.get("reference") else "reference",temperature=payload["temperature"],
        seconds=time.monotonic()-start,peakBytes=torch.cuda.max_memory_reserved(),durations=durations)))


if __name__=="__main__":
    main()
