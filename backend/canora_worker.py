"""Runs only inside the isolated Canora Polish (ONNX) Python environment."""
import json
import sys
import time
from pathlib import Path

# Shared, dependency-free audio helpers (the worker runs with -I, so add its own folder explicitly).
sys.path.insert(0,str(Path(__file__).parent))
from chatterbox_worker import phrases, tighten, trim_head, trim_tail  # noqa: E402

RATE = 24000


def main():
    model_dir = Path(sys.argv[1])
    import numpy as np
    import onnxruntime
    import soundfile
    sys.path.insert(0,str(model_dir))
    from g2p_pl import PolishG2P

    payload = json.loads(sys.stdin.buffer.read().decode("utf-8"))  # -I ignores PYTHONUTF8; stdin would use the ANSI code page
    start = time.monotonic()
    vocab = json.loads((model_dir/"config.json").read_text(encoding="utf-8"))["vocab"]
    voice = np.fromfile(model_dir/"voices"/f"{payload['speaker']}.bin",dtype=np.float32).reshape(-1,1,256)
    session = onnxruntime.InferenceSession(str(model_dir/"onnx"/"model.onnx"),providers=["CPUExecutionProvider"])
    g2p = PolishG2P()
    durations = []
    for i,line in enumerate(payload["lines"]):
        clips = []
        for part in phrases(line):
            if clips:
                clips.append(np.zeros(round(payload["pause"]*RATE),dtype=np.float32))
            phonemes,_ = g2p(part)
            # The model card limits one call to about 500 phonemes; phrases are single sentences.
            if not phonemes or len(phonemes)>500:
                raise ValueError("Zdanie jest za długie dla Canora Polish. Podziel je na krótsze.")
            ids = [0]+[vocab[p] for p in phonemes if p in vocab]+[0]
            audio = session.run(None,{"input_ids":np.array([ids],dtype=np.int64),
                                      "style":voice[min(len(phonemes),len(voice))-1],
                                      "speed":np.array([payload["speed"]],dtype=np.float32)})[0].reshape(-1)
            clips.append(tighten(trim_head(trim_tail(audio.astype(np.float32),RATE),RATE),RATE))
        wav = np.concatenate(clips)
        soundfile.write(f"scene-{i:02}.wav",wav,RATE,subtype="PCM_16")
        durations.append(len(wav)/RATE)
    Path("metrics.json").write_text(json.dumps(dict(device="cpu",provider="canora",model="canora-polish",
        language="pl",voice=payload["speaker"],seconds=time.monotonic()-start,durations=durations)))


if __name__=="__main__":
    main()
