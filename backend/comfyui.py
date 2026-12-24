"""Local ComfyUI transport and a fixed, validated Text-to-Image graph."""
import hashlib
import http.client
import json
import os
import re
import struct
import tempfile
import threading
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlencode, urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator

from backend.processes import Cancelled, cancel_event, check_cancelled
from backend import local_llm
from backend import resource_manager as resources

DEFAULT = "http://127.0.0.1:8188"
PNG_LIMIT = 32 * 1024**2
CACHE_LOCKS = [threading.Lock() for _ in range(32)]
GPU_LOCK = threading.Lock()
GPU_MODELS = {}
GIB = 2**30
OUTPUT = "7"
DEFAULT_SAMPLER = "euler"


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    prompt: str = Field(default="", max_length=4000)
    negative: str = Field(default="", max_length=4000)
    model: str = Field(default="", max_length=240)
    seed: int = Field(default=0, ge=0, le=2**53-1, strict=True)
    width: int = Field(default=512, ge=256, le=2048, multiple_of=8, strict=True)
    height: int = Field(default=512, ge=256, le=2048, multiple_of=8, strict=True)
    steps: int = Field(default=20, ge=1, le=60, strict=True)
    cfg: float = Field(default=7.0, ge=0, le=100, allow_inf_nan=False, strict=True)
    sampler: str = Field(default=DEFAULT_SAMPLER, pattern=r"^[a-zA-Z0-9_-]{1,64}$")

    @field_validator("model")
    @classmethod
    def validate_model(cls, name):
        parts = name.replace("\\", "/").split("/")
        if name and (any(p in ("", ".", "..") for p in parts) or re.search(r"[:\x00-\x1f\x7f]", name)):
            raise ValueError("Wybierz nazwę lokalnego checkpointu")
        return name


class ComfyError(RuntimeError):
    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


def endpoint(value):
    try:
        url = urlsplit(value)
        port = url.port
    except ValueError as exc:
        raise ValueError("Niepoprawny adres ComfyUI") from exc
    if (url.scheme != "http" or url.hostname not in ("127.0.0.1", "localhost", "::1")
            or url.username is not None or url.password is not None or not port
            or url.path not in ("", "/") or url.query or url.fragment):
        raise ValueError("ComfyUI wymaga adresu HTTP na localhost i jawnego portu")
    # Numeric loopback avoids DNS, system proxies and redirects.
    host = "::1" if url.hostname == "::1" else "127.0.0.1"
    return host, port


def workflow(settings, prefix):
    def node(kind, **inputs):
        return dict(class_type=kind, inputs=inputs)

    return {
        "1": node("CheckpointLoaderSimple", ckpt_name=settings.model),
        "2": node("CLIPTextEncode", clip=["1",1], text=settings.prompt),
        "3": node("CLIPTextEncode", clip=["1",1], text=settings.negative),
        "4": node("EmptyLatentImage", width=settings.width, height=settings.height, batch_size=1),
        "5": node("KSampler", model=["1",0], positive=["2",0], negative=["3",0], latent_image=["4",0],
                  sampler_name=settings.sampler, scheduler="normal", cfg=settings.cfg, denoise=1.0,
                  seed=settings.seed, steps=settings.steps),
        "6": node("VAEDecode", samples=["5",0], vae=["1",2]),
        OUTPUT: node("SaveImage", images=["6",0], filename_prefix=prefix),
    }


