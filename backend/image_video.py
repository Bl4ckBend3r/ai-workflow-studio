"""Fixed, local ComfyUI video workflows for Wan 2.2 and LTX-Video."""
import hashlib
import json
import math
import shutil
import tempfile
import uuid
from fractions import Fraction
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from backend import comfyui, media, model_manager, reel, storyboard
from backend.processes import check_cancelled, run_command
from backend.tool_resolver import resolve_tool

VIDEO_LIMIT = 128 * media.MB
OUTPUT = "save"
PRESETS = {
    "low": dict(width=512,height=320,fps=16,duration=2),
    "standard": dict(width=640,height=384,fps=20,duration=3),
}
LOADERS = {
    "diffusion_models": ("UNETLoader","unet_name"),
    "checkpoints": ("CheckpointLoaderSimple","ckpt_name"),
    "vae": ("VAELoader","vae_name"),
    "text_encoders": ("CLIPLoader","clip_name"),
}
SAMPLERS = {"wan22-5b":"uni_pc","ltxv-2b":"euler"}


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, strict=True)

    model: Literal["wan22-5b","ltxv-2b"] | None = None
    preset: Literal["low","standard"] = "low"
    prompt: str = Field(default="", max_length=4000)
    negative: str = Field(default="", max_length=4000)
    seed: int = Field(default=0, ge=0, le=2**53-1)
    width: int | None = Field(default=None, ge=256, le=1024, multiple_of=32)
    height: int | None = Field(default=None, ge=256, le=1024, multiple_of=32)
    fps: int | None = Field(default=None, ge=8, le=30)
    duration: float | None = Field(default=None, ge=1, le=5, allow_inf_nan=False)
    steps: int | None = Field(default=None, ge=1, le=40)
    cfg: float | None = Field(default=None, ge=1, le=12, allow_inf_nan=False)
    strength: float | None = Field(default=None, ge=0, le=1, allow_inf_nan=False)

    @model_validator(mode="after")
    def supported_parameters(self):
        if self.model=="wan22-5b" and self.strength is not None:
            raise ValueError("Siła obrazu jest dostępna tylko dla LTX-Video")
        return self

    def geometry(self):
        width, height, fps, seconds = (
            getattr(self,key) or PRESETS[self.preset][key] for key in ("width","height","fps","duration"))
        stride = 8 if self.model=="ltxv-2b" else 4
        # Both latent encoders require length = stride * n + 1.
        frames = max(stride+1, 1 + stride * math.floor((seconds*fps-1)/stride + 0.5))
        return width, height, fps, frames

    def estimated_gib(self, model):
        width, height, _, frames = self.geometry()
        volume = width * height * frames / (512 * 320 * 33)
        return math.ceil(model.vram_gib + 2.5 * max(volume-1, 0))


class TextSettings(Settings):
    strength: None = None
    sceneId: str | None = Field(default=None, pattern=storyboard.SCENE_ID)

    def for_scene(self, board):
        scenes = storyboard.scenes_of(board["scenes"])
        if self.sceneId is None and len(scenes)>1:
            raise ValueError("Wybierz ID sceny ze storyboardu")
        for index, scene in enumerate(scenes, 1):
            sid = scene.id or f"scene-{index:02}"
            if self.sceneId is not None and self.sceneId!=sid:
                continue
            duration = self.duration if self.duration is not None else scene.duration
            if not 1<=duration<=5:
                raise ValueError("Ustaw czas klipu od 1 do 5 s dla wybranej sceny")
            return self.model_copy(update={
                "sceneId":sid, "duration":duration,
                "prompt":self.prompt or scene.visualPrompt.strip() or scene.text.strip(),
            })
        raise ValueError(f"Brak sceny {self.sceneId} w storyboardzie")


