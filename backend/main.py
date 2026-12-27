"""Local-only API, workflow validation and a deliberately small execution engine."""
from __future__ import annotations

from backend import acceleration, artifacts, catalog, comfyui, film, image_video, local_llm, media, model_manager, ports, reel, reel_quality, reel_visual, remotion_adapter, scene_generator, storyboard, visual_engine
from http.client import HTTPException as HTTPClientError
from backend.tool_resolver import resolve_tool
from backend.processes import cancel_event, run_command
from backend import resource_manager as resources
from backend import animation, forced_alignment
import hashlib
import html
import json
import zipfile
import tempfile
from starlette.background import BackgroundTask
import os
import re
import sqlite3
from contextlib import closing
import subprocess
import threading
import time
import uuid
from collections import deque
from pathlib import Path
from typing import Literal
from urllib.parse import unquote

from fastapi import FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator
from starlette.middleware.trustedhost import TrustedHostMiddleware

ROOT = Path(__file__).resolve().parents[1]
DATA = Path(os.environ.get("STUDIO_DATA_DIR", ROOT / "studio-data")).resolve()
DATA.mkdir(parents=True, exist_ok=True)
DB = DATA / "studio.sqlite"
KINDS = {"voice","reel","media","storyboard","scene_generator","file","image","text_to_image","image_to_video","text_to_video","audio","edit","condition","export","transcribe","brief", "agent", "approval", "video", "output"}
PROVIDERS = {"manual", "claude", "codex"}
TOOLS = {"claude": "https://code.claude.com/docs/en/setup", "codex": "https://developers.openai.com/codex/cli", "ffmpeg": "https://ffmpeg.org/download.html", "ffprobe": "https://ffmpeg.org/download.html", "node": "https://nodejs.org/en/download", "uv": "https://docs.astral.sh/uv/getting-started/installation/", "comfy": "https://www.comfy.org/download"}
TOOLS["hyperframes"]="https://github.com/heygen-com/hyperframes"
TOOLS.update(chrome="https://www.google.com/chrome/",npm="https://docs.npmjs.com/")
TOOLS.update(whisper="https://github.com/openai/whisper",blender="https://www.blender.org/download/",
             gemini="https://github.com/google-gemini/gemini-cli",
             **{"mcp-video":"https://modelcontextprotocol.io/"})
ID = re.compile(r"^[a-zA-Z0-9_-]{1,80}$")

app = FastAPI(title="AI Workflow Studio", version="0.3.0")
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])

@app.middleware("http")
async def local_writes(request: Request, call_next):
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        origin = request.headers.get("origin")
        if origin and origin != str(request.base_url).rstrip("/") and origin not in {"http://127.0.0.1:5173", "http://localhost:5173", "http://127.0.0.1:8000", "http://localhost:8000"}:
            return JSONResponse({"detail": "Only local origins are allowed"}, status_code=403)
        # Neither type is CORS-safelisted, so another site cannot send it without a preflight.
        expected = "application/octet-stream" if request.url.path == "/api/media" else "application/json"
        if not request.headers.get("content-type", "").startswith(expected):
            return JSONResponse({"detail": "JSON required"}, status_code=415)
    return await call_next(request)

