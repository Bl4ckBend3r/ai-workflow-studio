"""Batch analysis in Whisper's own Python runtime, using only the local checkpoint."""
import json
import sys
from pathlib import Path


def main():
    import whisper
    import torch
    checkpoint, device, *names = sys.argv[1:]
    model = whisper.load_model(checkpoint,device=device)
    if not model.is_multilingual or not torch.cuda.is_available():
        raise ValueError("Wymagany wielojęzyczny Whisper CUDA.")
    for name in names:
        audio = whisper.load_audio(name)
        mel = whisper.log_mel_spectrogram(whisper.pad_or_trim(audio)).to(device)
        _, scores = model.detect_language(mel)
        language = max(scores,key=scores.get)
        result = dict(language=language,confidence=round(scores[language],5),words=[],untimed=[])
        if language=="pl" and scores[language]>=.5 and not Path(name).with_suffix(".detect").exists():
            context = Path(name).with_suffix(".prompt")
            decoded = model.transcribe(audio,language="pl",word_timestamps=True,temperature=0,
                                       initial_prompt=context.read_text(encoding="utf-8") if context.is_file() else None,
                                       beam_size=5,condition_on_previous_text=False,fp16=True,verbose=None)
            for segment in decoded["segments"]:
                for word in segment.get("words",[]):
                    text = word["word"].strip()
                    if not text:
                        continue
                    if word["start"]>=word["end"] or word["probability"]<.4:
                        result["untimed"].append(text)
                    else:
                        result["words"].append(dict(text=text,start=word["start"],end=word["end"]))
        Path(name).with_suffix(".json").write_text(json.dumps(result,ensure_ascii=False),encoding="utf-8")


if __name__=="__main__":
    main()
