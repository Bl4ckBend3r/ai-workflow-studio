"""Static model references and read-only inventory for the local ComfyUI adapter."""
from dataclasses import dataclass

from backend.comfyui import ComfyError

GIB = 2**30
FOLDERS = ("checkpoints", "diffusion_models", "vae", "text_encoders", "loras", "clip_vision")
WAN_COMMON = (
    ("vae", "wan_2.1_vae.safetensors"),
    ("text_encoders", "umt5_xxl_fp8_e4m3fn_scaled.safetensors"),
)


@dataclass(frozen=True)
class Model:
    name: str
    task: str
    folder: str
    filename: str
    source: str
    license: str
    vram_gib: int
    workflow: str
    workflow_url: str
    profile: dict | None = None
    dependencies: tuple[tuple[str,str], ...] = ()
    video_template: str | None = None
    video_tasks: tuple[str,...] = ()


# VRAM figures are planning estimates for the listed profile, not hard minimums.
REGISTRY = (
    Model("SDXL Base 1.0", "text_to_image", "checkpoints", "sd_xl_base_1.0.safetensors",
          "https://huggingface.co/stabilityai/stable-diffusion-xl-base-1.0", "CreativeML Open RAIL++-M",
          10, "Studio · Text-to-Image", "",
          {"width":1024,"height":1024,"steps":25,"cfg":7,"sampler":"euler"}),
    Model("SDXL Turbo FP16", "text_to_image", "checkpoints", "sd_xl_turbo_1.0_fp16.safetensors",
          "https://huggingface.co/stabilityai/sdxl-turbo", "SAI Non-Commercial Research Community License",
          8, "Studio · Text-to-Image", "",
          {"width":512,"height":512,"steps":4,"cfg":1,"sampler":"euler"}),
    Model("Wan 2.1 T2V 1.3B FP16", "text_to_video", "diffusion_models", "wan2.1_t2v_1.3B_fp16.safetensors",
          "https://huggingface.co/Wan-AI/Wan2.1-T2V-1.3B", "Apache-2.0",
          12, "ComfyUI · Wan 2.1 Text-to-Video", "https://comfyanonymous.github.io/ComfyUI_examples/wan/#text-to-video",
          dependencies=WAN_COMMON),
    Model("Wan 2.1 I2V 14B 480p FP16", "image_to_video", "diffusion_models", "wan2.1_i2v_480p_14B_fp16.safetensors",
          "https://huggingface.co/Wan-AI/Wan2.1-I2V-14B-480P", "Apache-2.0",
          36, "ComfyUI · Wan 2.1 Image-to-Video", "https://comfyanonymous.github.io/ComfyUI_examples/wan/#image-to-video",
          dependencies=(*WAN_COMMON, ("clip_vision","clip_vision_h.safetensors"))),
    Model("Wan 2.2 TI2V 5B FP16", "image_to_video", "diffusion_models", "wan2.2_ti2v_5B_fp16.safetensors",
          "https://huggingface.co/Wan-AI/Wan2.2-TI2V-5B", "Apache-2.0",
          10, "Studio · Image-to-Video i Text-to-Video", "https://docs.comfy.org/tutorials/video/wan/wan2_2",
          dependencies=(("vae","wan2.2_vae.safetensors"),WAN_COMMON[1]), video_template="wan22-5b",
          video_tasks=("image_to_video","text_to_video")),
    Model("LTX-Video 2B 0.9.5", "image_to_video", "checkpoints", "ltx-video-2b-v0.9.5.safetensors",
          "https://huggingface.co/Lightricks/LTX-Video", "Open RAIL-M",
          8, "Studio · Image-to-Video i Text-to-Video", "https://docs.comfy.org/tutorials/video/ltxv",
          dependencies=(("text_encoders","t5xxl_fp16.safetensors"),), video_template="ltxv-2b",
          video_tasks=("image_to_video","text_to_video")),
)
VIDEO_MODELS = {model.video_template:model for model in REGISTRY if model.video_template}


def basename(name):
    return name.replace("\\", "/").rsplit("/", 1)[-1].casefold()


