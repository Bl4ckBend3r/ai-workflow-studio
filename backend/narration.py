"""Use installed Windows speech voices. Scene text is only read as data."""
import os
import wave
from pathlib import Path

from backend.processes import Cancelled, run_command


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


def synthesize(folder: Path, lines: list[str], culture: str) -> list[Path]:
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
    return [path.with_suffix(".wav") for path in files]


def fit(path, length, duration, ffmpeg):
    """Keep the original voice pitch, leaving a short pause between sentences."""
    speed = length / (duration - min(.15, duration*.05))
    if speed > 1.65:
        raise ValueError(f"Scena {int(path.stem[-2:])+1}: skróć wypowiedź lektora lub wydłuż scenę.")
    if .92 <= speed <= 1:
        return path
    target = path.with_suffix(".fit.wav")
    run_command([ffmpeg,"-v","error","-y","-i",str(path),"-af",f"atempo={max(.92,speed):.6f}",
                 str(target)],path.parent,timeout=30)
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
