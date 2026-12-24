"""Loopback-only OpenAI-compatible planner. No proxy, redirects or hosted fallback."""
import hashlib
import http.client
import json
import re
import socket
import subprocess
import time
from contextlib import contextmanager
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator

from backend.processes import check_cancelled
from backend import resource_manager as resources
from backend.tool_resolver import data_roots, resolve_tool


class Endpoint(BaseModel):
    model_config = ConfigDict(extra="forbid")
    endpoint: str = "http://127.0.0.1:1234/v1"

    @field_validator("endpoint")
    @classmethod
    def loopback(cls, value):
        match = re.fullmatch(r"http://(?:localhost|127\.0\.0\.1|\[::1\]):([0-9]{1,5})(?:/v1)?/?", value)
        if not match or not 1<=int(match[1])<=65535:
            raise ValueError("Podaj lokalny adres HTTP z portem, np. http://127.0.0.1:1234/v1")
        host = "[::1]" if "[::1]" in value else "127.0.0.1"
        return f"http://{host}:{int(match[1])}/v1"

    def request(self, path, body=None, timeout=5):
        host, port = self.endpoint[7:-3].rsplit(":",1)
        connection = http.client.HTTPConnection(host.strip("[]"),int(port),timeout=timeout)
        try:
            connection.request("POST" if body is not None else "GET",path,
                               json.dumps(body,ensure_ascii=False).encode() if body is not None else None,
                               {"Content-Type":"application/json"})
            response = connection.getresponse()
            if response.status != 200:
                raise RuntimeError(f"Lokalny serwer LLM zwrócił HTTP {response.status}")
            data = response.read(2_000_001)
            if len(data)>2_000_000:
                raise RuntimeError("Zbyt duża odpowiedź lokalnego LLM")
            return json.loads(data)
        finally:
            connection.close()

    def models(self, timeout=5):
        rows = self.request("/v1/models", timeout=timeout)["data"]
        return sorted({row["id"] for row in rows if isinstance(row["id"],str) and 0<len(row["id"])<=256})


def diagnostics(validate_plan):
    server = resolve_tool("llama-server")
    runtime = Path(server).parent.parent if server else None
    folders = [runtime] if runtime else []
    for root in data_roots():
        folders.extend(sorted(root.glob("bielik-cuda-*"), reverse=True))
    model = None
    version = None
    tested = False
    for folder in folders:
        candidate = folder/"bielik.gguf"
        try:
            with candidate.open("rb") as stream:
                if stream.read(4) != b"GGUF":
                    continue
            if candidate.stat().st_size == 6724115232:
                version = "11B v3.2 Instruct Q4_K_M"
            model = candidate
            if runtime == folder and (folder/"story.json").stat().st_size <= 65536:
                validate_plan((folder/"story.json").read_bytes())
                with (folder/"story.log").open("rb") as log:
                    tested = b"tokens per second" in log.read(262144)
        except (OSError, ValueError):
            pass
        if model:
            break
    endpoint = Endpoint(endpoint="http://127.0.0.1:8080/v1")
    try:
        models = endpoint.models(timeout=0.5)
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, http.client.HTTPException):
        models = []
    active = any("bielik" in name.casefold() for name in models)
    build = re.fullmatch(r"bielik-cuda-(b\d+)", runtime.name) if runtime else None
    missing = [] if active else ["Bielik na 127.0.0.1:8080"]
    return [
        dict(name="llama.cpp", capability="Lokalny serwer LLM", installed=bool(server),
             path=server, version=build[1] if build else None, tested=tested,
             ready=bool(server and active), missing=missing if server else ["llama-server"]),
        dict(name="Bielik", capability="Planowanie i narracja PL", installed=bool(model),
             path=str(model) if model else None, version=version, tested=tested, ready=active,
             missing=missing if model or active else ["bielik.gguf", *missing]),
    ]


class Settings(Endpoint):
    model: str = Field(min_length=1,max_length=256)
    contextLength: int = Field(default=8192,ge=1024,le=131072)
    maxTokens: int = Field(default=2048,ge=128,le=16384)
    release: StrictBool = False
    releaseComfy: StrictBool = False
    managed: StrictBool = False