class Client:
    def __init__(self, origin=None):
        self.host, self.port = endpoint(origin if origin is not None else os.getenv("STUDIO_COMFYUI_URL", DEFAULT))
        display_host = f"[{self.host}]" if ":" in self.host else self.host
        self.origin = f"http://{display_host}:{self.port}"

    def request(self, method, path, body=None, limit=2*1024**2, *, timeout=7, content_type=None):
        conn = http.client.HTTPConnection(self.host, self.port, timeout=timeout)
        try:
            headers = {"Content-Type":content_type or "application/json"} if body is not None else {}
            payload = body if isinstance(body,bytes) or body is None else json.dumps(body)
            conn.request(method, path, payload, headers)
            reply = conn.getresponse()
            if not 200 <= reply.status < 300:
                message = ("ComfyUI odrzuciło graf. Sprawdź zgodność checkpointu i parametry."
                           if path == "/prompt" and reply.status == 400
                           else f"ComfyUI zwróciło HTTP {reply.status} dla {path.split('?',1)[0]}")
                raise ComfyError(message, reply.status)
            data = reply.read(limit+1)
            if len(data)>limit:
                raise ComfyError("Odpowiedź ComfyUI przekracza limit rozmiaru")
            return data
        except (OSError, http.client.HTTPException) as exc:
            raise ComfyError("Brak odpowiedzi lokalnego ComfyUI. Sprawdź serwer i port.") from exc
        finally:
            conn.close()

    def json(self, method, path, body=None, *, expect=dict, **options):
        raw = self.request(method, path, body, **options)
        try:
            data = json.loads(raw) if raw else {}
            if not isinstance(data, expect):
                raise ValueError
            return data
        except ValueError as exc:
            raise ComfyError("Niepoprawna odpowiedź JSON z ComfyUI") from exc

    def choices(self, node, key):
        info = self.json("GET",f"/object_info/{node}")
        try:
            field = info[node]["input"]["required"][key]
            # Older releases expose a literal choice list, newer schemas can use COMBO.
            choices = field[0] if isinstance(field[0], list) else field[1]["options"]
            if not isinstance(choices, list):
                raise ValueError
        except (ValueError, KeyError, TypeError, IndexError) as exc:
            raise ComfyError(f"ComfyUI nie udostępnia opcji {key}") from exc
        return {name for name in choices if isinstance(name,str) and name}

    def models(self):
        return sorted(name for name in self.choices("CheckpointLoaderSimple","ckpt_name") if len(name)<=240)

    def model_files(self, folder):
        try:
            names = self.json("GET",f"/models/{folder}",expect=list)
        except ComfyError as exc:
            legacy = {"diffusion_models":"unet","text_encoders":"clip"}.get(folder)
            if exc.status!=404 or legacy is None:
                raise
            names = self.json("GET",f"/models/{legacy}",expect=list)
        if any(not isinstance(name,str) or not name or len(name)>1024 for name in names):
            raise ComfyError("Niepoprawna lista plików modeli z ComfyUI")
        return sorted(set(names))

    def samplers(self):
        return sorted(name for name in self.choices("KSampler","sampler_name")
                      if re.fullmatch(r"[a-zA-Z0-9_-]{1,64}",name))

    def devices(self):
        stats = self.json("GET","/system_stats")
        if not isinstance(stats.get("system"), dict) or not isinstance(stats.get("devices"),list):
            raise ComfyError("Serwer nie zwrócił diagnostyki ComfyUI")
        return [
            dict(name=str(device.get("name",""))[:120], type=str(device.get("type",""))[:25],
                 freeBytes=memory(device.get("vram_free")), totalBytes=memory(device.get("vram_total")))
            for device in stats["devices"][:8] if isinstance(device,dict)
        ]

    def status(self):
        report = dict(connected=True, endpoint=self.origin, devices=self.devices(), models=[], samplers=[])
        try:
            report["models"] = self.models()
        except ComfyError as exc:
            report["error"] = str(exc)
        try:
            report["samplers"] = self.samplers()
        except ComfyError:
            # Keep the legacy Euler graph available when sampler introspection is absent.
            pass
        return report

    def submit(self, graph, job_id):
        reply = self.json("POST","/prompt",dict(prompt=graph,prompt_id=job_id))
        raw = reply.get("prompt_id")
        if not isinstance(raw, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,80}", raw):
            raise ComfyError("ComfyUI nie zwróciło identyfikatora zadania")
        return raw

    @contextmanager
    def job(self, graph, job_id, progress, *, timeout=600):
        check_cancelled()
        try:
            job_id = self.submit(graph,job_id)
            progress("queued",None)
            yield self.wait(job_id,progress,timeout=timeout)
        except Cancelled:
            progress("cancel_"+self.cancel(job_id),None)
            raise
        except ComfyError:
            self.cancel(job_id)
            raise

    def upload_image(self, data, extension):
        if extension not in ("png","jpg","webp") or not 0 < len(data) <= PNG_LIMIT:
            raise ValueError("Obraz dla ComfyUI musi być w formacie PNG, JPG lub WebP i mieć do 32 MiB")
        filename = f"studio_{uuid.uuid4().hex}.{extension}"
        boundary = uuid.uuid4().hex
        header = (
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"type\"\r\n\r\ninput\r\n"
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"image\"; filename=\"{filename}\"\r\n"
            "Content-Type: application/octet-stream\r\n\r\n"
        )
        result = self.json("POST","/upload/image",header.encode()+data+f"\r\n--{boundary}--\r\n".encode(),
                           content_type=f"multipart/form-data; boundary={boundary}",timeout=30)
        if result.get("name")!=filename or result.get("subfolder") not in ("",None) or result.get("type")!="input":
            raise ComfyError("ComfyUI nie potwierdziło nazwy przesłanego obrazu")
        return filename

    def cancel(self, job):
        try:
            result = self.json("POST",f"/api/jobs/{job}/cancel",{})
            return "accepted" if result.get("cancelled") is True else "unconfirmed"
        except ComfyError as exc:
            if exc.status not in (404,405):
                return "unconfirmed"
        # Older servers can safely remove our pending job only. Never interrupt the global queue.
        try:
            self.request("POST","/queue",{"delete":[job]})
        except ComfyError:
            return "unconfirmed"
        return "legacy"

    def wait(self, job, progress, timeout=600):
        deadline = time.monotonic()+timeout
        last = None

        def remaining():
            check_cancelled()
            seconds = deadline-time.monotonic()
            if seconds <= 0:
                raise ComfyError("Przekroczono limit oczekiwania na ComfyUI")
            return seconds

        def poll(path):
            try:
                result = self.json("GET",path,timeout=min(7,remaining()))
            except ComfyError:
                remaining()
                raise
            remaining()
            return result

        while True:
            record = poll(f"/history/{job}").get(job)
            if isinstance(record,dict):
                status = record.get("status") or {}
                if not isinstance(status,dict):
                    raise ComfyError("Niepoprawny stan zadania ComfyUI")
                if status.get("status_str") == "error":
                    messages = status.get("messages") or []
                    if any(isinstance(item,list) and item and item[0]=="execution_interrupted" for item in messages):
                        raise ComfyError("Zadanie zostało przerwane w ComfyUI")
                    code = next((message[1].get("exception_type") for message in messages
                                 if isinstance(message,list) and len(message)==2 and message[0]=="execution_error"
                                 and isinstance(message[1],dict)), None)
                    detail = f" ({code})" if isinstance(code,str) and re.fullmatch(r"[\w.]{1,80}",code) else ""
                    raise ComfyError(f"Generowanie w ComfyUI zakończyło się błędem{detail}")
                if status.get("completed") is True or record.get("outputs"):
                    return record
            queue = poll("/queue")
            running = job in queue_ids(queue.get("queue_running",[]))
            pending = queue_ids(queue.get("queue_pending",[]))
            phase = ("running",None) if running else ("queued",pending.index(job)+1 if job in pending else None)
            if phase!=last:
                progress(*phase)
                last = phase
            event = cancel_event.get()
            pause = min(0.7,remaining())
            if event is None:
                time.sleep(pause)
            else:
                event.wait(pause)

    def image(self, record, prefix):
        return self.output_file(record,prefix,OUTPUT,"png",PNG_LIMIT)

    def output_file(self, record, prefix, node, extension, limit, *, timeout=7):
        try:
            files = record["outputs"][node]["images"]
            if not isinstance(files,list) or len(files)!=1 or not isinstance(files[0],dict):
                raise ValueError
            item = files[0]
        except (ValueError, KeyError, TypeError) as exc:
            raise ComfyError("ComfyUI nie zwróciło oczekiwanego pliku wyjściowego") from exc
        filename = item.get("filename")
        if (not isinstance(filename,str) or not re.fullmatch(re.escape(prefix)+r"_[0-9]+_?\."+extension,filename)
                or item.get("subfolder") not in ("",None) or item.get("type")!="output"):
            raise ComfyError("ComfyUI nie zwróciło oczekiwanego pliku wyjściowego")
        query = urlencode(dict(filename=filename,type="output",subfolder=""))
        return self.request("GET","/view?"+query,limit=limit,timeout=timeout)


