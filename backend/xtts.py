"""Pinned Coqui XTTS v2 runtime (Polish-trained). No model or package downloads at execution time.

The weights are under the Coqui Public Model License: non-commercial use of the model and its outputs.
"""
import json
import os
from pathlib import Path

from backend.processes import run_command
from backend.tool_resolver import data_roots

REVISION = "6c2b0d75eae4b7047358e3b6bd9325f857d43f77"
# model.pth as converted once by coqui-tts 0.29 (legacy XttsConfig -> dict); the download is 1867929118 bytes.
FILES = {"config.json":4368, "vocab.json":361219, "model.pth":1867928926, "speakers_xtts.pth":7754818}
STYLE = {"calm":.5, "natural":.65, "expressive":.75}
# Studio voices with the best Polish diacritics (Whisper check: 19-20 of 22 words with ą ę ł ó ś ź ż ć ń).
VOICES = ["Claribel Dervla","Barbora MacLean","Alison Dietlinde","Aaron Dreschner","Dionisio Schuyler","Abrahan Mack"]


def runtime():
    for root in data_roots():
        home = root/"xtts-v2"
        python = home/".venv"/"Scripts"/"python.exe"
        if (python.is_file() and (home/"verified.json").is_file() and all(
                (home/"model"/name).is_file() and (home/"model"/name).stat().st_size==size
                for name,size in FILES.items())):
            return home,python
    return None


def synthesize(folder, lines, voice, reference=None):
    installed = runtime()
    if not installed:
        raise ValueError("XTTS v2 wymaga lokalnego środowiska CUDA i zweryfikowanych wag.")
    home,python = installed
    audio = folder/"narration"
    audio.mkdir(parents=True,exist_ok=True)
    # A synthetic (Piper) voice prompt ruins XTTS's Polish diacritics; the studio voices keep them.
    payload = dict(lines=lines,temperature=STYLE[voice.style],speed=voice.speed,pause=voice.pause,
                   speaker=voice.xttsVoice,reference=str(reference) if reference else None)
    env = dict(os.environ,HF_HUB_OFFLINE="1",TRANSFORMERS_OFFLINE="1",HF_HUB_DISABLE_TELEMETRY="1",
               COQUI_TOS_AGREED="1",NUMBA_CACHE_DIR=str(home/"numba"),PYTHONUTF8="1")
    try:
        run_command([str(python),"-I",str(Path(__file__).with_name("xtts_worker.py")),str(home/"model")],
                    audio,stdin=json.dumps(payload,ensure_ascii=False),env=env,timeout=420)
    except RuntimeError as exc:
        raise ValueError("XTTS v2 nie wygenerował głosu. Sprawdź środowisko CUDA i wolną pamięć GPU.") from exc
    tracks = [audio/f"scene-{i:02}.wav" for i in range(len(lines))]
    if not all(p.is_file() for p in tracks):
        raise ValueError("XTTS v2 nie zapisał wszystkich nagrań.")
    return tracks