def build(settings, files, source, prefix):
    """Only Studio-owned native ComfyUI nodes. Prompts are text inputs."""
    def node(kind, **inputs):
        return dict(class_type=kind,inputs=inputs)

    wan = settings.model=="wan22-5b"
    width, height, fps, frames = settings.geometry()
    steps = settings.steps or (20 if wan else 30)
    cfg = settings.cfg or (5 if wan else 3)
    geometry = dict(width=width,height=height,length=frames,batch_size=1)
    graph = {
        "clip":node("CLIPLoader",clip_name=files["text_encoders"],type="wan" if wan else "ltxv",device="default"),
        "pos":node("CLIPTextEncode",clip=["clip",0],text=settings.prompt),
        "neg":node("CLIPTextEncode",clip=["clip",0],text=settings.negative),
    }
    if source is not None:
        graph.update(image=node("LoadImage",image=source),
                     first=node("ImageFromBatch",image=["image",0],batch_index=0,length=1))
    if wan:
        vae = ["vae",0]
        start = {"start_image":["first",0]} if source is not None else {}
        graph.update(
            model=node("UNETLoader",unet_name=files["diffusion_models"],weight_dtype="default"),
            vae=node("VAELoader",vae_name=files["vae"]),
            latent=node("Wan22ImageToVideoLatent",vae=vae,**start,**geometry),
            shift=node("ModelSamplingSD3",model=["model",0],shift=8),
            sample=node("KSampler",model=["shift",0],positive=["pos",0],negative=["neg",0],
                        latent_image=["latent",0],sampler_name=SAMPLERS[settings.model],scheduler="simple",
                        seed=settings.seed,steps=steps,cfg=cfg,denoise=1.0),
        )
    else:
        vae = ["model",2]
        if source is None:
            graph["latent"] = node("EmptyLTXVLatentVideo",**geometry)
            positive, negative, latent = ["pos",0], ["neg",0], ["latent",0]
        else:
            graph["latent"] = node("LTXVImgToVideo",positive=["pos",0],negative=["neg",0],vae=vae,image=["first",0],
                                   strength=settings.strength if settings.strength is not None else 0.15,
                                   **geometry)
            positive, negative, latent = ["latent",0], ["latent",1], ["latent",2]
        graph.update(
            model=node("CheckpointLoaderSimple",ckpt_name=files["checkpoints"]),
            condition=node("LTXVConditioning",positive=positive,negative=negative,frame_rate=fps),
            schedule=node("LTXVScheduler",steps=steps,max_shift=2.05,base_shift=0.95,
                          stretch=True,terminal=0.1,latent=latent),
            sampler=node("KSamplerSelect",sampler_name=SAMPLERS[settings.model]),
            sample=node("SamplerCustom",model=["model",0],positive=["condition",0],negative=["condition",1],
                        latent_image=latent,sampler=["sampler",0],sigmas=["schedule",0],
                        add_noise=True,noise_seed=settings.seed,cfg=cfg),
        )
    graph["decode"] = node("VAEDecode",samples=["sample",0],vae=vae)
    graph[OUTPUT] = node("SaveWEBM",images=["decode",0],filename_prefix=prefix,codec="vp9",fps=fps,crf=18)
    return graph


def check_server(client, model, settings, files, graph):
    estimated = settings.estimated_gib(model)
    free = model_manager.available_vram({"devices":client.devices()})
    if free is None:
        raise ValueError(f"ComfyUI nie zgłasza wolnego VRAM GPU. Szacunek dla ustawień: {estimated} GiB")
    if free < estimated * model_manager.GIB:
        raise ValueError(f"Wolny VRAM: {free/model_manager.GIB:.1f} GiB. Szacunek: {estimated} GiB. Zmniejsz rozdzielczość, FPS lub czas.")
    resolved = {}
    for folder, filename in files.items():
        check_cancelled()
        options = client.choices(*LOADERS[folder])
        matches = [name for name in options if model_manager.basename(name)==model_manager.basename(filename)]
        if len(matches) != 1:
            issue = "Brak" if not matches else "Znaleziono kilka kopii"
            raise ValueError(f"{issue}: {folder}/{filename} w lokalnym ComfyUI")
        resolved[folder] = comfyui.Settings.validate_model(matches[0])

    sampler_node = "KSampler" if settings.model=="wan22-5b" else "KSamplerSelect"
    if SAMPLERS[settings.model] not in client.choices(sampler_node,"sampler_name"):
        raise ValueError(f"ComfyUI nie udostępnia samplera {SAMPLERS[settings.model]}")
    checked = {sampler_node, *(LOADERS[folder][0] for folder in files)}
    for kind in sorted({node["class_type"] for node in graph.values()} - checked):
        check_cancelled()
        if not client.json("GET",f"/object_info/{kind}").get(kind):
            raise ValueError(f"ComfyUI nie udostępnia wymaganego bloku {kind}")
    return resolved