def memory(value):
    return value if type(value) is int and 0 <= value <= 2**53-1 else None


def available_vram(status):
    return max((gpu["freeBytes"] for gpu in status.get("devices",[])
                if gpu.get("type") in ("cuda","hip","xpu") and memory(gpu.get("freeBytes")) is not None),
               default=None)


def queue_ids(queue):
    if not isinstance(queue,list):
        return []
    entries = [item for item in queue if isinstance(item,list) and len(item)>1
               and type(item[0]) in (int,float) and isinstance(item[1],str)]
    return [job[1] for job in sorted(entries,key=lambda job:job[0])]


def check_png(data, settings):
    if (len(data)<45 or not data.startswith(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR")
            or struct.unpack(">II",data[16:24])!=(settings.width,settings.height)
            or not data.endswith(b"\x00\x00\x00\x00IEND\xaeB\x60\x82")):
        raise ComfyError("ComfyUI nie zwróciło poprawnego PNG o żądanej rozdzielczości")


def write_png(path: Path, data: bytes):
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as file:
        temporary = Path(file.name)
        try:
            file.write(data)
            file.close()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


@contextmanager
def generation_lock(lock, progress, phase):
    while not lock.acquire(timeout=0.25):
        check_cancelled()
        progress(phase,None)
    try:
        check_cancelled()
        yield
    finally:
        lock.release()


@contextmanager
def gpu_job(client, model, progress, *, minimum=None, release_retained=False):
    with generation_lock(GPU_LOCK, progress, "gpu_wait"):
        local_llm.release_before_gpu()
        if minimum is not None:
            progress("checking_vram",None)
            free = available_vram({"devices":client.devices()})
            previous = GPU_MODELS.get(client.origin)
            if release_retained and (previous not in (None, model) or (free is not None and free<minimum*GIB)):
                queue = client.json("GET","/queue")
                if any(not isinstance(queue.get(key),list) or queue[key]
                       for key in ("queue_running","queue_pending")):
                    raise ComfyError("Kolejka ComfyUI jest zajęta. Zwolnienie VRAM wymaga pustej kolejki.")
                check_cancelled()
                progress("releasing_vram",None)
                client.request("POST","/free",{"unload_models":True,"free_memory":True})
                GPU_MODELS.pop(client.origin,None)
                # ComfyUI handles the release flag asynchronously on its idle worker.
                time.sleep(1)
                deadline = time.monotonic()+15
                while True:
                    check_cancelled()
                    free = available_vram({"devices":client.devices()})
                    if free is None or free>=minimum*GIB or time.monotonic()>=deadline:
                        break
                    time.sleep(.25)
            if free is None:
                raise ValueError(f"ComfyUI nie zgłasza wolnego VRAM GPU. Szacunek: {minimum} GiB")
            if free<minimum*GIB:
                raise ValueError(f"Wolny VRAM: {free/GIB:.1f} GiB. Szacunek: {minimum} GiB. Zmniejsz rozdzielczość, FPS lub czas.")
        GPU_MODELS[client.origin] = model
        with resources.measure("gpuSeconds"):
            yield


def generate(settings, client, folder, cache, progress, *, filename="image.png", minimum_vram=None):
    if not settings.prompt or not settings.model:
        raise ValueError("Text-to-Image wymaga promptu i wybranego modelu")
    key = hashlib.sha256(json.dumps([client.origin,workflow(settings,"studio")],sort_keys=True).encode()).hexdigest()
    output = folder/filename
    cache.mkdir(parents=True,exist_ok=True)
    target = cache/(key+".png")
    lock = CACHE_LOCKS[int(key[:2],16)%len(CACHE_LOCKS)]
    with generation_lock(lock, progress, "cache_wait"):
        if target.is_file() and target.resolve()==target and target.stat().st_size<=PNG_LIMIT:
            data = target.read_bytes()
            try:
                check_png(data,settings)
            except ComfyError:
                pass
            else:
                write_png(output,data)
                resources.hit("gpu")
                return True
        with gpu_job(client,settings.model,progress,minimum=minimum_vram,release_retained=minimum_vram is not None):
            infer(settings, client, target, output, progress)
        return False


def infer(settings, client, target, output, progress):
    if settings.model not in client.models():
        raise ValueError("Wybrany checkpoint nie jest dostępny w lokalnym ComfyUI")
    if settings.sampler != DEFAULT_SAMPLER and settings.sampler not in client.samplers():
        raise ValueError("Wybrany sampler nie jest dostępny w lokalnym ComfyUI")
    request_id = uuid.uuid4()
    prefix = "studio_"+request_id.hex
    with client.job(workflow(settings,prefix),str(request_id),progress) as result:
        progress("download",None)
        data = client.image(result,prefix)
        check_png(data,settings)
        check_cancelled()
        write_png(target,data)
        write_png(output,data)