class Workflow(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    resourceId: str | None = Field(default=None,pattern=r"^[a-zA-Z0-9_-]{1,80}$")
    budget: resources.Budget | None = None
    nodes: list[dict] = Field(max_length=100)
    edges: list[dict] = Field(max_length=300)

class RunRequest(BaseModel):
    workflow: Workflow
    mode: Literal["preview", "execute"] = "preview"
    allow_external_ai: StrictBool = False

class Decision(BaseModel):
    approve: StrictBool
    auditioned: list[str] = Field(default_factory=list,max_length=60)
    corrections: dict[str,list[forced_alignment.Correction]] = Field(default_factory=dict,max_length=60)

class RegenerateScenes(BaseModel):
    scenes: list[str] = Field(min_length=1, max_length=storyboard.MAX_SCENES)
    edited: storyboard.Scene | None = None


class SceneRender(BaseModel):
    index: int = Field(ge=1, le=storyboard.MAX_SCENES)
    scene: storyboard.Scene
    settings: reel.Settings
    mediaRun: str | None = Field(default=None, pattern=r"^[a-f0-9]{32}$")


def init_db():
    with closing(sqlite3.connect(DB)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS workflows (id TEXT PRIMARY KEY, name TEXT NOT NULL, data TEXT NOT NULL, updated REAL NOT NULL)")

        db.execute("CREATE TABLE IF NOT EXISTS runs (id TEXT PRIMARY KEY, snapshot TEXT NOT NULL)")
        db.execute("CREATE TABLE IF NOT EXISTS planner_usage (id TEXT PRIMARY KEY, snapshot TEXT NOT NULL)")

init_db()


def validate(w: Workflow) -> list[str]:
    ids = set()
    for node in w.nodes:
        nid = node.get("id", "")
        data = node.get("data")
        if not isinstance(nid, str) or not ID.fullmatch(nid) or nid in ids or not isinstance(data, dict):
            raise ValueError("Niepoprawny lub powtórzony identyfikator bloku")
        if not isinstance(data.get("kind"),str) or data["kind"] not in KINDS:
            raise ValueError("Nieznany rodzaj bloku")
        if data.get("kind") == "agent" and str(data.get("provider", "manual")) not in PROVIDERS:
            raise ValueError("Nieznany dostawca AI")
        if not isinstance(data.get("text", ""), str) or len(data.get("text", "")) > 12000:
            raise ValueError("Tekst może mieć do 12 000 znaków")
        if nid.lower() in ids or Path(nid).is_reserved() or nid.lower() in {"constructor","prototype","__proto__"}:
            raise ValueError("Zarezerwowany lub powtórzony identyfikator")
        if not isinstance(data.get("label",""),str) or not isinstance(node.get("position",{}),dict):
            raise ValueError("Niepoprawna nazwa lub pozycja")
        if any(not isinstance(data.get(k,""),str) for k in ("engine","provider","animation","format","transition","style")):
            raise ValueError("Niepoprawne parametry tekstowe")
        if data["kind"]=="video" and data.get("engine")=="hyperframes":
            film.composition(film.Film.model_validate(data))
        if data["kind"]=="video" and data.get("engine")!="hyperframes":
            if data.get("engine","ffmpeg")!="ffmpeg" or data.get("animation","slide") not in ("slide","fade","static"):
                raise ValueError("Nieznany silnik lub animacja")
            if type(data.get("duration",5)) is not int or not 1<=data.get("duration",5)<=30 or data.get("format","9:16") not in ("9:16","16:9","1:1"):
                raise ValueError("Niepoprawny czas lub format planszy FFmpeg")
        if data["kind"]=="storyboard" and data.get("board"):
            storyboard.scenes_of(data["board"])
        if data["kind"]=="storyboard" and "studio" in data:
            animation.Studio.model_validate(data["studio"])
        if data["kind"]=="voice":
            animation.Voice.model_validate(data.get("voice",{}))
        if data["kind"]=="reel":
            reel.Settings.model_validate(data.get("reel", {}))
        if data["kind"] in {"text_to_image","scene_generator"}:
            comfyui.Settings.model_validate(data.get("comfy", {}))
        if data["kind"]=="scene_generator":
            generation = scene_generator.Settings.model_validate(data.get("sceneGenerator", {}))
            if generation.production and model_manager.basename(data.get("comfy",{}).get("model",""))!=scene_generator.SDXL.filename:
                raise ValueError("Smart Reel wymaga checkpointu SDXL Base 1.0")
        if data["kind"]=="image_to_video":
            image_video.Settings.model_validate(data.get("imageVideo", {}))
        if data["kind"]=="text_to_video":
            image_video.TextSettings.model_validate(data.get("textVideo", {}))
        if data["kind"]=="transcribe" and data.get("device","cpu") not in ("auto","cpu","gpu"):
            raise ValueError("Urządzenie Whisper: Auto, CPU lub GPU")
        if data["kind"]=="media" and data.get("asset"):
            if not isinstance(data["asset"],str) or not media.ASSET.fullmatch(data["asset"]) or data.get("assetType") not in ("image","video","audio","subtitles","json"):
                raise ValueError("Niepoprawny zaimportowany plik")
        elif data["kind"]=="media" and data.get("assetType"):
            raise ValueError("Niepoprawny zaimportowany plik")
        ids.add(nid.lower())
    ids = {n["id"] for n in w.nodes}
    if not ids:
        raise ValueError("Dodaj przynajmniej jeden blok")
    adjacency = {x: [] for x in ids}
    indegree = {x: 0 for x in ids}
    seen_edges = set()
    blocks = {n["id"]:n["data"] for n in w.nodes}
    for e in w.edges:
        a, b = e.get("source"), e.get("target")
        if not isinstance(a, str) or not isinstance(b, str) or a not in ids or b not in ids or a == b or any(not isinstance(e.get(k),(str,type(None))) for k in ("sourceHandle","targetHandle")):
            raise ValueError("Nieprawidłowe lub powtórzone połączenie")
        link = (a, b, *ports.resolve(e, blocks))
        if link in seen_edges:
            raise ValueError("Nieprawidłowe lub powtórzone połączenie")
        seen_edges.add(link); adjacency[a].append(b); indegree[b] += 1
    queue = deque(n["id"] for n in w.nodes if indegree[n["id"]] == 0)
    order = []
    while queue:
        a = queue.popleft(); order.append(a)
        for b in adjacency[a]:
            indegree[b] -= 1
            if not indegree[b]: queue.append(b)
    if len(order) != len(ids):
        raise ValueError("Graf zawiera cykl")
    incoming = ports.check(order, w.edges, blocks)
    for n in w.nodes:
        inputs=[t for _, _, t in incoming[n["id"]]]
        if n["data"]["kind"]=="voice" and inputs!=["json"]:
            raise ValueError("Połącz scenariusz JSON z lektorem.")
        if n["data"]["kind"]=="reel" and n["data"].get("reel",{}).get("animation2d"):
            tracks = incoming[n["id"]]
            gates = [s for s,_,t in tracks if t=="audio" and blocks[s]["kind"]=="approval"]
            visuals = [s for s,_,t in tracks if t=="timeline" and blocks[s].get("illustrate")]
            if (len(gates)!=1 or len(visuals)!=1 or len(tracks)!=2 or
                    incoming[visuals[0]]!=[(gates[0],"any","json")] or
                    len({s for s,_,_ in incoming[gates[0]]})!=1 or
                    blocks[incoming[gates[0]][0][0]]["kind"]!="voice"):
                raise ValueError("Animacja 2D wymaga odsłuchu i akceptacji lektora przed montażem.")
        if n["data"]["kind"]=="reel" and not set(inputs).intersection({"timeline","json"}):
            raise ValueError("Połącz oś czasu storyboardu z Produkcją rolki")
        if n["data"]["kind"]=="scene_generator" and inputs.count("json") != 1:
            raise ValueError("Podłącz jeden storyboard JSON do Generatora scen")
        if n["data"]["kind"]=="image_to_video" and inputs != ["image"]:
            raise ValueError("Podłącz jeden obraz do Image-to-Video")
        if n["data"]["kind"]=="text_to_video":
            if len(inputs)>1:
                raise ValueError("Podłącz jeden tekst lub storyboard JSON do Text-to-Video")
            if n["data"].get("textVideo",{}).get("sceneId") and inputs!=["json"]:
                raise ValueError("Podłącz storyboard JSON, aby wybrać scenę w Text-to-Video")
        if n["data"]["kind"]=="transcribe" and len(inputs)!=1:
            raise ValueError("Transkrypcja wymaga jednego źródła")
        if n["data"]["kind"]=="edit" and "video" in inputs and (set(inputs)!={"video"} or len(inputs)>8
                or len(inputs)<2 and all(s!="any" for _, s, _ in incoming[n["id"]])):
            raise ValueError("Połącz od 2 do 8 bloków wideo lub użyj samych tekstów")
        if n["data"]["kind"] in {"condition","edit","transcribe","export"} and not any(e["target"]==n["id"] for e in w.edges):
            raise ValueError("Podłącz dane wejściowe do bloku "+n["id"])
    return order

@app.get("/api/health")
def health():
    return {"status": "ok", "version": "0.3.0", "service": "ai-workflow-studio"}

@app.get("/api/tools")
def tools():
    reports = [*catalog.catalog(TOOLS), remotion_adapter.diagnostics(),
               *local_llm.diagnostics(SmartReelPlan.model_validate_json)]
    with LOCK:
        steps = [step for run in RUNS.values() for step in run["steps"].values()
                 if step.get("state") == "done"]
    tested = set()
    for step in steps:
        metadata = step["result"].get("metadata", {})
        if metadata.get("cacheHits") == 0:
            tested.update(metadata.get("sceneRenderers", []))
    for report in reports:
        if report["name"] in tested and report["installed"]:
            report["tested"] = True
    return reports


@app.get("/api/system")
def system():
    return catalog.inventory()


@app.post("/api/versions")
def versions(consent: Decision):
    if not consent.approve:
        raise HTTPException(403,"Wymagana zgoda")
    result = catalog.versions()
    if version := remotion_adapter.diagnostics()["version"]:
        result["remotion"] = version
    return result


@app.post("/api/acceleration")
def acceleration_report(consent: Decision):
    if not consent.approve:
        raise HTTPException(403,"Wymagana zgoda")
    return acceleration.report(DATA)


def read_comfyui_status():
    client = None
    try:
        client = comfyui.Client()
        return client, client.status()
    except (ValueError, comfyui.ComfyError) as exc:
        return client, dict(connected=False, endpoint=client.origin if client else None,
                            devices=[], models=[], error=str(exc))


@app.get("/api/comfyui")
def comfyui_report():
    _, status = read_comfyui_status()
    return dict(**status, checkpointOptions=model_manager.checkpoint_options(status))


@app.get("/api/model-manager")
def models_report():
    client, status = read_comfyui_status()
    return dict(model_manager.report(status, client), videoPresets=image_video.PRESETS)


download={"status":"idle","bytes":0}


@app.get("/api/package")
def progress():
    return download.copy()


@app.post("/api/package")
def package(consent: Decision):
    if not consent.approve:
        raise HTTPException(403,"Wymagana zgoda")
    with LOCK:
        if download["status"]=="running":
            raise HTTPException(409,"Pobieranie w toku")
        download.update(status="running",bytes=0,error=None)

    def transfer():
        try:
            catalog.stage(DATA,download)
            download.update(status="verified")
        except Exception as exc:
            download.update(status="failed",error=str(exc)[:300])
    threading.Thread(target=transfer,daemon=True).start()
    return progress()

@app.post("/api/validate")
def validate_import(workflow: Workflow):
    try:
        return {"order":validate(workflow)}
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from exc


@app.get("/api/workflows")
def list_workflows():
    with closing(sqlite3.connect(DB)) as db, db:
        rows = db.execute("SELECT id,name,data,updated FROM workflows ORDER BY updated DESC").fetchall()
    return [{"id": i, "name": name, "workflow": json.loads(data), "updated": updated} for i, name, data, updated in rows]

@app.post("/api/workflows", status_code=201)
def save_workflow(w: Workflow):
    try: validate(w)
    except ValueError as e: raise HTTPException(422, str(e)) from e
    i = uuid.uuid4().hex
    with closing(sqlite3.connect(DB)) as db, db:
        db.execute("INSERT INTO workflows VALUES (?,?,?,?)", (i, w.name, w.model_dump_json(), time.time()))
    return {"id": i, "name": w.name}

@app.put("/api/workflows/{workflow_id}")
def update_workflow(workflow_id: str, w: Workflow):
    try: validate(w)
    except ValueError as e: raise HTTPException(422, str(e)) from e
    with closing(sqlite3.connect(DB)) as db, db:
        cursor = db.execute("UPDATE workflows SET name=?,data=?,updated=? WHERE id=?", (w.name, w.model_dump_json(), time.time(), workflow_id))
        if not cursor.rowcount: raise HTTPException(404, "Workflow not found")
    return {"id": workflow_id, "name": w.name}

RUNS: dict[str, dict] = {}
WORKERS: dict[str, threading.Event] = {}
LOCK = threading.RLock()


def checkpoint(run):
    event = [run["status"],run["position"]]
    log = run.setdefault("events",[])
    if not log or log[-1][1:]!=event:
        log.append([time.time(),*event])
    snapshot = {k:v for k,v in run.items() if k != "allow_external_ai"}
    with closing(sqlite3.connect(DB)) as db, db:
        db.execute("INSERT OR REPLACE INTO runs VALUES (?,?)", (run["id"], json.dumps(snapshot)))


def restore():
    with closing(sqlite3.connect(DB)) as db, db:
        rows = db.execute("SELECT snapshot FROM runs").fetchall()
    for row, in rows:
        run = json.loads(row)
        run["allow_external_ai"] = False
        if run["status"] in ("queued", "running") and run["position"]==len(run["order"]):
            run.update(status="done",finished=time.time())
            checkpoint(run)
        if run["status"] in ("queued", "running"):
            run.update(status="failed", error="Przerwano przez restart serwera")
            checkpoint(run)
        RUNS[run["id"]] = run


restore()


@app.get("/api/runs")
def history():
    with LOCK:
        return [dict(public_run(r), name=r["workflow"]["name"], total=len(r["order"]))
                for r in sorted(RUNS.values(), key=lambda r:-r["started"])]


def public_run(run: dict):
    exposed = {k: v for k, v in run.items() if k not in {"workflow", "order", "position", "allow_external_ai", "sceneSource","agentAnswers"}}
    exposed["resourceId"] = run["workflow"].get("resourceId")
    return json.loads(json.dumps(dict(exposed,total=len(run["order"]))))


def subprocess_checked(args: list[str], cwd: Path, stdin: str | None = None, timeout: int = 180, env=None):
    return run_command(args, cwd, stdin=stdin, timeout=timeout, env=env)


def run_agent(provider: str, prompt: str, folder: Path):
    if provider == "manual": return {"text": prompt, "note": "Przygotowano prompt bez użycia modelu."}
    binary = resolve_tool(provider)
    if not binary: raise RuntimeError(f"{provider} CLI not found; configure it first")
    if provider == "claude":
        args = [binary, "-p", "--output-format", "json", "--tools", "", "--disallowedTools", "mcp__*", "--permission-mode", "plan"]
    else:
        args = [binary, "--ask-for-approval", "never", "-c", "features.shell_tool=false", "-c", "mcp_servers={}", "exec", "--json", "--sandbox", "read-only", "--ephemeral", "--skip-git-repo-check", "-"]
    call = resources.start(provider,prompt)
    raw = subprocess_checked(args, folder, stdin=prompt, timeout=180)
    result, usage = resources.cli_result(provider,raw)
    resources.finish(call,result,usage)
    if not result: raise RuntimeError("Agent returned no text")
    return {"text": result[:16000], "note": f"Response from {provider} (planning only)"}


class Proposal(BaseModel):
    provider: Literal["claude","codex"]
    brief: str = Field(min_length=1,max_length=4000)
    consent: StrictBool = False
    budget: resources.Budget | None = None
    resourceId: str | None = Field(default=None,pattern=r"^[a-zA-Z0-9_-]{1,80}$")
    workflowName: str = Field(default="Planer",max_length=100)


@app.get("/api/resources/plans")
def planner_usage():
    with closing(sqlite3.connect(DB)) as db:
        return [json.loads(row[0]) for row in db.execute("SELECT snapshot FROM planner_usage ORDER BY rowid DESC")]


def track_plan(request, execute):
    usage = resources.ledger(request.budget.model_dump() if request.budget else None)
    context = resources.active.set(usage)
    try:
        return execute()
    except resources.BudgetExceeded as exc:
        raise HTTPException(429,str(exc)) from exc
    finally:
        resources.active.reset(context)
        if usage["calls"] or usage["cache"]:
            row = dict(id=uuid.uuid4().hex,name=request.workflowName,resourceId=request.resourceId,
                       started=time.time(),resources=usage,provider=request.provider)
            with closing(sqlite3.connect(DB)) as db, db:
                db.execute("INSERT INTO planner_usage VALUES (?,?)",(row["id"],json.dumps(row)))


def external_plan(provider, prompt, validate, *, cache=True):
    key = hashlib.sha256(json.dumps([provider,prompt]).encode()).hexdigest()
    def generate():
        with tempfile.TemporaryDirectory(dir=DATA) as folder:
            return run_agent(provider,prompt,Path(folder))["text"]
    if not cache:
        return validate(generate())
    return resources.cached_plan(DATA/"cache"/"planner"/(key+".json"),validate,generate,prompt)


class SmartReelRequest(Proposal):
    provider: Literal["claude","codex","local"]
    local: local_llm.Settings | None = None
    scenes: int = Field(ge=1,le=12,strict=True)
    duration: int | None = Field(default=None,ge=4,le=60,strict=True)
    language: Literal["pl-PL","en-US"] = "pl-PL"
    style: str = Field(default="Filmowy",max_length=100)
    automatic: StrictBool = False


class SmartReelScene(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    text: str = Field(min_length=1,max_length=500)
    narration: str = Field(default="",max_length=500)
    visualPrompt: str = Field(min_length=1,max_length=3000)
    motionPrompt: str = Field(default="",max_length=1500)
    visualTemplate: str | None = Field(default=None,max_length=64)
    bars: list[visual_engine.Bar] = Field(default_factory=list,max_length=4)

    @field_validator("visualTemplate")
    @classmethod
    def known_template(cls, value):
        return value if value in visual_engine.TEMPLATES else None


class SmartReelPlan(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    style: str = Field(min_length=1,max_length=900)
    scenes: list[SmartReelScene] = Field(min_length=1,max_length=12)


class VoicePreview(BaseModel):
    text: str = Field(min_length=1,max_length=240)
    language: Literal["pl-PL","en-US"]
    speech: reel.narration.Voice
    audition: StrictBool = False


@app.get("/api/reel/voices")
def reel_voices():
    from backend import canora, chatterbox, xtts
    voices = [v for v in ("gosia","darkman") if reel.narration.piper_runtime(v)]
    return {"piper":bool(voices),"piperVoices":voices,"mms":bool(reel.narration.mms_runtime()),
            "windows":os.name=="nt","chatterbox":bool(chatterbox.runtime()),"xtts":bool(xtts.runtime()),"xttsVoices":xtts.VOICES,"canora":bool(canora.runtime())}


@app.post("/api/reel/voice-preview")
def voice_preview(request: VoicePreview):
    try:
        with tempfile.TemporaryDirectory(dir=DATA) as temporary:
            path, = reel.narration.synthesize(Path(temporary),[request.text],request.language,request.speech)
            if request.audition:
                path = reel.narration.audition(path)
            return Response(path.read_bytes(),media_type="audio/wav")
    except (ValueError,RuntimeError,OSError) as exc:
        raise HTTPException(422,str(exc)) from exc


@app.post("/api/reel/local-models")
def local_models(request: local_llm.Endpoint):
    try:
        return {"models":request.models()}
    except (OSError,ValueError,TypeError,KeyError,RuntimeError,HTTPClientError) as exc:
        raise HTTPException(502,"Sprawdź adres i działanie lokalnego serwera LLM.") from exc


def automatic_prompt(request):
    language = "polski" if request.language=="pl-PL" else "angielski"
    words = max(3,round(request.duration/request.scenes*1.7))
    return (f'Zwróć wyłącznie JSON. Rolka edukacyjna, dokładnie {request.scenes} scen. '
            f'Język narracji: {language}. Styl: {request.style}. Temat: {request.brief}. '
            'Zacznij od pytania, wyjaśnij przyczynę, pokaż przykład i zakończ wnioskiem. '
            f'Napisz w każdej scenie jedno krótkie zdanie lektora, maksymalnie {words} słów. '
            'Zachowaj ciągłość. Opisz po angielsku konkretne, różne kadry fotograficzne. '
            'Schemat: {"style":"spójny styl po angielsku","scenes":[{"narration":"kwestia lektora",'
            '"visualPrompt":"English shot description"}]}.')


def normalize_production(text, request):
    """Keep only story data. The planner cannot select executable tools or settings."""
    data = json.loads(re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$","",text,flags=re.I))
    if not isinstance(data,dict) or not isinstance(data.get("scenes"),list):
        raise ValueError("Oczekiwano listy scen.")
    style = data.get("style") or request.style
    if not isinstance(style,str):
        raise ValueError("Niepoprawny styl ujęć.")
    shots, prompts, spoken = [], set(), set()
    for row in data["scenes"]:
        if isinstance(row,str):
            row = {"narration":row,"visualPrompt":f"{request.brief}. {row}"}
        elif isinstance(row,list) and len(row)==2:
            row = dict(narration=row[0],visualPrompt=row[1])
        if not isinstance(row,dict):
            raise ValueError("Niepoprawna scena.")
        line = row.get("narration") or row.get("text")
        image = row.get("visualPrompt")
        if not isinstance(line,str) or not isinstance(image,str):
            raise ValueError("Scena wymaga wypowiedzi i opisu obrazu.")
        line = " ".join(line.split()).strip('“”"')
        image = " ".join(image.split())
        if not line or not image or line.casefold() in spoken:
            raise ValueError("Pusta lub powtórzona wypowiedź.")
        spoken.add(line.casefold())
        if image.casefold() in prompts:
            angle = ("wide establishing shot","extreme macro","close-up from the side","overhead view")
            image = f"{angle[len(shots)%len(angle)]}, {image}, {line}"
        prompts.add(image.casefold())
        title = row.get("text") or line
        shots.append(SmartReelScene(text=title,narration=line,visualPrompt=image,
                                    visualTemplate=row.get("visualTemplate"),bars=row.get("bars") or []))
    return SmartReelPlan(style=style,scenes=shots)


def production_prompt(request):
    language = "polski" if request.language=="pl-PL" else "angielski"
    words = max(3,round(request.duration/request.scenes*1.95))
    return (f'Zwróć tylko JSON. Rolka {request.duration} s, {request.scenes} scen, język {language}. '
            f'Styl: {request.style}. Temat: {request.brief}. '
            'Pierwsza wypowiedź MUSI być krótkim pytaniem. Wyjaśnij przyczynę, podaj przykład, zakończ wnioskiem. '
            f'Płynny lektor, jedno krótkie zdanie na scenę. Maksymalnie {words} słów w każdym polu narration. '
            'Każda scena to odrębne ujęcie. Podaj po angielsku konkretne obiekty, perspektywę i akcję, bez liter. '
            'Jeśli temat zawiera wiarygodne proporcje, w jednej scenie dodaj bars z 2-3 wartościami procentowymi '
            'i krótkimi etykietami. Nie wymyślaj liczb. Schemat: '
            '{"style":"soft light, teal and amber","scenes":[{"text":"krótki tytuł",'
            '"narration":"wypowiedź","visualPrompt":"English shot description",'
            '"bars":[{"label":"etykieta","value":25}]}]}. Poza wykresem pomiń bars. Nie powtarzaj wykresów.')


@app.post("/api/reel/plan")
def plan_smart_reel(request: SmartReelRequest):
    if request.provider!="local" and not request.consent:
        raise HTTPException(403,"Wymagana zgoda na zewnętrzne AI")
    if request.provider=="local" and not request.local:
        raise HTTPException(422,"Wybierz lokalny model i adres serwera.")
    if request.automatic and (request.provider!="local" or not request.duration):
        raise HTTPException(422,"Automatyczna produkcja wymaga lokalnego modelu i czasu filmu.")
    if request.duration and (request.scenes<4 or request.duration<request.scenes):
        raise HTTPException(422,"Wybierz co najmniej cztery sceny i minimum sekundę na scenę.")
    prompt = f"""Plan one short vertical reel. Return only JSON with exactly {request.scenes} scenes:
{{"style":"shared visual palette, lighting and subject details",
"scenes":[{{"text":"short Polish narration","visualPrompt":"English image description","motionPrompt":"English motion description or empty","visualTemplate":"template ID"}}]}}.
Choose a visualTemplate for each scene from {', '.join(visual_engine.TEMPLATES)}.
Keep the same subject and aesthetic. Mark up to {min(2,max(1,request.scenes//2))} scenes for video motion.
Return descriptions only, no code, URLs, extra keys or durations.
User brief follows.\n"""
    def validate_plan(text):
        plan = normalize_production(text,request) if request.automatic else SmartReelPlan.model_validate_json(text)
        if len(plan.scenes)!=request.scenes:
            raise ValueError("Niepoprawna liczba scen")
        if request.duration:
            for field in ("visualPrompt","narration"):
                values = [getattr(s,field).casefold() for s in plan.scenes]
                if not all(values) or len(set(values))!=len(values):
                    raise ValueError("Każda scena wymaga odrębnego ujęcia i wypowiedzi.")
        return plan

    try:
        if request.provider=="local":
            prompt = (f'Zwróć wyłącznie JSON. Rolka edukacyjna, dokładnie {request.scenes} scen. '
                      'Schemat: {"style":"spójny styl po angielsku","scenes":[{"text":"krótki tytuł PL",'
                      '"narration":"naturalna kwestia lektora PL","visualPrompt":"obraz EN"}]}. '
                      'Bez dodatkowych kluczy. Temat: ')
            if request.automatic:
                prompt = automatic_prompt(request)
            elif request.duration:
                prompt = production_prompt(request)
            with comfyui.GPU_LOCK:
                def release_comfy():
                    comfyui.release_idle(comfyui.Client())
                    time.sleep(1)
                return track_plan(request,lambda: local_llm.plan(
                    request.local,prompt if request.duration else prompt+request.brief,DATA/"cache"/"local-planner",validate_plan,
                    before_inference=release_comfy,scene_count=request.scenes if request.automatic else None))
        if request.duration:
            prompt = production_prompt(request)
        else:
            prompt += request.brief
        return track_plan(request,lambda: external_plan(request.provider,prompt,validate_plan))
    except (ValueError,TypeError,KeyError,IndexError) as exc:
        if request.provider=="local" and type(exc) is ValueError:
            raise HTTPException(422,str(exc)) from exc
        raise HTTPException(422,"Agent zwrócił nieprawidłowy storyboard") from exc
    except comfyui.ComfyError as exc:
        raise HTTPException(409,str(exc)) from exc
    except (OSError,RuntimeError,subprocess.SubprocessError,HTTPClientError) as exc:
        if request.provider=="local":
            raise HTTPException(502,"Sprawdź lokalny serwer LLM i wybrany model.") from exc
        raise HTTPException(502,"Sprawdź instalację i logowanie CLI agenta") from exc


@app.post("/api/reel/visual-preview")
def visual_preview(scene: storyboard.Scene, format: Literal["9:16","16:9","1:1"] = "9:16"):
    options = scene.visual or visual_engine.Options()
    if scene.illustration and scene.illustration.style=="code" and options.renderer not in ("hyperframes-2","remotion"):
        options = options.model_copy(update={"renderer":"hyperframes-2","overlay":"none"})
    mode = visual_engine.production_mode(dict(scene.model_dump(exclude_none=True),index=1))
    if mode:
        options = visual_engine.direct(options,scene.narration,scene.visualPrompt,1,mode)
    visual = visual_engine.resolve(options,scene.text,scene.visualPrompt)
    if visual.get("renderer") == "ffmpeg":
        raise HTTPException(422,"Podgląd FFmpeg jest dostępny jako klip sceny po renderowaniu")
    duration = scene.duration
    details = dict(duration=duration,camera=visual["camera"],visual=visual,captions=[],
                   layers=[dict(role="text",text=scene.text,start=0,end=duration)])
    if scene.illustration:
        details.update(illustration=scene.illustration.model_dump(),variation=scene.variation,layers=[],
                       story=scene.narration or scene.text)
        if scene.illustration.style=="code":
            from backend import code_video
            import base64
            params = scene.illustration.code or code_video.Component()
            details["illustration"]["code"] = params.model_dump()
            if params.resolve(details["story"]) in ("image","character"):
                path = code_video.image(DATA,params)
                encoded = base64.b64encode(path.read_bytes()).decode("ascii")
                details["layers"] = [dict(role="image",start=0,end=duration,file="data:image/"+path.suffix[1:]+";base64,"+encoded)]
    if mode and mode!="hybrid":
        details.update(productionMode=mode,subject=visual_engine.subject(scene.narration+" "+scene.visualPrompt),
                       story=scene.narration or scene.text,layers=[])
    width, height = {"9:16":(216,384),"16:9":(272,153),"1:1":(216,216)}[format]
    html = reel_visual.composition(details,width,height,reel_visual.PRESETS["cinematic"],
                                   reel.SubtitleStyle(),preview=True)
    return {"template":visual["template"],"renderer":visual.get("renderer","classic"),
            "width":width,"height":height,"html":html}


@app.post("/api/propose")
def propose(request: Proposal):
    if not request.consent:
        raise HTTPException(403,"Wymagana zgoda na zewnętrzne AI")
    prompt = """Return only JSON without markdown. Design a complete Polish workflow for the following user brief.
Schema {"name":"...", "steps":[{"kind":"brief","text":"...","after":[]},{"kind":"approval","after":[0]},
{"kind":"output","after":[1]}]}. Each after entry is the zero-based index of an earlier prerequisite.
Use branches where useful and connect all steps to the final output. Start with brief, end output.
Allowed kinds: brief, edit (append text or concatenate >=2 directly connected video clips),
image (PNG slide), audio (4s tone), approval, video (HyperFrames), output (TXT),
export (TXT or HTML if document=true), transcribe (Whisper, one direct audio or video parent).
Every media or transcription step must depend on an approval step. Video requires text with
one nonempty line per scene (max 90 chars),
scenes 1..12, duration in whole seconds >= scenes <=60, format 9:16 or 16:9, fps 24 or 30,
animation Typografia, 2D, Motion Graphics, Infografika, Parallax 2.5D or Izometria.
Use only text and parameters, no code or URLs.
User brief follows.\n"""
    try:
        return track_plan(request,lambda: external_plan(request.provider,prompt+request.brief,
            lambda answer:proposal_graph(json.loads(answer)),cache=bool(request.resourceId)))
    except (ValueError,TypeError,KeyError,AttributeError) as exc:
        raise HTTPException(422,"Agent zwrócił nieprawidłowy plan. Doprecyzuj opis i spróbuj ponownie.") from exc
    except (OSError,RuntimeError,subprocess.SubprocessError) as exc:
        raise HTTPException(502,"Sprawdź instalację i logowanie CLI agenta.") from exc


def proposal_graph(plan):
    steps=plan["steps"]
    if not isinstance(steps,list) or not 2<=len(steps)<=20 or steps[0]["kind"]!="brief" or steps[-1]["kind"]!="output":
        raise ValueError()
    nodes,edges=[],[]
    allowed = {
        "brief": ("Dane wejściowe", "TXT"), "edit": ("Montaż", "TXT"),
        "image": ("Plansza", "PNG"), "audio": ("Melodia", "WAV"),
        "video": ("Film", "MP4"), "output": ("Zapis rezultatu", "TXT"),
        "approval": ("Akceptacja", None), "export": ("Eksport", "TXT"),
        "transcribe": ("Transkrypcja", "TXT"),
    }
    tools, models = set(), set()
    ancestors, layers, rows, results = [], [], {}, []
    for i, step in enumerate(steps):
        kind = step["kind"]
        label, artifact_format = allowed[kind]
        after = step.get("after", [i-1] if i else [])
        if (not isinstance(after, list) or len(after) > i
                or any(type(parent) is not int or not 0 <= parent < i for parent in after)
                or len(set(after)) != len(after) or bool(after) != bool(i)):
            raise ValueError("Niepoprawne zależności propozycji")
        previous = set(after)
        for parent in after:
            previous.update(ancestors[parent])
        ancestors.append(previous)
        media_edit = kind == "edit" and any(steps[p]["kind"] == "video" for p in after)
        requires_approval = kind in {"image", "video", "audio", "transcribe"} or media_edit
        if requires_approval and not any(steps[p]["kind"] == "approval" for p in previous):
            raise ValueError("Krok produkcyjny wymaga poprzedzającej akceptacji")
        data = dict(kind=kind, label=label, text=step.get("text",""))
        if kind == "video":
            settings = film.Film.model_validate(step)
            data.update(settings.model_dump(), engine="hyperframes")
            tools.update(["hyperframes","node","ffmpeg","ffprobe","Chrome"])
            if settings.voice != "none":
                tools.add(f"Głos Windows {settings.voice}")
        if kind == "image" or media_edit:
            tools.add("ffmpeg")
        if media_edit:
            tools.add("ffprobe")
            artifact_format = "MP4"
        if kind == "transcribe":
            tools.update(["whisper", "ffmpeg"])
            models.add("Whisper base.pt")
        if kind == "export" and step.get("document") is True:
            data["document"] = True
            artifact_format = "HTML"
        layer = max((layers[p] + 1 for p in after), default=0)
        layers.append(layer)
        row = rows.get(layer, 0)
        rows[layer] = row + 1
        nodes.append(dict(id=f"p{i}", position=dict(x=layer * 270, y=50 + row * 145), data=data))
        edges.extend(dict(source=f"p{parent}", target=f"p{i}") for parent in after)
        if artifact_format:
            results.append(dict(node=f"p{i}", format=artifact_format))
    if len(ancestors[-1]) != len(steps) - 1:
        raise ValueError("Połącz wszystkie kroki z wynikiem końcowym")
    w=Workflow(name=plan["name"],nodes=nodes,edges=edges)
    order = validate(w)
    return dict(name=w.name, workflow=w.model_dump(), order=order, results=results,
                tools=sorted(tools), models=sorted(models))


def render_video(data: dict, text: str, folder: Path, run_id: str, node_id: str):
    """Produce a basic animated title card, not generative AI footage."""
    ffmpeg, ffprobe = resolve_tool("ffmpeg"), resolve_tool("ffprobe")
    if not ffmpeg or not ffprobe: raise RuntimeError("FFmpeg and FFprobe are required")
    if data.get("engine")=="hyperframes":
        film.render(data,folder)
        meta=json.loads(subprocess_checked([ffprobe,"-v","error","-show_entries",
             "stream=codec_name,width,height,r_frame_rate:format=duration","-of","json","video.mp4"],folder,timeout=30))
        return dict(text=data["text"],note="Render HyperFrames",metadata=meta,
                    artifact=f"/api/runs/{run_id}/artifacts/{node_id}",source="index.html",
                    sound=bool(data.get("music") or data.get("effects") or data.get("voice","none")!="none"))
    duration = int(data.get("duration", 5))
    if not 1 <= duration <= 30: raise ValueError("Duration must be between 1 and 30 seconds")
    size = {"9:16": (720,1280), "16:9": (1280,720), "1:1": (720,720)}.get(data.get("format", "9:16"))
    if not size: raise ValueError("Unsupported video format")
    style = data.get("animation", "slide")
    if style not in {"slide", "fade", "static"}: raise ValueError("Unsupported title animation")
    caption = (data.get("text", "").strip() or text.strip() or "AI Workflow Studio")[:70].replace("\n", " ")
    (folder / "caption.txt").write_text(caption, encoding="utf-8")
    width,height = size
    fontsize = max(24, min(58, int(width / max(10, len(caption)) * 1.65)))
    x = "(w-tw)/2" if style != "slide" else "(w-tw)/2-(1-min(t/0.8\\,1))*w"
    alpha = ":alpha='min(1\\,t/0.8)'" if style == "fade" else ""
    draw = f"drawtext=textfile=caption.txt:expansion=none:fontcolor=white:fontsize={fontsize}:x='{x}':y='(h-th)/2'{alpha}"
    output = folder / "video.mp4"
    subprocess_checked([ffmpeg,"-hide_banner","-loglevel","error","-y","-f","lavfi","-i",f"color=c=0x16243c:s={width}x{height}:r=30:d={duration}","-vf",draw,"-c:v","libx264","-pix_fmt","yuv420p","-movflags","+faststart",str(output)], folder, timeout=180)
    probed = json.loads(subprocess_checked([ffprobe,"-v","error","-show_entries","stream=codec_name,width,height,r_frame_rate:format=duration","-of","json",str(output)],folder,timeout=30))
    return {"text":caption,"note":"Animated title card rendered locally", "artifact": f"/api/runs/{run_id}/artifacts/{node_id}","metadata":probed}


def montage(run,nid,clips,previous):
    folder=DATA/"runs"/run["id"]/nid
    folder.mkdir(parents=True,exist_ok=True)
    ffmpeg,ffprobe=resolve_tool("ffmpeg"),resolve_tool("ffprobe")
    if not ffmpeg or not ffprobe:
        raise ValueError("Wymagany FFmpeg i FFprobe")
    args=[ffmpeg,"-v","error","-y"]
    filters=[]
    for i,clip in enumerate(clips):
        args.extend(["-i",str(artifact_path(clip))])
        filters.append(f"[{i}:v]scale=1280:720:force_original_aspect_ratio=decrease,"
                       f"pad=1280:720:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=30,setpts=PTS-STARTPTS[v{i}]")
        streams=clip["metadata"]["streams"]
        if any(s.get("codec_type")=="audio" or s.get("codec_name")=="aac" for s in streams):
            filters.append(f"[{i}:a]aformat=sample_rates=44100:channel_layouts=stereo,asetpts=PTS-STARTPTS[a{i}]")
        else:
            seconds=float(clip["metadata"]["format"]["duration"])
            filters.append(f"anullsrc=r=44100:cl=stereo:d={seconds:.6f}[a{i}]")
    labels="".join(f"[v{i}][a{i}]" for i in range(len(clips)))
    filters.append(f"{labels}concat=n={len(clips)}:v=1:a=1[outv][outa]")
    subprocess_checked(args+["-filter_complex",";".join(filters),"-map","[outv]","-map","[outa]",
                          "-c:v","libx264","-pix_fmt","yuv420p","-c:a","aac","video.mp4"],folder,timeout=420)
    meta=json.loads(subprocess_checked([ffprobe,"-v","error","-show_entries",
             "stream=codec_name,width,height,r_frame_rate:format=duration","-of","json","video.mp4"],folder,timeout=30))
    return dict(text=previous,note="Montaż 720p",metadata=meta,
                artifact=f"/api/runs/{run['id']}/artifacts/{nid}")


def collect(run, nid):
    """Artifacts delivered to a block as (target port, artifact) pairs, in connection order."""
    workflow = run["workflow"]
    blocks = {n["id"]:n["data"] for n in workflow["nodes"]}
    found, seen = [], set()
    for edge in workflow["edges"]:
        if edge["target"]!=nid:
            continue
        s, t = ports.resolve(edge, blocks)
        for item in artifacts.of_step(DATA, run["id"], edge["source"], run["steps"][edge["source"]]):
            if (item.get("metadata") or {}).get("scenePreview"):
                continue
            if s in ("any", item["type"]) and ports.compatible(item["type"], t) and (t, item["id"], item["node"]) not in seen:
                seen.add((t, item["id"], item["node"]))
                found.append((t, item))
    return found


def input_text(run, nid):
    """Text context of a block: captions of its parents, or contents of structured files sent to a text or JSON port."""
    workflow = run["workflow"]
    blocks = {n["id"]:n["data"] for n in workflow["nodes"]}
    parts, seen = [], set()
    for edge in workflow["edges"]:
        if edge["target"]!=nid:
            continue
        s, t = ports.resolve(edge, blocks)
        step = run["steps"][edge["source"]]
        files = [x for x in artifacts.of_step(DATA, run["id"], edge["source"], step)
                 if x["type"]==s and s in ("json","timeline","subtitles") and t in ("text","json")]
        key = (edge["source"], s if files else None)
        if key not in seen:
            seen.add(key)
            parts.extend([artifact_path(x).read_text(encoding="utf-8") for x in files]
                         or [step.get("result",{}).get("text","")])
    return "\n".join(v for v in parts if v)[:24000]


def write_storyboard(folder, scenes, timeline):
    for name, value in (("storyboard.json",scenes),("timeline.json",timeline)):
        (folder/name).write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding="utf-8")


def studio_plan(config,topic):
    if config.style=="code":
        from backend import code_video
        prompt = ("Polski storyboard JSON, 6 scen. Tylko {scenes:[{narration,title,steps?,bars?}]}. "
                  "Narracja maks. 7 słów, tytuł do 4 słów, kroki 2–4 etykiety, bars: [{label,value}] "
                  "wyłącznie procenty z tematu. Bez kodu. Temat: "+topic)
        return local_llm.plan(config.local,prompt,DATA/"cache"/"code-planner",
                              lambda raw:code_video.validated_plan(raw,6))
    if config.director:
        # Creative Director: one cached Claude request per standard reel, only with consent.
        from backend import editorial
        if not config.director.consent:
            raise ValueError("Zaznacz zgodę na jedno zapytanie Creative Director do Claude.")
        count = config.director.scenes
        return external_plan("claude",editorial.prompt(topic,count,config.duration),
                             lambda text: editorial.entries(text,count,config.duration))
    request = SmartReelRequest(provider="local",local=config.local,brief=topic,scenes=4,
                               duration=config.duration,style=config.style,automatic=True)
    return [s.model_dump() for s in plan_smart_reel(request).scenes]


def voice_step(folder,received,data):
    sources = [item for _,item in received if item["filename"]=="storyboard.json"]
    if len(sources)!=1:
        raise ValueError("Wymagany jeden scenariusz.")
    folder.mkdir(parents=True,exist_ok=True)
    board = reel.read_json(reel.local_asset(DATA,sources[0]))
    voice = animation.Voice.model_validate(data.get("voice",{}))
    timed, files = animation.recordings(DATA,folder,board,voice)
    from backend import word_captions
    checks = [dict(layers=[dict(role="voice",path=path)],
                   captions=[dict(start=0,end=meta["duration"],text=scene["narration"])])
              for (path,_,meta),scene in zip(files,timed["scenes"])]
    if voice.alignment=="whisperx":
        forced_alignment.align(checks,folder,DATA/"cache"/"whisperx",voice.alignmentDevice)
        word_captions.detect_languages(checks,folder,voice.alignmentDevice)
    else:
        word_captions.transcribe(checks,folder/"sound.wav",DATA/"cache"/"word-captions")
    for (_,_,meta),check in zip(files,checks):
        meta["speechCheck"] = check["speechCheck"]
    (folder/"storyboard.json").write_text(json.dumps(timed,ensure_ascii=False),encoding="utf-8")
    return dict(filename="storyboard.json",text="\n".join(s["narration"] for s in timed["scenes"]),
                note=f"Odsłuch · {timed['duration']:g} s z pauzami"),files


def video_text_settings(run, nid, data, received):
    settings = image_video.TextSettings.model_validate(data.get("textVideo",{}))
    boards = [item for port, item in received if port=="json"]
    if boards:
        if len(boards)!=1 or boards[0]["type"]!="json":
            raise ValueError("Text-to-Video wymaga jednego storyboardu JSON")
        return settings.for_scene(scene_generator.load(DATA,boards[0]))
    if settings.sceneId:
        raise ValueError("Brak storyboardu JSON z wybraną sceną")
    if settings.prompt:
        return settings
    return settings.model_copy(update={"prompt":input_text(run,nid).strip()[:4000]})


def generate_scenes(run, nid, data, received):
    folder = DATA/"runs"/run["id"]/nid
    folder.mkdir(parents=True,exist_ok=True)
    selected = None
    if source := run.get("sceneSource"):
        with LOCK:
            earlier = RUNS[source["run"]]
            inputs = artifacts.of_step(DATA, earlier["id"], nid, earlier["steps"][nid])
        selected = set(source["scenes"])
        boards = [item for item in inputs if item["filename"]=="storyboard.json"]
    else:
        inputs = [item for _, item in received]
        boards = [item for port, item in received if port=="json" and item["type"]=="json"]
    if len(boards)!=1:
        raise ValueError("Generator scen wymaga jednego pliku storyboardu JSON")
    board = scene_generator.load(DATA, boards[0])
    if source and source.get("edited"):
        edited = source["edited"]
        for i, entry in enumerate(board["scenes"]):
            if entry["id"] in selected:
                scene = dict(edited,id=entry["id"],variation=entry.get("variation",0))
                board["scenes"][i] = scene

    def notify(entry, phase, **details):
        state = dict(id=entry["id"], index=entry["index"], phase=phase,
                     manual=bool(entry.get("mediaSource")), **details)
        with LOCK:
            rows = run["steps"][nid].setdefault("scenes", {})
            if rows.get(entry["id"]) != state:
                rows[entry["id"]] = state
                checkpoint(run)

    params = comfyui.Settings.model_validate(data.get("comfy", {}))
    generation = scene_generator.Settings.model_validate(data.get("sceneGenerator", {}))
    populated, timeline, visuals = scene_generator.populate(
        DATA, run["id"], nid, board, inputs, params, generation.style, notify, selected,
        production=generation.production,auto_check=generation.autoCheck)
    write_storyboard(folder, populated, timeline)
    metadata = dict(scenes=len(populated["scenes"]), duration=populated["duration"])
    if generation.production:
        metadata.update(motion=sum("motionAsset" in scene for scene in populated["scenes"]),
                        fallbacks=sum(bool(scene.get("motionFallback")) for scene in populated["scenes"]))
    result = dict(text="", filename="storyboard.json", note="Storyboard z mediami scen", metadata=metadata)
    return result, [(folder/"timeline.json","timeline",metadata)], visuals


def advance(run_id: str):
    with LOCK:
        run = RUNS[run_id]
        if run["status"] == "cancelled":
            return
        event = threading.Event()
        WORKERS[run_id] = event
    context = cancel_event.set(event)
    usage_context = resources.active.set(run.setdefault("resources",resources.ledger(run["workflow"].get("budget"))))
    try:
        workflow = run["workflow"]
        nodes = {n["id"]:n for n in workflow["nodes"]}
        while run["position"] < len(run["order"]):
            nid = run["order"][run["position"]]
            data = nodes[nid]["data"]; kind = data["kind"]
            with LOCK:
                if run["status"]=="cancelled":
                    return
                run["steps"][nid] = {"state":"running"}
                run["status"] = "running"
                checkpoint(run)
            previous = "" if run.get("sceneSource") or kind in {"scene_generator","text_to_video"} else input_text(run, nid)
            received = collect(run, nid) if run["mode"]=="execute" and not run.get("sceneSource") else []
            extra, forwarded = [], []
            parents = [run["steps"][e["source"]] for e in workflow["edges"]
                       if e["target"]==nid and not run.get("sceneSource")]
            if any(p["state"]=="skipped" or p.get("result",{}).get("stop") for p in parents):
                with LOCK:
                    if event.is_set():
                        return
                    run["steps"][nid]={"state":"skipped"}
                    run["position"]+=1
                    checkpoint(run)
                continue
            if kind == "storyboard":
                board = data.get("board")
                if "studio" in data and run["mode"]=="execute":
                    if (data["studio"].get("director") or {}).get("consent") and not run["allow_external_ai"]:
                        raise ValueError("Creative Director wymaga zgody na zewnętrzne AI w tym wykonaniu.")
                    scenes, timeline = animation.script(animation.Studio.model_validate(data["studio"]),
                                                        board,previous,studio_plan)
                elif data.get("illustrate") and run["mode"]=="execute":
                    source = [item for _,item in received if item["filename"]=="storyboard.json"]
                    if len(source)!=1:
                        raise ValueError("Brak zatwierdzonego scenariusza.")
                    original = reel.read_json(reel.local_asset(DATA,source[0]))
                    scenes, timeline = storyboard.build(animation.approved(board,original["scenes"]),"")
                else:
                    scenes, timeline = storyboard.build(board, previous)
                source = ("plan Creative Director (Claude, cache)" if ((data.get("studio") or {}).get("director") or {}).get("consent")
                          else "plan lokalny · JSON" if (data.get("studio") or {}).get("local")
                          else "podział bez modelu AI")
                result = dict(text="\n".join(x["text"] for x in scenes["scenes"]),
                              note=f"{len(scenes['scenes'])} scen · {scenes['duration']:g} s · {source}",
                              metadata=dict(scenes=len(scenes["scenes"]),duration=scenes["duration"]))
                if run["mode"] == "preview":
                    result["note"] = "Symulacja · " + result["note"]
                else:
                    folder = DATA/"runs"/run_id/nid
                    folder.mkdir(parents=True,exist_ok=True)
                    write_storyboard(folder,scenes,timeline)
                    result["filename"] = "storyboard.json"
                    extra.append((folder/"timeline.json","timeline",result["metadata"]))
            elif run["mode"] == "preview":
                result = {"text": data.get("text", "") or previous, "note": f"Symulacja bloku {kind} bez uruchamiania narzędzi."}
            elif kind == "voice":
                result,extra = voice_step(DATA/"runs"/run_id/nid,received,data)
            elif kind == "scene_generator":
                result, extra, forwarded = generate_scenes(run,nid,data,received)
            elif kind in ("brief","file"): result = {"text":data.get("text", "")}
            elif kind == "media":
                source, record = media.find(DATA, data.get("asset"))
                if record["type"] != data.get("assetType"):
                    raise ValueError("Typ zaimportowanego pliku nie zgadza się z portem")
                result = dict(text="", note="Plik lokalny · "+record["name"], metadata=record["metadata"], filename=source.name)
            elif kind == "condition":
                match = data.get("text","") in previous
                result = dict(text=previous,stop=not match,note="Warunek spełniony" if match else "Pominięto gałąź")
            elif kind=="export" and data.get("document") is True:
                folder=DATA/"runs"/run_id/nid
                folder.mkdir(parents=True,exist_ok=True)
                doc=("<!doctype html><html lang=pl><meta charset=utf-8><title>Studio</title>"
                     "<style>body{font:17px/1.6 system-ui;max-width:65ch;margin:auto;padding:2em;"
                     "white-space:pre-wrap;overflow-wrap:anywhere;background:white;color:#192134}</style>"
                     "<h1>"+html.escape(workflow["name"])+"</h1>"+html.escape(previous)+"</html>")
                (folder/"document.html").write_text(doc,encoding="utf-8")
                result=dict(text=previous,filename="document.html")
            elif kind=="edit" and any(t=="video" for t, _ in received):
                clips=[item for t, item in received if t=="video"]
                if not 2<=len(clips)<=8:
                    raise ValueError("Montaż wymaga od 2 do 8 klipów")
                result=montage(run,nid,clips,previous)
            elif kind == "edit":
                result = dict(text="\n".join([x for x in [previous,data.get("text")] if x]))
            elif kind in {"text_to_image","image_to_video","text_to_video"}:
                folder = DATA/"runs"/run_id/nid
                folder.mkdir(parents=True,exist_ok=True)

                def progress(phase, queue_position):
                    with LOCK:
                        step = run["steps"][nid]
                        value = dict(phase=phase, queuePosition=queue_position)
                        if step.get("progress") != value and (step["state"]=="running" or phase.startswith("cancel_")):
                            step["progress"] = value
                            checkpoint(run)

                cli = comfyui.Client()
                if kind!="text_to_image":
                    source, scene_metadata = None, {}
                    if kind=="image_to_video":
                        images = [item for _, item in received if item["type"]=="image"]
                        if len(images)!=1:
                            raise ValueError("Port Image-to-Video musi dostarczyć dokładnie jeden artefakt obrazu")
                        source = images[0]
                        video = image_video.Settings.model_validate(data.get("imageVideo",{}))
                    else:
                        video = video_text_settings(run,nid,data,received)
                        if video.sceneId:
                            scene_metadata["sceneId"] = video.sceneId
                    info = image_video.generate(video,cli,DATA,folder,source,progress)
                    result = dict(text=video.prompt,filename="video.mp4",note="ComfyUI · lokalny klip",
                                  metadata=dict(info,model=video.model,seed=video.seed,**scene_metadata))
                else:
                    settings = comfyui.Settings.model_validate(data.get("comfy", {}))
                    if not settings.prompt:
                        settings = settings.model_copy(update={"prompt":previous.strip()[:4000]})
                    cached = comfyui.generate(settings,cli,folder,DATA/"cache"/"comfyui",progress)
                    result = dict(text=settings.prompt,filename="image.png",note="ComfyUI · lokalny obraz",
                                  metadata=dict(cacheHit=cached,model=settings.model,seed=settings.seed,
                                                streams=[dict(width=settings.width,height=settings.height)]))
            elif kind in {"image","audio"}:
                folder = DATA/"runs"/run_id/nid
                folder.mkdir(parents=True,exist_ok=True)
                caption = (data.get("text") or previous or "Studio")[:60]
                if kind=="image":
                    binary = resolve_tool("ffmpeg")
                    if not binary:
                        raise ValueError("Dodaj FFmpeg do PATH")
                    (folder/"caption.txt").write_text(caption,encoding="utf-8")
                    subprocess_checked([binary,"-v","error","-y","-f","lavfi","-i","color=c=0x172241:s=1280x720",
                        "-vf","drawtext=textfile=caption.txt:expansion=none:fontcolor=white:fontsize=32:x=(w-tw)/2:y=(h-th)/2",
                        "-frames:v","1","image.png"],folder)
                    result=dict(filename="image.png",text=caption,metadata=dict(streams=[dict(width=1280,height=720)]))
                else:
                    film.soundtrack(folder/"sound.wav",film.Film(scenes=1,duration=4,text="Audio",music=True))
                    result=dict(filename="sound.wav",text="Melodia 4 s")
            elif kind == "transcribe":
                binary=resolve_tool("whisper")
                model=Path.home()/".cache"/"whisper"/"base.pt"
                if not binary or not model.is_file():
                    raise ValueError("Wymagany Whisper CLI i lokalny model base.pt")
                if len(received)!=1:
                    raise ValueError("Transkrypcja wymaga jednego źródła")
                recording=artifact_path(received[0][1])
                folder=DATA/"runs"/run_id/nid
                folder.mkdir(parents=True,exist_ok=True)
                device = acceleration.transcribe(binary,recording,model,folder,data.get("device","cpu"),
                                                 runner=subprocess_checked)
                mode = "FP16" if device["fp16"] else "FP32"
                note = f"Whisper · {device['device']} · {mode}" + (" · powrót do CPU" if device["fallback"] else "")
                result=dict(text=(folder/(recording.stem+".txt")).read_text(encoding="utf-8")[:24000],
                            note=note,metadata=device)
                subtitles=folder/(recording.stem+".srt")
                if subtitles.is_file():
                    extra.append((subtitles,"subtitles",None))
                words = folder/(recording.stem+".json")
                if words.is_file():
                    words.replace(folder/"words.json")
                    extra.append((folder/"words.json","json",None))
            elif kind == "approval":
                with LOCK:
                    if run["status"]=="cancelled": return
                    following = [nodes[e["target"]]["data"] for e in workflow["edges"] if e["source"]==nid]
                    review = [dict(kind=d["kind"],label=d.get("label") or d["kind"],
                                   text=d.get("text",""),engine=d.get("engine") or d.get("provider"))
                              for d in following]
                    run["steps"][nid] = {"state":"waiting", "review":review,
                                         "result":{"text":previous, "note":"Wymagana akceptacja",
                                                   "artifacts":[item for _, item in received]}}
                    run["status"] = "waiting"; run["waiting_node"] = nid; checkpoint(run)
                return
            elif kind == "agent":
                provider = data.get("provider", "manual")
                instruction = data.get("text","")
                prompt = (instruction + "\n\nContext:\n" + previous)[:24000]
                if provider!="manual" and (not previous or instruction.strip()==previous.strip()):
                    prompt = instruction or previous
                folder=DATA / "runs" / run_id / nid; folder.mkdir(parents=True,exist_ok=True)
                if nid in run.get("agentAnswers",{}):
                    result = run["agentAnswers"][nid].copy()
                    resources.hit("agent")
                else:
                    if provider != "manual" and not run["allow_external_ai"]:
                        raise RuntimeError("External AI not authorized; use manual or explicitly enable it before running")
                    result = run_agent(provider,prompt,folder)
                    if provider!="manual":
                        with LOCK:
                            run.setdefault("agentAnswers",{})[nid] = result.copy()
                            checkpoint(run)
            elif kind == "video":
                folder=DATA / "runs" / run_id / nid; folder.mkdir(parents=True,exist_ok=True)
                with resources.measure("renderSeconds"):
                    result = render_video(data,previous,folder,run_id,nid)
            elif kind == "reel":
                folder = DATA / "runs" / run_id / nid
                folder.mkdir(parents=True, exist_ok=True)
                settings = reel.Settings.model_validate(data.get("reel", {}))
                source = run.get("sceneSource")
                if source and source.get("render"):
                    selection = SceneRender.model_validate(source["render"])
                    received = scene_render_inputs(source["run"], nid, selection.mediaRun)
                    with resources.measure("renderSeconds"):
                        metadata, extra = reel.render(selection.settings,received,DATA,folder,
                                                      selected=(selection.index,selection.scene))
                else:
                    with resources.measure("renderSeconds"):
                        metadata, extra = reel.render(settings, received, DATA, folder)
                fallback_count = metadata.get("rendererFallbacks", 0)
                fallback = f" · zastąpiono renderer w {fallback_count} scenach" if fallback_count else ""
                engines = metadata.get("sceneRenderers", [])
                names = {"classic":"HyperFrames","hyperframes-2":"HyperFrames","remotion":"Remotion",
                         "blender":"Blender","ffmpeg":"FFmpeg"}
                label = " + ".join(dict.fromkeys(names[engine] for engine in engines)) or "HyperFrames"
                counts = metadata.get("qualityReport",{}).get("counts",{})
                warnings = counts.get("warning",0)+counts.get("error",0)
                qc = f" · kontrola jakości: {warnings} uwag" if counts else ""
                result = dict(text="", filename="video.mp4", metadata=metadata,
                              note=f"{label} · {metadata['scenes']} scen · {metadata['cacheHits']} z cache{fallback}{qc}")
            else: result = {"text":previous,"note":"Zebrano tekst"}
            if run["mode"] == "execute":
                folder = DATA / "runs" / run_id / nid
                folder.mkdir(parents=True, exist_ok=True)
                filename = result.get("filename", "video.mp4" if "artifact" in result else "result.txt")
                path = (DATA/"media" if kind=="media" else folder) / filename
                if filename == "result.txt":
                    path.write_text(result["text"], encoding="utf-8")
                result.update(filename=filename, size=path.stat().st_size, created=path.stat().st_mtime,
                              url=f"/api/runs/{run_id}/artifacts/{nid}")
                own = [(path,None,result.get("metadata")),*extra]
                result["artifacts"] = [artifacts.describe(DATA,p,run_id,nid,meta,kind=t) for p,t,meta in own] + forwarded
                if ports.outputs(data) == ["any"]:
                    result["artifacts"] += [item for _, item in received if item["type"]!="text"]
            with LOCK:
                if run["status"]=="cancelled": return
                run["steps"][nid].update(state="done",input=previous,result=result)
                run.get("agentAnswers",{}).pop(nid,None)
                run["position"] += 1
                checkpoint(run)
        with LOCK:
            if run["status"]!="cancelled":
                run.update(status="done",finished=time.time())
                checkpoint(run)
    except Exception as e:
        with LOCK:
            if run["status"]=="cancelled": return
            run["status"] = "failed"; run["error"] = str(e)[:2500]
            if run["position"] < len(run["order"]):
                step = run["steps"].setdefault(run["order"][run["position"]],{})
                step.update(state="failed",error=run["error"])
                if isinstance(e,reel_quality.SceneIssue):
                    step["qualityReport"] = e.quality_report

            checkpoint(run)
    finally:
        resources.active.reset(usage_context)
        cancel_event.reset(context)
        with LOCK:
            if WORKERS.get(run_id) is event:
                del WORKERS[run_id]

@app.post("/api/runs",status_code=202)
def start_run(request: RunRequest):
    try: order = validate(request.workflow)
    except ValueError as e: raise HTTPException(422,str(e)) from e
    i = uuid.uuid4().hex
    run = {"id":i,"mode":request.mode,"status":"queued","workflow":request.workflow.model_dump(),"order":order,"position":0,"allow_external_ai":request.allow_external_ai,"steps":{},"started":time.time()}
    return enqueue_run(run)


def enqueue_run(run):
    with LOCK:
        workflow = run["workflow"]
        if (run["mode"]=="execute" and not run.get("sceneSource") and
                any(n["data"]["kind"]=="scene_generator" and n["data"].get("sceneGenerator",{}).get("autoCheck")
                    for n in workflow["nodes"])):
            # A second tab or a delayed submit must not start a parallel production.
            for existing in RUNS.values():
                if (existing["status"] in {"queued","running"} and existing["mode"]=="execute"
                        and not existing.get("sceneSource") and existing["order"]==run["order"]
                        and all(existing["workflow"].get(k)==workflow.get(k) for k in ("name","nodes","edges","budget"))):
                    return {"id":existing["id"]}
        if sum(r["status"] in {"queued","running","waiting"} for r in RUNS.values()) >= 8: raise HTTPException(429,"Too many active runs")
        RUNS[run["id"]] = run
        checkpoint(run)
    threading.Thread(target=advance,args=(run["id"],),daemon=True).start()
    return {"id":run["id"]}


@app.post("/api/runs/{run_id}/scenes/{node_id}/regenerate",status_code=202)
def regenerate_scenes(run_id: str, node_id: str, request: RegenerateScenes):
    with LOCK:
        source = RUNS.get(run_id)
        if not source or node_id not in source["steps"]:
            raise HTTPException(404,"Brak generatora scen w tym wykonaniu")
        step = source["steps"][node_id]
        if source["status"] in {"running","waiting","queued"} or step["state"]!="done" or not step.get("scenes"):
            raise HTTPException(409,"Zakończ generowanie storyboardu przed ponowną próbą")
        ids = set(request.scenes)
        if len(ids)!=len(request.scenes) or any(
                sid not in step["scenes"] or step["scenes"][sid]["manual"] for sid in ids):
            raise HTTPException(422,"Wybierz unikalne sceny wygenerowane przez ComfyUI")
        if request.edited and (len(ids)!=1 or request.edited.mediaSource or
                               request.edited.id and request.edited.id not in ids):
            raise HTTPException(422,"Edycja regeneracji dotyczy jednej sceny generowanej")
        run = dict(id=uuid.uuid4().hex, mode="execute", status="queued", workflow=source["workflow"],
                   order=[node_id], position=0, allow_external_ai=False, steps={}, started=time.time(),
                   sceneSource=dict(run=run_id, scenes=request.scenes,
                                    edited=request.edited.model_dump() if request.edited else None))
        return enqueue_run(run)


def scene_render_inputs(run_id, node_id, media_run):
    with LOCK:
        original = RUNS[run_id]
        inputs = collect(original,node_id)
        if not media_run:
            return inputs
        latest = RUNS.get(media_run)
        if not latest or latest["status"]!="done" or not latest.get("sceneSource") or len(latest["order"])!=1:
            raise ValueError("Brak ukończonej regeneracji scen")
        generator = latest["order"][0]
        if not any(item["node"]==generator and item["filename"] in ("storyboard.json","timeline.json") for _,item in inputs):
            raise ValueError("Regeneracja nie należy do storyboardu tej rolki")
        records = artifacts.of_step(DATA,media_run,generator,latest["steps"][generator])
        inputs = [(port,item) for port,item in inputs if item["node"]!=generator]
        known = {(item["node"],item["id"]) for _,item in inputs}
        return inputs + [(item["type"],item) for item in records
                         if item["type"] in ("json","timeline","image","video") and (item["node"],item["id"]) not in known]


@app.post("/api/runs/{run_id}/scenes/{node_id}/render",status_code=202)
def render_scene(run_id: str, node_id: str, request: SceneRender):
    with LOCK:
        source = RUNS.get(run_id)
        if not source or not any(node["id"]==node_id and node["data"]["kind"]=="reel"
                                 for node in source["workflow"]["nodes"]):
            raise HTTPException(404,"Brak bloku Produkcja rolki w wykonaniu źródłowym")
        if source["status"] not in ("done","failed") or source["mode"]!="execute" or source.get("sceneSource"):
            raise HTTPException(409,"Zakończ lokalne wykonanie źródłowe")
        try:
            received = scene_render_inputs(run_id,node_id,request.mediaRun)
        except (KeyError,ValueError) as exc:
            raise HTTPException(409,"Brak przygotowanych wejść sceny") from exc
        if not any(item["filename"] in ("timeline.json","storyboard.json") for _,item in received):
            raise HTTPException(409,"Brak storyboardu w wykonaniu źródłowym")
        run = dict(id=uuid.uuid4().hex,mode="execute",status="queued",workflow=source["workflow"],
                   order=[node_id],position=0,allow_external_ai=False,steps={},started=time.time(),
                   sceneSource=dict(run=run_id,render=request.model_dump()))
        return enqueue_run(run)

@app.get("/api/runs/{run_id}")
def get_run(run_id: str):
    with LOCK:
        if run_id not in RUNS: raise HTTPException(404,"Run not found")
        return public_run(RUNS[run_id])

@app.post("/api/runs/{run_id}/cancel")
def cancel(run_id: str):
    with LOCK:
        run=RUNS.get(run_id)
        if not run or run["status"] not in ("waiting","running","queued"):
            raise HTTPException(409,"Brak aktywnego wykonania")
        run.update(status="cancelled",finished=time.time())
        if run_id in WORKERS:
            WORKERS[run_id].set()
        for step in run["steps"].values():
            if step["state"] in ("running","waiting"):
                step["state"]="cancelled"
        checkpoint(run)
        return public_run(run)


@app.post("/api/runs/{run_id}/retry")
def retry(run_id: str):
    with LOCK:
        run=RUNS.get(run_id)
        if not run or run["status"]!="failed" or run["position"]>=len(run["order"]):
            raise HTTPException(409,"Nie można wznowić")
        remaining = set(run["order"][run["position"]:])-run.get("agentAnswers",{}).keys()
        if any(n["id"] in remaining and n["data"]["kind"]=="agent" and n["data"].get("provider","manual")!="manual"
               for n in run["workflow"]["nodes"]):
            raise HTTPException(409,"Agent zewnętrzny wymaga nowego uruchomienia i zgody")
        if sum(r["status"] in {"queued","running","waiting"} for r in RUNS.values()) >= 8:
            raise HTTPException(429,"Limit aktywnych wykonań")
        run.pop("error",None)
        run.update(status="queued",allow_external_ai=False)
        checkpoint(run)
    threading.Thread(target=advance,args=(run_id,),daemon=True).start()
    return {"status":"queued"}


@app.post("/api/runs/{run_id}/decision")
def decide(run_id: str, decision: Decision):
    with LOCK:
        run = RUNS.get(run_id)
        if not run: raise HTTPException(404,"Run not found")
        if run["status"] != "waiting": raise HTTPException(409,"Run is not waiting")
        if not decision.approve:
            run["steps"][run.pop("waiting_node")]["state"]="rejected"
            run.update(status="rejected",finished=time.time())
            checkpoint(run)
            return {"status":"rejected"}
        gate=run["steps"][run["waiting_node"]]
        takes = [item for item in gate["result"].get("artifacts",[]) if item["type"]=="audio"
                 and item.get("metadata",{}).get("sceneId")]
        if takes:
            from backend.word_captions import require_complete
            approved = []
            try:
                for take in takes:
                    meta = take["metadata"]
                    check = meta.get("speechCheck",{})
                    if check.get("adapter")=="whisperx":
                        check = forced_alignment.correct(check,reel.local_asset(DATA,take),meta["duration"],
                                                         decision.corrections.get(take["id"],[]))
                    require_complete(check)
                    approved.append((meta,check))
            except ValueError as exc:
                raise HTTPException(422,str(exc)) from exc
            if {item["id"] for item in takes}!=set(decision.auditioned):
                raise HTTPException(422,"Odsłuchaj i zatwierdź wszystkie nagrania przed renderem.")
            for meta,check in approved:
                meta["speechCheck"] = check
        run.pop("waiting_node")
        gate["state"]="done"
        gate["result"]["note"]="Zatwierdzono"
        run["position"] += 1; run["status"] = "queued"; checkpoint(run)
    threading.Thread(target=advance,args=(run_id,),daemon=True).start()
    return {"status":"queued"}

@app.get("/api/runs/{run_id}/artifacts/{node_id}")
def artifact(run_id: str, node_id: str, artifact: str | None = None):
    if not ID.fullmatch(run_id) or not ID.fullmatch(node_id): raise HTTPException(404)
    with LOCK:
        run = RUNS.get(run_id)
        if not run:
            raise HTTPException(404)
        step = run["steps"].get(node_id,{})
        if step.get("state")=="done":
            path = registered(run,node_id,artifact)
        else:
            item = next((scene["artifact"] for scene in step.get("scenes",{}).values()
                         if scene.get("artifact",{}).get("id")==artifact and artifact), None)
            if not item:
                raise HTTPException(404)
            path = artifact_path(item)
    return local_file(path, path.name)


def local_file(path, name):
    return FileResponse(path, filename=name, media_type=artifacts.FORMATS[path.suffix[1:]][1], content_disposition_type="inline",
                        headers={"X-Content-Type-Options":"nosniff",
                                 "Content-Security-Policy":"sandbox; default-src 'none'; style-src 'unsafe-inline'"})


def artifact_path(item):
    try:
        return artifacts.locate(DATA, item)
    except FileNotFoundError as exc:
        raise HTTPException(404, "Brak pliku na dysku") from exc


def registered(run, nid, artifact_id=None):
    for item in artifacts.of_step(DATA, run["id"], nid, run["steps"][nid]):
        if artifact_id in (None, item["id"]):
            return artifact_path(item)
    raise HTTPException(404, "Brak pliku na dysku")


@app.post("/api/media", status_code=201)
async def import_media(request: Request):
    """Receive one local file as a raw body. Nothing is read from a client-supplied path."""
    name = unquote(request.headers.get("x-filename", ""))
    try:
        limit = media.LIMITS[artifacts.FORMATS[media.extension(name)][0]]
    except ValueError as exc:
        raise HTTPException(415, str(exc)) from exc
    too_large = HTTPException(413, f"Plik przekracza limit {limit // media.MB} MB")
    if request.headers.get("content-length", "0").isdigit() and int(request.headers.get("content-length", "0")) > limit:
        raise too_large
    (DATA/"media").mkdir(exist_ok=True)
    temporary = DATA/"media"/(uuid.uuid4().hex+".part")
    try:
        size = 0
        with temporary.open("wb") as out:
            async for chunk in request.stream():
                size += len(chunk)
                if size > limit:
                    raise too_large
                out.write(chunk)
        return await run_in_threadpool(media.store, DATA, temporary, name)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    finally:
        temporary.unlink(missing_ok=True)


@app.get("/api/media/{asset}")
def media_file(asset: str):
    try:
        path, record = media.find(DATA, asset)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc
    return local_file(path, record["name"])


def safe_config(w):
    keys = {"kind","label","text","provider","duration","format","animation","fps","resolution",
            "style","transition","subtitles","music","effects","document","voice","scenes","engine","asset","assetType","device"}
    nodes = [{"id":n["id"], "position":{k:v for k,v in n.get("position",{}).items()
                                      if k in ("x","y") and isinstance(v,(float,int))},
              "data":{**{k:v for k,v in n["data"].items() if k in keys and isinstance(v,(str,int,bool))},
                      **({"board":[scene.model_dump(exclude_defaults=True) for scene in storyboard.scenes_of(n["data"]["board"])]}
                         if n["data"]["kind"]=="storyboard" and n["data"].get("board") else {}),
                      **({"studio":animation.Studio.model_validate(n["data"]["studio"]).model_dump()}
                         if n["data"]["kind"]=="storyboard" and "studio" in n["data"] else {}),
                      **({"illustrate":True} if n["data"]["kind"]=="storyboard" and n["data"].get("illustrate") else {}),
                      **({"voice":animation.Voice.model_validate(n["data"].get("voice",{})).model_dump()}
                         if n["data"]["kind"]=="voice" else {}),
                      **({"reel":reel.Settings.model_validate(n["data"].get("reel",{})).model_dump()}
                         if n["data"]["kind"]=="reel" else {}),
                      **({"comfy":comfyui.Settings.model_validate(n["data"].get("comfy",{})).model_dump()}
                         if n["data"]["kind"] in {"text_to_image","scene_generator"} else {}),
                      **({"sceneGenerator":scene_generator.Settings.model_validate(n["data"].get("sceneGenerator",{})).model_dump()}
                         if n["data"]["kind"]=="scene_generator" else {}),
                      **({"imageVideo":image_video.Settings.model_validate(n["data"].get("imageVideo",{})).model_dump()}
                         if n["data"]["kind"]=="image_to_video" else {}),
                      **({"textVideo":image_video.TextSettings.model_validate(n["data"].get("textVideo",{})).model_dump()}
                         if n["data"]["kind"]=="text_to_video" else {})}}
             for n in w["nodes"]]
    return {"name":w["name"],"resourceId":w.get("resourceId"),"nodes":nodes,"edges":[
        {k:e[k] for k in ("source","target","sourceHandle","targetHandle") if e.get(k)} for e in w["edges"]]}


SENSITIVE = re.compile(r"(?i)api[ _-]?key|password|hasło|bearer |secret|token|private key|sk-[a-z0-9_-]{10,}|gh[pousr]_|github_pat_|AIza[\w-]{25,}|://[^/ ]+:[^/ ]+@")


@app.get("/api/archive")
def archive(run_id: str | None = None, project: bool = False):
    with LOCK:
        runs = [json.loads(json.dumps(r)) for r in RUNS.values()
                if r["mode"]=="execute" and (run_id is None or r["id"]==run_id)]
    if not runs:
        raise HTTPException(404, "Brak wykonań")
    with tempfile.NamedTemporaryFile(dir=DATA, delete=False) as tmp:
        target = Path(tmp.name)
    try:
        with zipfile.ZipFile(target,"w",allowZip64=True) as z:
            for run in runs:
                prefix = run["id"] + "/"
                project_data = safe_config(run["workflow"])
                config = json.dumps(project_data, ensure_ascii=False)
                if SENSITIVE.search(config):
                    raise HTTPException(409,"Eksport zablokowany. Sprawdź dane poufne w projekcie.")
                if project:
                    budget = resources.Budget.model_validate(run["workflow"].get("budget") or {})
                    if limits := budget.model_dump(exclude_none=True):
                        project_data["budget"] = limits
                        config = json.dumps(project_data,ensure_ascii=False)
                    z.writestr(prefix+"workflow.json",config)
                for nid, step in run["steps"].items():
                    result = step.get("result",{})
                    if SENSITIVE.search(result.get("text","")):
                        raise HTTPException(409,"Eksport zablokowany. Sprawdź treść rezultatu.")
                    if result.get("filename"):
                        path = registered(run,nid)
                        for item in artifacts.of_step(DATA,run["id"],nid,step):
                            if item["node"]!=nid:
                                continue
                            part = artifact_path(item)
                            if part.suffix in {".txt",".html",".json",".srt"} and SENSITIVE.search(part.read_text(encoding="utf-8")):
                                raise HTTPException(409,"Sprawdź dane poufne")
                            z.write(part,prefix+nid+"/"+part.name)
                        if project and result.get("source")=="index.html":
                            source=path.with_name("index.html")
                            if source.resolve()!=source or SENSITIVE.search(source.read_text(encoding="utf-8")):
                                raise HTTPException(409,"Nie można wyeksportować źródła")
                            z.write(source,prefix+nid+"/index.html")
                            audio=path.with_name("sound.wav")
                            if result.get("sound") and audio.is_file() and audio.resolve()==audio:
                                z.write(audio,prefix+nid+"/sound.wav")
        return FileResponse(target,filename="studio.zip",media_type="application/zip",
                            background=BackgroundTask(target.unlink))
    except Exception:
        target.unlink(missing_ok=True)
        raise


DIST = ROOT / "frontend" / "dist"
if DIST.is_dir():
    app.mount("/",StaticFiles(directory=DIST,html=True),name="frontend")
