"""Local speech synthesis. Scene text is only read as data."""
import os
import http.client
import io
import re
import json
import wave
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from backend.processes import Cancelled, run_command
from backend.tool_resolver import data_roots, resolve_tool


class Voice(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    provider: Literal["auto","windows","piper","local","mms","chatterbox","xtts","canora"] = "auto"
    piperVoice: Literal["gosia","darkman"] = "gosia"
    device: Literal["auto","cpu","gpu"] = "auto"
    style: Literal["natural","calm","expressive"] = "natural"
    # Chatterbox copies the accent of its voice prompt; "polish" swaps the bundled English prompt
    # for a locally synthesized Polish one and lowers CFG, which removes the English accent.
    accent: Literal["default","polish"] = "default"
    # XTTS v2 studio voice; its latents ship with the weights (speakers_xtts.pth).
    xttsVoice: str = Field(default="Claribel Dervla",pattern=r"^[A-Za-z][A-Za-z .'-]{1,40}$")
    # Canora Polish voices shipped with the weights.
    canoraVoice: Literal["zofia","jakub"] = "jakub"
    port: int = Field(default=8880,ge=1,le=65535,strict=True)
    model: str = Field(default="tts-1",pattern=r"^[a-zA-Z0-9_.-]{1,80}$")
    speaker: str = Field(default="pl",pattern=r"^[a-zA-Z0-9_.-]{1,80}$")
    speed: float = Field(default=1,ge=.8,le=1.25,allow_inf_nan=False)
    pause: float = Field(default=.25,ge=0,le=.8,allow_inf_nan=False)
    pronunciation: dict[str,str] = Field(default_factory=dict,max_length=20)

    @field_validator("pronunciation")
    @classmethod
    def valid_words(cls, value):
        if any(not re.fullmatch(r"[\w-]{1,48}",key) or not re.fullmatch(r"[\w -]{1,80}",spoken)
               for key,spoken in value.items()):
            raise ValueError("Podaj słowa i ich wymowę bez znaków specjalnych.")
        return value

    def spoken(self, line):
        words = {key.casefold():value for key,value in self.pronunciation.items()}
        return re.sub(r"[\w-]+",lambda match:words.get(match[0].casefold(),match[0]),line)


def piper_runtime(name="gosia"):
    for root in data_roots():
        home = root/"piper-pl"
        binary = home/"piper"/"piper.exe"
        model = home/f"pl_PL-{name}-medium.onnx"
        if binary.is_file() and model.is_file() and model.with_suffix(".onnx.json").is_file():
            return binary,model
    return None


def mms_runtime():
    python = Path.home()/"Documents/comfy/ComfyUI/.venv/Scripts/python.exe"
    if not python.is_file():
        return None
    for root in data_roots():
        model = root/"mms-tts-pol"
        if all((model/name).is_file() for name in ("config.json","model.safetensors","vocab.json",
                                                   "tokenizer_config.json","special_tokens_map.json")):
            return python,model
    return None


def provider(voice, culture):
    if voice.provider=="canora":
        from backend import canora
        if culture!="pl-PL" or not canora.runtime():
            raise ValueError("Canora Polish wymaga lokalnych wag i języka polskiego.")
        return "canora"
    if voice.provider=="xtts":
        from backend import xtts
        if culture!="pl-PL" or not xtts.runtime():
            raise ValueError("XTTS v2 wymaga lokalnych wag i języka polskiego.")
        return "xtts"
    if voice.provider=="chatterbox":
        from backend import chatterbox
        if culture!="pl-PL" or not chatterbox.runtime():
            raise ValueError("Chatterbox V3 wymaga lokalnych wag i języka polskiego.")
        return "chatterbox"
    if voice.provider=="local":
        return "local"
    if voice.provider=="mms":
        if culture!="pl-PL" or not mms_runtime():
            raise ValueError("MMS-TTS wymaga lokalnego polskiego modelu i środowiska VITS.")
        return "mms"
    if voice.provider!="windows" and culture=="pl-PL" and piper_runtime(voice.piperVoice):
        return "piper"
    if voice.provider=="piper":
        raise ValueError("Brak wybranego głosu Piper dla języka polskiego.")
    return "windows"


_SPEAK = """
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$synth = [System.Speech.Synthesis.SpeechSynthesizer]::new()
try {
    $culture = [IO.File]::ReadAllText('voice.txt').Trim()
    $voice = $synth.GetInstalledVoices() | Where-Object {
        $_.Enabled -and $_.VoiceInfo.Culture.Name -eq $culture
    } | Select-Object -First 1
    if (!$voice) { throw 'No local voice for selected language' }
    $synth.SelectVoice($voice.VoiceInfo.Name)
    foreach ($scene in Get-ChildItem -LiteralPath . -Filter 'scene-??.txt') {
        $synth.SetOutputToWaveFile([IO.Path]::ChangeExtension($scene.FullName, '.wav'))
        $synth.Speak([IO.File]::ReadAllText($scene.FullName,[Text.Encoding]::UTF8))
        $synth.SetOutputToNull()
    }
} finally {
    $synth.Dispose()
}
"""


def local_speech(voice, text):
    """Optional OpenAI-compatible speech server on loopback. No redirects or cloud fallback."""
    data = dict(model=voice.model,voice=voice.speaker,input=text,speed=voice.speed,response_format="wav")
    if voice.style!="natural":
        data["instructions"] = {"calm":"Spokojnie, z wyraźną artykulacją.",
                                "expressive":"Dynamicznie, z naturalnym akcentem."}[voice.style]
    conn = http.client.HTTPConnection("127.0.0.1",voice.port,timeout=60)
    try:
        conn.request("POST","/v1/audio/speech",json.dumps(data,ensure_ascii=False).encode(),
                     {"Content-Type":"application/json"})
        response = conn.getresponse()
        if response.status!=200:
            raise ValueError(f"Lokalny TTS zwrócił HTTP {response.status}.")
        raw = response.read(32*1024**2+1)
        if len(raw)>32*1024**2:
            raise ValueError("Nagranie lokalnego TTS jest zbyt duże.")
        with wave.open(io.BytesIO(raw)) as wav:
            if not wav.getnframes() or wav.getnchannels()>2 or wav.getframerate()>96000:
                raise ValueError("Niepoprawne parametry WAV.")
        return raw
    except (http.client.HTTPException, OSError, wave.Error, EOFError) as exc:
        raise ValueError("Sprawdź lokalny serwer TTS i format WAV.") from exc
    finally:
        conn.close()


def synthesize(folder: Path, lines: list[str], culture: str, voice: Voice | None = None, *, reference=None) -> list[Path]:
    if voice:
        if culture=="pl-PL":
            # Keep written abbreviations in the captions. User pronunciations take priority.
            words = {"AI":"ej aj","CPU":"ce pe u","GPU":"gie pe u","HTML":"ha te em el","USB":"u es be"}
            words.update(voice.pronunciation)
            voice = voice.model_copy(update={"pronunciation":words})
        lines = [voice.spoken(line) for line in lines]
        engine = provider(voice,culture)
        if engine=="chatterbox":
            from backend import chatterbox
            return chatterbox.synthesize(folder,lines,voice,reference)
        if engine=="canora":
            from backend import canora
            return canora.synthesize(folder,lines,voice)
        if engine=="xtts":
            from backend import xtts
            return xtts.synthesize(folder,lines,voice,reference)
        if engine=="mms":
            python,model = mms_runtime()
            audio = folder/"narration"
            audio.mkdir(parents=True,exist_ok=True)
            outputs = [audio/f"scene-{index:02}.wav" for index in range(len(lines))]
            payload = json.dumps(dict(lines=lines,style=voice.style,speed=voice.speed,
                                      device=voice.device,pause=voice.pause),ensure_ascii=False)
            env = dict(os.environ,HF_HUB_OFFLINE="1",TRANSFORMERS_OFFLINE="1",HF_HUB_DISABLE_TELEMETRY="1")
            run_command([str(python),"-I",str(Path(__file__).with_name("mms_worker.py")),str(model)],
                        audio,stdin=payload,timeout=240,env=env)
            if not all(path.is_file() for path in outputs):
                raise ValueError("MMS nie zapisał wszystkich wypowiedzi.")
            return outputs
        if engine=="local":
            audio = folder/"narration"
            audio.mkdir(parents=True,exist_ok=True)
            outputs = [audio/f"scene-{index:02}.wav" for index in range(len(lines))]
            for path,line in zip(outputs,lines):
                path.write_bytes(local_speech(voice,line))
            return outputs
        if engine=="piper":
            binary,model = piper_runtime(voice.piperVoice)
            audio = folder/"narration"
            audio.mkdir(parents=True,exist_ok=True)
            # The Windows runtime accepts only single-codepoint eSpeak symbols.
            config = json.loads(model.with_suffix(".onnx.json").read_text(encoding="utf-8"))
            config["phoneme_id_map"] = {k:v for k,v in config["phoneme_id_map"].items() if len(k)==1}
            if voice.style!="natural":
                noise,variation = {"calm":(.45,.5),"expressive":(.8,.95)}[voice.style]
                config["inference"].update(noise_scale=noise,noise_w=variation)
            local = audio/"piper.json"
            local.write_text(json.dumps(config,ensure_ascii=False),encoding="utf-8")
            outputs = [audio/f"scene-{index:02}.wav" for index in range(len(lines))]
            payload = "".join(json.dumps(dict(text=line,output_file=str(path)),ensure_ascii=False)+"\n"
                              for line,path in zip(lines,outputs))
            run_command([str(binary),"--model",str(model),"--config",str(local),"--json-input",
                         "--length_scale",str(1/voice.speed),"--sentence_silence",str(voice.pause if len(lines)==1 else 0)],
                        binary.parent,stdin=payload,timeout=180)
            if not all(path.is_file() for path in outputs):
                raise ValueError("Piper nie zapisał wszystkich wypowiedzi.")
            return outputs
    if os.name != "nt":
        raise ValueError("Lektor systemowy wymaga Windows")
    powershell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    audio = folder / "narration"
    audio.mkdir(parents=True, exist_ok=True)
    (audio / "voice.txt").write_text(culture, encoding="utf-8")
    files = [audio / f"scene-{index:02}.txt" for index in range(len(lines))]
    for path, text in zip(files, lines):
        path.write_text(text, encoding="utf-8")
    try:
        run_command(
            [str(powershell), "-NoProfile", "-NonInteractive", "-Command",
             "[Environment]::CurrentDirectory = (Get-Location).Path\n" + _SPEAK],
            audio, timeout=90,
        )
    except Cancelled:
        raise
    except RuntimeError as error:
        raise ValueError(f"Nie udało się użyć głosu {culture}. Sprawdź głosy systemowe w Windows.") from error
    paths = [path.with_suffix(".wav") for path in files]
    if voice and voice.speed!=1:
        for path in paths:
            target = path.with_suffix(".speed.wav")
            run_command([resolve_tool("ffmpeg"),"-v","error","-y","-i",str(path),"-af",f"atempo={voice.speed}",
                         str(target)],audio,timeout=30)
            target.replace(path)
    return paths


def audition(path):
    """Ten-second excerpt, with silence for short takes and no tempo conversion."""
    ffmpeg = resolve_tool("ffmpeg")
    if not ffmpeg:
        raise ValueError("Próbka wymaga FFmpeg.")
    target = path.with_name("audition.wav")
    run_command([ffmpeg,"-v","error","-y","-i",str(path),"-af",
                 "apad=whole_dur=10,atrim=duration=10,afade=t=out:st=9.94:d=0.06",
                 "-c:a","pcm_s16le",str(target)],path.parent,timeout=30)
    return target


def windows_speech(folder: Path, lines: list[str], culture: str, duration: int, ffmpeg: str):
    files = synthesize(folder, lines, culture)
    scene_length = duration / len(lines)
    inputs, filters, outputs = [], [], []
    for index, speech in enumerate(files):
        with wave.open(str(speech), "rb") as wav:
            length = wav.getnframes() / wav.getframerate()
        speed = max(1.0, length / scene_length)
        if speed > 1.65:
            raise ValueError(f"Lektor: skróć tekst sceny {index + 1} lub zwiększ czas filmu.")
        inputs.extend(["-i", str(speech)])
        outputs.append(f"[s{index}]")
        filters.append(
            f"[{index}:a]atempo={speed:.6f},aresample=44100,"
            f"apad,atrim=duration={scene_length:.9f}[s{index}]"
        )
    filters.append(f"{''.join(outputs)}concat=n={len(lines)}:v=0:a=1[out]")
    run_command(
        [ffmpeg, "-v", "error", "-y", *inputs, "-filter_complex", ";".join(filters),
         "-map", "[out]", "voice.wav"], folder, timeout=60,
    )
