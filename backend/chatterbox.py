"""Pinned multilingual V3 runtime. No model or package downloads at execution time."""
import json
import os
import shutil
from pathlib import Path

from backend.processes import run_command
from backend.tool_resolver import data_roots

FILES = {
    "ve.pt":5698626, "conds.pt":107374, "Cangjie5_TC.json":1920163,
    "grapheme_mtl_merged_expanded_v1.json":69989, "s3gen.pt":1057165844,
    "t3_mtl23ls_v3.safetensors":2143989928,
}


def runtime():
    for root in data_roots():
        home = root/"chatterbox-v3"
        python = home/".venv"/"Scripts"/"python.exe"
        if (python.is_file() and (home/"src/chatterbox/mtl_tts.py").is_file()
                and (home/"verified.json").is_file() and all(
                    (home/"model"/name).is_file() and (home/"model"/name).stat().st_size==size
                    for name,size in FILES.items())):
            return home,python
    return None


REFERENCE_TEXT = ("Dzień dobry. Opowiem dziś krótką historię o przyrodzie. Wiosną łąki pełne są kwiatów, "
                  "a w ulu trwa praca od świtu do zmierzchu. Każdy szczegół ma znaczenie, więc słuchajmy uważnie.")


def polish_reference(home):
    """Polish voice prompt synthesized once by the local Piper Darkman model (a synthetic voice)."""
    target = (home/"reference"/"darkman-v1.wav").resolve()
    if target.is_file():
        return target
    from backend import narration
    if not narration.piper_runtime("darkman"):
        raise ValueError("Polski wzorzec Chatterbox wymaga lokalnego głosu Piper Darkman.")
    work = target.parent/"work"
    track = narration.synthesize(work,[REFERENCE_TEXT],"pl-PL",
                                 narration.Voice(provider="piper",piperVoice="darkman"))[0]
    shutil.copyfile(track,target.with_suffix(".tmp"))
    target.with_suffix(".tmp").replace(target)
    shutil.rmtree(work,ignore_errors=True)
    return target


def synthesize(folder, lines, voice, reference=None):
    installed = runtime()
    if not installed:
        raise ValueError("Chatterbox V3 wymaga lokalnego środowiska CUDA i zweryfikowanych wag.")
    home,python = installed
    audio = folder/"narration"
    audio.mkdir(parents=True,exist_ok=True)
    polish = voice.accent=="polish"
    if polish and not reference:
        reference = polish_reference(home)
    payload = dict(lines=lines,style=voice.style,pause=voice.pause,polish=polish,
                   reference=str(reference) if reference else None)
    env = dict(os.environ,HF_HUB_OFFLINE="1",TRANSFORMERS_OFFLINE="1",HF_HUB_DISABLE_TELEMETRY="1",
               HF_HOME=str(home/"cache"),NUMBA_CACHE_DIR=str(home/"numba"),PYTHONUTF8="1")
    try:
        run_command([str(python),"-I",str(Path(__file__).with_name("chatterbox_worker.py")),str(home)],
                    audio,stdin=json.dumps(payload,ensure_ascii=False),env=env,timeout=420)
    except RuntimeError as exc:
        raise ValueError("Chatterbox V3 nie wygenerował głosu. Sprawdź środowisko CUDA i wolną pamięć GPU.") from exc
    tracks = [audio/f"scene-{i:02}.wav" for i in range(len(lines))]
    if not all(p.is_file() for p in tracks):
        raise ValueError("Chatterbox nie zapisał wszystkich nagrań.")
    return tracks