@contextmanager
def planner_server(settings, before_inference):
    if not settings.managed:
        yield
        return
    if (settings.endpoint, settings.model, settings.contextLength) != ("http://127.0.0.1:8080/v1", "bielik", 4096):
        raise ValueError("Automatyczny start wymaga Bielika na porcie 8080 i kontekstu 4096.")
    with socket.socket() as probe:
        if probe.connect_ex(("127.0.0.1", 8080)) == 0:
            yield
            return
    runtime = next((root/"bielik-cuda-b13689" for root in data_roots()
                    if (root/"bielik-cuda-b13689/runtime/llama-server.exe").is_file()), None)
    if not runtime or not (runtime/"bielik.gguf").is_file():
        raise ValueError("Brak lokalnego Bielika lub llama.cpp. Sprawdź Integracje.")
    if before_inference:
        before_inference()
    server = runtime/"runtime/llama-server.exe"
    args = [str(server), "--host", "127.0.0.1", "--port", "8080", "--offline", "--no-webui",
            "--alias", "bielik", "--model", str(runtime/"bielik.gguf"), "-ngl", "99", "-c", "4096",
            "-np", "1", "--reasoning", "off"]
    with (runtime/"studio-server.log").open("wb") as log:
        process = subprocess.Popen(args, cwd=server.parent, shell=False, stdout=log, stderr=subprocess.STDOUT)
        try:
            deadline = time.monotonic()+90
            while time.monotonic() < deadline:
                check_cancelled()
                if process.poll() is not None:
                    raise RuntimeError("Nie udało się uruchomić Bielika.")
                try:
                    if settings.model in settings.models(timeout=1):
                        break
                except (OSError, RuntimeError, http.client.HTTPException):
                    pass
                time.sleep(.5)
            else:
                raise TimeoutError("Bielik nie uruchomił się w ciągu 90 s.")
            yield
        finally:
            if process.poll() is None:
                process.terminate()
                process.wait(timeout=10)


# Accessed only under ComfyUI's GPU lock. Consent is transient and never stored in workflows.
pending = None


def release_before_gpu():
    global pending
    if not pending:
        return
    settings, created = pending
    pending = None
    if time.monotonic()-created>1800:
        return
    try:
        instances = settings.request("/api/v1/models")["models"]
        ids = [row["id"] for model in instances for row in model.get("loaded_instances",[])
               if row["id"]==settings.model]
        if len(ids)==1:
            settings.request("/api/v1/models/unload",{"instance_id":ids[0]},timeout=20)
        return
    except (OSError,ValueError,TypeError,KeyError,RuntimeError,http.client.HTTPException):
        pass
    try:
        rows = settings.request("/models")["data"]
        if any(row["id"]==settings.model and row.get("status",{}).get("value")=="loaded" for row in rows):
            settings.request("/models/unload?wait=1",{"model":settings.model},timeout=20)
    except (OSError,ValueError,TypeError,KeyError,RuntimeError,http.client.HTTPException):
        # Single-model servers may lack an unload API. ComfyUI still checks available VRAM.
        return


def plan(settings, prompt, directory, validate, *, before_inference=None, scene_count=None):
    if len(prompt.encode())+settings.maxTokens+64>settings.contextLength:
        raise ValueError("Zwiększ budżet kontekstu lub zmniejsz limit odpowiedzi")
    body = dict(model=settings.model,messages=[{"role":"user","content":prompt}],
                temperature=0,max_tokens=settings.maxTokens,response_format={"type":"json_object"})
    if scene_count and settings.managed:
        def obj(**properties):
            return dict(type="object",properties=properties,required=list(properties),additionalProperties=False)
        string = {"type":"string","minLength":1}
        scenes = dict(type="array",items=obj(narration=string,visualPrompt=string),
                      minItems=scene_count,maxItems=scene_count)
        body["response_format"]["schema"] = obj(style=string,scenes=scenes)
    key = hashlib.sha256(json.dumps([settings.endpoint,settings.contextLength,body],sort_keys=True).encode()).hexdigest()
    target = directory/(key+".json")
    def generate():
        global pending
        check_cancelled()
        release = before_inference if settings.releaseComfy else None
        call = resources.start("local",prompt,settings.maxTokens,
                               before_request=None if settings.managed else release)
        with planner_server(settings, release):
            if settings.model not in settings.models():
                raise ValueError("Wybrany model nie jest dostępny na lokalnym serwerze")
            response = settings.request("/v1/chat/completions",body,timeout=180)
            pending = (settings,time.monotonic()) if settings.release else None
        answer = response["choices"][0]
        text = answer["message"]["content"]
        resources.finish(call,text,response.get("usage"))
        if answer.get("finish_reason")=="length":
            raise ValueError("Odpowiedź obcięta. Zwiększ limit tokenów.")
        return text
    return resources.cached_plan(target,validate,generate,prompt)
