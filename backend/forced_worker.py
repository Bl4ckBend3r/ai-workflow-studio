"""WhisperX alignment only. No ASR model or tokenizer downloads."""
import json
import sys
import unicodedata
from difflib import SequenceMatcher
from pathlib import Path


def align_one(path, text, model, metadata, device):
    import whisperx
    import torch
    audio = whisperx.load_audio(str(path))
    tokens = unicodedata.normalize("NFC",text).split()
    labels = ["".join(c for c in token.lower() if c.isalpha()) for token in tokens]
    if any(not label or any(c not in metadata["dictionary"] for c in label) for label in labels):
        raise ValueError("Tekst wymaga znaków spoza alfabetu modelu.")
    segment = dict(start=0,end=len(audio)/16000,text=" ".join(labels))
    with torch.inference_mode():
        # A forced path alone can assign a word to unrelated audio. Compare it
        # against an independent, unconstrained CTC decode of the same take.
        logits = model(torch.from_numpy(audio).unsqueeze(0).to(device)).logits[0]
        vocabulary = {i:char for char,i in metadata["dictionary"].items()}
        observed = "".join(vocabulary.get(i,"") for i in logits.argmax(-1).unique_consecutive().tolist()
                           if i!=model.config.pad_token_id)
        decoded = "".join(c for c in observed if c.isalpha())
        result = whisperx.align([segment],model,metadata,audio,device,
                                interpolate_method="ignore",return_char_alignments=True)
    words = result["word_segments"]
    if [word["word"] for word in words]!=labels:
        return [dict(reason="boundary") for _ in tokens]
    output = []
    expected = "".join(labels)
    matches = SequenceMatcher(None,expected,decoded,autojunk=False).get_matching_blocks()
    supported = {j for match in matches for j in range(match.a,match.a+match.size)}
    cursor = 0
    for word in words:
        width = len(word["word"])
        evidence = sum(i in supported for i in range(cursor,cursor+width))/width
        cursor += width
        if "start" not in word or "end" not in word or word["end"]<=word["start"]:
            output.append(dict(reason="boundary"))
        elif word.get("score",0)<.35 or evidence<.6:
            output.append(dict(reason="confidence",score=word.get("score",0)))
        else:
            output.append(dict(start=word["start"],end=word["end"],score=word["score"]))
    return output


def main():
    import torch
    from transformers import Wav2Vec2Processor,Wav2Vec2ForCTC
    home = Path(sys.argv[1])
    config = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    device = "cuda" if config["device"]!="cpu" and torch.cuda.is_available() else "cpu"
    if config["device"]=="cuda" and device!="cuda":
        raise ValueError("Brak CUDA.")
    directory = home/"model"
    processor = Wav2Vec2Processor.from_pretrained(directory,local_files_only=True)
    vocab = {k.lower():v for k,v in processor.tokenizer.get_vocab().items()}
    if not set("ąćęłńóśźż")<=set(vocab):
        raise ValueError("Brak polskich znaków w słowniku.")
    metadata = dict(language="pl",type="huggingface",dictionary=vocab)
    model = Wav2Vec2ForCTC.from_pretrained(directory,local_files_only=True).eval()
    try:
        model.to(device)
        results = [align_one(row["path"],row["text"],model,metadata,device) for row in config["takes"]]
    except torch.cuda.OutOfMemoryError:
        if config["device"]!="auto":
            raise
        device = "cpu"
        model.to(device)
        torch.cuda.empty_cache()
        results = [align_one(row["path"],row["text"],model,metadata,device) for row in config["takes"]]
    Path("alignment.json").write_text(json.dumps(dict(device=device,results=results)),encoding="utf-8")


if __name__=="__main__":
    main()
