"""Bounded local hardware probes and media device selection."""
import json
import re
import sys
from pathlib import Path
from typing import Literal

from backend.tool_resolver import resolve_tool, tool_environment
from backend.processes import Cancelled, run_command

Device = Literal["auto", "cpu", "gpu"]
MIN_BASE_VRAM = 1024**3

_TORCH_PROBE = """
import json
try:
    import torch
except ModuleNotFoundError as e:
    print(json.dumps({"state": "not_installed" if e.name == "torch" else "failed", "devices": []}))
    raise SystemExit(0)

devices = []
if torch.cuda.is_available():
    for index in range(torch.cuda.device_count()):
        try:
            device = torch.device("cuda", index)
            free, total = torch.cuda.mem_get_info(device)
            value = torch.ones(1, device=device) + 1
            value.item()
        except (RuntimeError, ValueError):
            continue
        try:
            value = torch.ones(1, device=device, dtype=torch.float16) + 1
            half = value.item() == 2
        except RuntimeError:
            half = False
        devices.append(dict(index=index,name=torch.cuda.get_device_name(device),
                            freeBytes=free,totalBytes=total,fp16=half))
print(json.dumps(dict(state="ready" if devices else "unavailable",devices=devices,version=torch.__version__)))
"""


def whisper_python(binary: str | None) -> str | None:
    if not binary:
        return None
    launcher = Path(binary).resolve()
    try:
        # pip's Windows launchers embed the Python shebang before the ZIP payload.
        with launcher.open("rb") as file:
            header = file.read(512_000)
    except OSError:
        return None
    pattern = rb'#!\s*("?[^"\r\n]*?python(?:[0-9.]*)?(?:\.exe)?"?)[ \t]*\r?\n'
    for match in re.finditer(pattern, header, re.IGNORECASE):
        command = match[1].decode("utf-8", errors="replace").strip('"')
        if command.startswith("/usr/bin/env "):
            name = command.split()[-1]
            return resolve_tool(name)
        candidate = Path(command)
        if candidate.is_absolute() and candidate.is_file():
            return str(candidate)
    return None


def torch_status(python: str | None, cwd: Path):
    if not python:
        return dict(state="unknown_runtime", devices=[])
    try:
        return json.loads(run_command([python, "-I", "-c", _TORCH_PROBE], cwd, timeout=35))
    except Cancelled:
        raise
    except (RuntimeError, OSError, ValueError):
        return dict(state="failed", devices=[])


def nvenc_status(ffmpeg: str | None, cwd: Path):
    if not ffmpeg:
        return dict(state="missing")
    try:
        listing = run_command([ffmpeg, "-hide_banner", "-encoders"], cwd, timeout=12)
        if not re.search(r"(?m)^\s*V\S*\s+h264_nvenc(?:\s|$)", listing):
            return dict(state="not_supported")
        run_command([ffmpeg,"-v","error","-f","lavfi","-i","color=size=360x360:rate=24",
                     "-frames:v","2","-c:v","h264_nvenc","-preset","p4","-pix_fmt","yuv420p",
                     "-f","null","-"], cwd, timeout=15)
    except Cancelled:
        raise
    except (RuntimeError, OSError):
        return dict(state="failed")
    return dict(state="ready")


def report(cwd: Path):
    whisper = resolve_tool("whisper")
    python = whisper_python(whisper)
    return dict(
        cuda=torch_status(python or sys.executable, cwd),
        cudaRuntime="whisper" if python else "studio",
        whisperDetected=bool(whisper), whisperRuntimeKnown=bool(python),
        nvenc=nvenc_status(resolve_tool("ffmpeg"), cwd),
    )


def whisper_device(mode: Device, binary: str, cwd: Path):
    if mode == "cpu":
        return "cpu", False
    devices = torch_status(whisper_python(binary), cwd)["devices"]
    available = [device for device in devices if device["freeBytes"] >= MIN_BASE_VRAM]
    if not available:
        if mode == "gpu":
            raise ValueError("Whisper GPU wymaga sprawnego PyTorch CUDA i co najmniej 1 GiB wolnej pamięci VRAM")
        return "cpu", False
    device = max(available, key=lambda x:x["freeBytes"])
    return f"cuda:{device['index']}", device["fp16"]


def transcribe(binary, recording, model, folder, mode: Device, runner=run_command):
    device, half = whisper_device(mode, binary, folder)
    recordings = recording if isinstance(recording,(list,tuple)) else [recording]

    def invoke(selected, fp16):
        runner([binary,*map(str,recordings),"--model",str(model),"--output_format","all","--language","pl",
                "--device",selected,"--fp16",str(fp16),"--word_timestamps","True"],
               folder, timeout=300, env=tool_environment("ffmpeg","ffprobe"))

    try:
        invoke(device, half)
    except Cancelled:
        raise
    except RuntimeError:
        if mode != "auto" or device == "cpu":
            raise
        for suffix in ("txt","srt","json","tsv","vtt"):
            (folder/f"{recording.stem}.{suffix}").unlink(missing_ok=True)
        invoke("cpu", False)
        return dict(device="cpu", fp16=False, fallback=True)
    return dict(device=device, fp16=half, fallback=mode=="auto" and device=="cpu")