def inspect_video(path, settings):
    info = media.probe(path,"mp4")
    stream = info["streams"][0]
    width, height, fps, frames = settings.geometry()
    try:
        actual_fps = Fraction(stream["r_frame_rate"])
        duration = reel.length_of(info,"video")
    except (ValueError, KeyError, ZeroDivisionError) as exc:
        raise ValueError("FFprobe nie potwierdził czasu ani FPS klipu") from exc
    if ((stream["width"],stream["height"],stream.get("codec_name"))!=(width,height,"h264")
            or actual_fps != fps or abs(duration-frames/fps) > 0.01):
        raise ValueError("Przekodowany MP4 ma nieoczekiwany kodek, rozdzielczość, FPS lub czas")
    return info


def generate(settings, client, root, folder, item, progress):
    task = "text_to_video" if item is None else "image_to_video"
    label = "Text-to-Video" if item is None else "Image-to-Video"
    if not settings.model or not settings.prompt:
        raise ValueError(f"{label} wymaga promptu i wybranego modelu")
    model = model_manager.VIDEO_MODELS[settings.model]
    if task not in model.video_tasks:
        raise ValueError(f"Wybrany model nie obsługuje {label}")
    ffmpeg = resolve_tool("ffmpeg")
    if not ffmpeg or not resolve_tool("ffprobe"):
        raise ValueError(f"{label} wymaga lokalnych FFmpeg i FFprobe")
    image = reel.local_asset(root,item) if item is not None else None
    image_key = None
    image_bytes = None
    if image is not None:
        with image.open("rb") as file:
            image_bytes = file.read(comfyui.PNG_LIMIT+1)
        if not 0 < len(image_bytes) <= comfyui.PNG_LIMIT:
            raise ValueError("Obraz dla ComfyUI musi mieć do 32 MiB")
        image_key = hashlib.sha256(image_bytes).hexdigest()
    files = dict(((model.folder,model.filename),*model.dependencies))
    template = build(settings,files,"input" if image is not None else None,"output")
    identity = [client.origin, "mp4-h264-v1", template, image_key]
    key = hashlib.sha256(json.dumps(identity,sort_keys=True).encode()).hexdigest()
    cache = root/"cache"/("comfyui-i2v" if image is not None else "comfyui-t2v")
    cache.mkdir(parents=True,exist_ok=True)
    target, output = cache/(key+".mp4"), folder/"video.mp4"
    lock = comfyui.CACHE_LOCKS[int(key[:2],16)%len(comfyui.CACHE_LOCKS)]
    with comfyui.generation_lock(lock,progress,"cache_wait"):
        if target.is_file() and target.resolve()==target and target.stat().st_size <= VIDEO_LIMIT:
            try:
                info = inspect_video(target,settings)
            except ValueError:
                pass
            else:
                shutil.copyfile(target,output)
                return dict(info,cacheHit=True)
        with comfyui.generation_lock(comfyui.GPU_LOCK,progress,"gpu_wait"):
            progress("checking",None)
            files = check_server(client,model,settings,files,template)
            check_cancelled()
            filename = None
            if image is not None:
                progress("upload",None)
                filename = client.upload_image(image_bytes,image.suffix[1:])
            job_id = uuid.uuid4()
            prefix = "studio_video_"+job_id.hex
            graph = build(settings,files,filename,prefix)
            with client.job(graph,str(job_id),progress,timeout=1800) as result:
                progress("download",None)
                raw = client.output_file(result,prefix,OUTPUT,"webm",VIDEO_LIMIT,timeout=60)
                check_cancelled()
        if not raw.startswith(b"\x1a\x45\xdf\xa3"):
            raise ValueError("ComfyUI zwróciło nieprawidłowy WebM")
        progress("encoding",None)
        source = folder/"comfy.webm"
        source.write_bytes(raw)
        try:
            run_command([ffmpeg,"-nostdin","-v","error","-y","-protocol_whitelist","file","-f","matroska",
                         "-i",source.name,"-map","0:v:0","-an","-map_metadata","-1","-map_chapters","-1",
                         "-c:v","libx264","-pix_fmt","yuv420p","-movflags","+faststart",output.name],
                        folder,timeout=180)
            info = inspect_video(output,settings)
            check_cancelled()
            with tempfile.NamedTemporaryFile(dir=cache,delete=False) as handle:
                temporary = Path(handle.name)
            try:
                shutil.copyfile(output,temporary)
                temporary.replace(target)
            finally:
                temporary.unlink(missing_ok=True)
        finally:
            source.unlink(missing_ok=True)
        return dict(info,cacheHit=False)
