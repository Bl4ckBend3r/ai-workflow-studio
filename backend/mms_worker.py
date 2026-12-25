"""Isolated local VITS worker. Only fixed model classes and offline safetensors."""
import json
import re
import sys
import wave
from pathlib import Path


def main():
    import torch
    from transformers import VitsModel, VitsTokenizer

    data = json.load(sys.stdin)
    directory = Path(sys.argv[1])
    tokenizer = VitsTokenizer.from_pretrained(directory,local_files_only=True)
    model = VitsModel.from_pretrained(directory,local_files_only=True,use_safetensors=True).eval()
    if data["style"]!="natural":
        model.noise_scale,model.noise_scale_duration = {"calm":(.45,.5),"expressive":(.8,.95)}[data["style"]]
    device = "cuda" if data["device"]!="cpu" and torch.cuda.is_available() else "cpu"
    if device=="cpu" and data["device"]=="gpu":
        raise RuntimeError("CUDA unavailable")
    rate = model.config.sampling_rate

    def generate(target):
        torch.manual_seed(42)
        model.to(target)
        with torch.inference_mode():
            for index,line in enumerate(data["lines"]):
                chunks = []
                for sentence in re.split(r"(?<=[.!?])\s+",line):
                    tokens = tokenizer(sentence,return_tensors="pt").to(target)
                    audio = model(**tokens,speaking_rate=data["speed"]).waveform[0]
                    chunks.append(audio.cpu())
                gap = torch.zeros(round(rate*data["pause"]))
                parts = [piece for chunk in chunks for piece in (chunk,gap)][:-1]
                samples = torch.cat(parts).clamp(-1,1).mul(32767).short().numpy().tobytes()
                with wave.open(f"scene-{index:02}.wav","wb") as file:
                    file.setparams((1,2,rate,0,"NONE",""))
                    file.writeframes(samples)

    try:
        generate(device)
    except RuntimeError:
        if device!="cuda" or data["device"]!="auto":
            raise
        generate("cpu")
        device = "cpu"
    print(device)


if __name__=="__main__":
    main()
