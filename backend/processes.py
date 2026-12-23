"""Run trusted adapter commands with a deadline and per-workflow cancellation."""
import os
import signal
import subprocess
import time
from contextvars import ContextVar
from pathlib import Path
from threading import Event

cancel_event: ContextVar[Event | None] = ContextVar("cancel_event", default=None)


class Cancelled(RuntimeError):
    pass


def check_cancelled():
    event = cancel_event.get()
    if event is not None and event.is_set():
        raise Cancelled("Anulowano wykonanie")


def stop_process(process):
    if os.name == "nt":
        taskkill = Path(os.environ["SystemRoot"]) / "System32" / "taskkill.exe"
        try:
            subprocess.run(
                [str(taskkill), "/PID", str(process.pid), "/T", "/F"],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5, shell=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            pass
        if process.poll() is None:
            process.kill()
    else:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    process.wait(timeout=5)


def run_command(args: list[str], cwd: Path, *, timeout: int,
                stdin: str | None = None, env: dict[str, str] | None = None,
                merge_output: bool = False) -> str:
    check_cancelled()
    deadline = time.monotonic() + timeout
    with subprocess.Popen(
        args, cwd=cwd, env=env, shell=False, encoding="utf-8", errors="replace",
        stdin=subprocess.PIPE if stdin is not None else subprocess.DEVNULL,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT if merge_output else subprocess.PIPE,
        start_new_session=os.name != "nt",
    ) as process:
        try:
            while True:
                check_cancelled()
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError(f"Program {Path(args[0]).stem} przekroczył limit {timeout} s")
                try:
                    stdout, _ = process.communicate(input=stdin, timeout=min(remaining, 0.25))
                    break
                except subprocess.TimeoutExpired:
                    stdin = None
        except (Cancelled, TimeoutError):
            stop_process(process)
            raise
        check_cancelled()
        if process.returncode:
            raise RuntimeError(f"Błąd programu {Path(args[0]).stem} ({process.returncode}). Sprawdź wersję i konfigurację.")
        return stdout.strip()
