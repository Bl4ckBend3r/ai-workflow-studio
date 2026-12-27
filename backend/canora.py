"""Pinned Canora Polish runtime: a Polish-trained Kokoro-82M fine-tune on ONNX Runtime (CPU).

Weights: empiriolabsai/canora-polish, Apache 2.0 (commercial use allowed). Text-to-phoneme runs the
espeak-ng 1.52.0 program extracted next to the model. No downloads at execution time.
"""
import json
import os
from pathlib import Path

from backend.processes import run_command
from backend.tool_resolver import data_roots

REVISION = "63cffee2f1f05962712df5223c782d1d8a461fbc"
FILES = {"config.json":2542, "g2p_pl.py":18665, "onnx/model.onnx":325500111,
         "voices/zofia.bin":522240, "voices/jakub.bin":522240}
VOICES = ["zofia","jakub"]


def runtime():
    for root in data_roots():
        home = root/"canora-pl"
        python = home/".venv"/"Scripts"/"python.exe"
        espeak = home/"espeak"/"eSpeak NG"
        if (python.is_file() and (home/"verified.json").is_file() and (espeak/"espeak-ng.exe").is_file()
                and all((home/"model"/name).is_file() and (home/"model"/name).stat().st_size==size
                        for name,size in FILES.items())):
            return home,python
    return None


def synthesize(folder, lines, voice):
    installed = runtime()
    if not installed:
        raise ValueError("Canora Polish wymaga lokalnego środowiska i zweryfikowanych wag.")
    home,python = installed
    audio = folder/"narration"
    audio.mkdir(parents=True,exist_ok=True)
    espeak = home/"espeak"/"eSpeak NG"
    payload = dict(lines=lines,speed=voice.speed,pause=voice.pause,speaker=voice.canoraVoice)
    env = dict(os.environ,ESPEAK_NG_BIN=str(espeak/"espeak-ng.exe"),ESPEAK_DATA_PATH=str(espeak/"espeak-ng-data"),
               PYTHONUTF8="1")
    try:
        run_command([str(python),"-I",str(Path(__file__).with_name("canora_worker.py")),str(home/"model")],
                    audio,stdin=json.dumps(payload,ensure_ascii=False),env=env,timeout=300)
    except RuntimeError as exc:
        raise ValueError("Canora Polish nie wygenerowała głosu. Sprawdź środowisko canora-pl.") from exc
    tracks = [audio/f"scene-{i:02}.wav" for i in range(len(lines))]
    if not all(p.is_file() for p in tracks):
        raise ValueError("Canora Polish nie zapisała wszystkich nagrań.")
    return tracks