def available_vram(status):
    # Use free memory from the server doing inference. CPU RAM and Windows GPU totals are not free VRAM.
    eligible = [
        gpu["freeBytes"] for gpu in status.get("devices",[])
        if gpu.get("type") in ("cuda","hip","xpu") and type(gpu.get("freeBytes")) is int
        and gpu["freeBytes"] >= 0
    ]
    return max(eligible, default=None)


def checkpoints(status):
    if status.get("connected") and not status.get("error"):
        return status.get("models",[])
    return None


def presence(inventory, folder, filename):
    items = inventory.get(folder)
    if items is None:
        return "unverified"
    return "installed" if any(basename(item)==basename(filename) for item in items) else "missing"


def describe(model, inventory, status, free):
    installed = presence(inventory, model.folder, model.filename)
    loader = checkpoints(status)
    compatible_files = [name for name in (loader or []) if basename(name)==basename(model.filename)]
    sampler_list = status.get("samplers",[])
    profile_supported = bool(model.profile and (not sampler_list or model.profile["sampler"] in sampler_list))
    dependencies = [
        dict(folder=folder,filename=filename,presence=presence(inventory,folder,filename))
        for folder,filename in model.dependencies
    ]
    if model.video_template:
        states = {installed, *(item["presence"] for item in dependencies)}
        if model.folder=="checkpoints" and installed=="installed" and loader is not None and not compatible_files:
            compatibility = "incompatible"
        else:
            compatibility = "unverified" if "unverified" in states else "compatible"
    elif model.profile is None:
        compatibility = "incompatible"
    elif installed=="unverified" or loader is None:
        compatibility = "unverified"
    elif not profile_supported or (installed=="installed" and not compatible_files):
        compatibility = "incompatible"
    else:
        compatibility = "compatible"
    fits = None if free is None else free >= model.vram_gib*GIB
    recommendation = installed if compatibility=="compatible" and fits is True else None
    if model.video_template and recommendation and any(item["presence"]=="missing" for item in dependencies):
        recommendation = "missing"
    return dict(name=model.name, task=model.task, folder=model.folder, filename=model.filename,
                source=model.source, license=model.license, estimateGiB=model.vram_gib, workflow=model.workflow,
                workflowUrl=model.workflow_url, profile=model.profile, presence=installed,
                compatibility=compatibility, dependencies=dependencies, fitsMemory=fits, recommendation=recommendation,
                videoTemplate=model.video_template, videoTasks=model.video_tasks)


def checkpoint_options(status):
    names = checkpoints(status) or []
    free = available_vram(status)
    known = {basename(model.filename):model for model in REGISTRY if model.task=="text_to_image"}
    video_only = {basename(model.filename) for model in VIDEO_MODELS.values() if model.folder=="checkpoints"}
    options = []
    for name in names:
        model = known.get(basename(name))
        row = (describe(model,{"checkpoints":[name]},status,free) if model else dict(
            compatibility="incompatible" if basename(name) in video_only else "unverified",
            recommendation=None,profile=None))
        options.append(dict(value=name,compatibility=row["compatibility"],
                            recommended=row["recommendation"]=="installed",profile=row["profile"]))
    return sorted(options,key=lambda entry:(not entry["recommended"], entry["value"].casefold()))


def report(status, client):
    inventory = {folder:None for folder in FOLDERS}
    if status.get("connected") and client is not None:
        for folder in FOLDERS:
            try:
                inventory[folder] = client.model_files(folder)
            except ComfyError:
                # Missing or unavailable API is unknown, not proof of missing model files.
                if folder=="checkpoints":
                    inventory[folder] = checkpoints(status)
    # Loader choices also prove checkpoints are present on versions exposing partial folder lists.
    loaded = checkpoints(status)
    if inventory["checkpoints"] is not None and loaded:
        inventory["checkpoints"] = sorted(set(inventory["checkpoints"]) | set(loaded))
    free = available_vram(status)
    models = [describe(model,inventory,status,free) for model in REGISTRY]
    priority = {"installed":0,"missing":1,None:2}
    models.sort(key=lambda model:(priority[model["recommendation"]],model["estimateGiB"]))
    return dict(**status, inventory=inventory, registry=models, freeVramBytes=free)
