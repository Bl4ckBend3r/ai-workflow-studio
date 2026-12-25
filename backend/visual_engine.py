"""Validated per-scene controls and deterministic template selection."""
import json
import re
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator

CATALOG = json.loads(Path(__file__).with_name("visual_catalog.json").read_text(encoding="utf-8"))
TEMPLATES = CATALOG["templates"]
ProductionMode = Literal["hybrid","2d","3d","documentary","generative","whiteboard","motion","comic"]
Process = Literal["auto","evaporation","clouds","rain","river","growth","data"]


class Composition(BaseModel):
    model_config = ConfigDict(extra="forbid")
    process: Process = "auto"
    foreground: bool = True
    character: bool = False
    lighting: Literal["day","dawn","evening"] = "day"


def process_for(text):
    for process, pattern in (
        ("evaporation",r"parow|paruje|pary wodnej|evaporat"),
        ("clouds",r"chmur|skrapl|condens|cloud"),
        ("rain",r"deszcz|opad|rainfall|\brain\b"),
        ("river",r"rzek|river|spływ|strumie"),
        ("growth",r"kiełk|wzrost roślin|sprout|germinat")
    ):
        if re.search(pattern,text.casefold()):
            return process
    return None


def subject(text):
    for name,pattern in (("leaf",r"liś|liśc|leaf|leaves|chlorofil"),("planet",r"ziemi|planet|earth|orbit"),
                         ("water",r"wod[ayę]|water|drop|rain|deszcz"),("sun",r"słońc|sunlight|sunrise|\bsun\b"),
                         ("book",r"książ|book|czytan")):
        if re.search(pattern,text.casefold()):
            return name
    return None


def production_mode(scene, media=None):
    mode = scene.get("productionMode")
    if mode!="hybrid":
        return mode
    if media=="video":
        return "documentary"
    if media=="image":
        return "comic" if scene.get("visual",{}).get("template")=="kinetic-typography" else "hybrid"
    if scene.get("visual",{}).get("bars"):
        return "motion"
    text = scene.get("narration","")+" "+scene.get("visualPrompt","")
    process = process_for(text)
    if process:
        return "motion" if process=="river" else "2d"
    if subject(text)=="leaf" and "chlorofil" in text.casefold():
        return "3d"
    if scene.get("direction"):
        # A shot planner can use the scene's still when no semantic animation exists.
        return "hybrid"
    if scene.get("index")==2:
        return "whiteboard"
    if scene.get("index")==3 and subject(text):
        return "2d"
    if scene.get("index")==4:
        return "motion"
    return "hybrid"


class Bar(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    label: Annotated[str, StringConstraints(min_length=1,max_length=45)]
    value: float = Field(ge=0,le=100,allow_inf_nan=False)


class Transform(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    x: float = Field(default=0, ge=-100, le=100)
    y: float = Field(default=0, ge=-100, le=100)
    scale: float = Field(default=1, ge=.25, le=3)
    rotation: float = Field(default=0, ge=-360, le=360)
    opacity: float = Field(default=1, ge=0, le=1)


class Keyframe(Transform):
    at: float = Field(ge=0, le=1)


class Motion(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    start: float = Field(default=0, ge=0, lt=1)
    end: float = Field(default=1, gt=0, le=1)
    easing: Literal["linear", "ease-in", "ease-out", "ease-in-out", "back-out"] | None = None
    keyframes: list[Keyframe] = Field(default_factory=list, max_length=8)

    @model_validator(mode="after")
    def check_timing(self):
        times = [frame.at for frame in self.keyframes]
        if self.end <= self.start or any(a >= b for a, b in zip(times, times[1:])):
            raise ValueError("Koniec ruchu i czasy klatek kluczowych muszą następować rosnąco")
        return self


class Counter(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    value: int = Field(ge=-9999999, le=9999999)
    label: str = Field(default="", max_length=45)
    suffix: str = Field(default="", max_length=8)


class Treatment(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    mask: Literal["full", "rounded", "diagonal", "oval"] | None = None
    gradient: Literal["none", "shade", "spotlight"] | None = None
    shadow: Literal["none", "soft", "strong"] | None = None
    parallax: float | None = Field(default=None, ge=0, le=1)


class BlenderOptions(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    template: Literal["auto","typography","product","chart","abstract","leaf","planet","book","water","sun"] = "auto"
    device: Literal["auto","cpu","gpu"] = "auto"
    depth: float = Field(default=.15,ge=.02,le=.6)
    spin: float = Field(default=1,ge=-3,le=3)
    camera: Literal["static","orbit","push"] = "orbit"
    samples: int = Field(default=4,ge=1,le=32)


class Options(BaseModel):
    model_config = ConfigDict(extra="forbid")
    template: str = "auto"
    suggestion: str | None = None
    easing: str | None = None
    camera: str | None = None
    overlay: str | None = None
    typography: str | None = None
    palette: str | None = None
    transition: str | None = None
    bars: list[Bar] = Field(default_factory=list,max_length=5)
    renderer: Literal["auto", "classic", "hyperframes-2", "remotion", "blender", "ffmpeg"] | None = None
    blender: BlenderOptions | None = None
    safeZones: bool = True
    motion: dict[Literal["media", "title", "overlay", "chart", "counter"], Motion] = Field(default_factory=dict)
    counter: Counter | None = None
    treatment: Treatment | None = None
    composition: Composition | None = None

    @field_validator("template","suggestion","easing","camera","overlay","typography","palette","transition")
    @classmethod
    def known_option(cls, value, info):
        if value is None:
            return value
        allowed = {
            "template": {*TEMPLATES,"auto"}, "suggestion": TEMPLATES,
            "typography": CATALOG["typography"], "palette": CATALOG["palettes"],
            **CATALOG["options"],
        }
        if value not in allowed[info.field_name]:
            raise ValueError(f"Nieznana opcja animacji: {info.field_name}")
        return value


def automatic(text, prompt, bars):
    media = (text+" "+prompt).casefold()
    rules = (
        ("animated-infographics", r"\b(dane|wykres\w*|statystyk\w*|chart|metric\w*|infographic\w*)\b"),
        ("product-showcase", r"\b(produkt\w*|product\w*|packshot|packaging)\b"),
        ("educational-explainer", r"\b(wyjaśni\w*|lekcj\w*|explainer|tutorial|explain\w*)\b"),
        ("parallax", r"\b(parallax|paralaks\w*|foreground|krajobraz\w*)\b"),
        ("modern-motion-graphics", r"\b(geometry\w*|abstract|abstrakcj\w*|geometryczn\w*)\b"),
        ("minimalist-editorial", r"\b(editorial|minimal\w*|redakcyjn\w*)\b"),
    )
    if bars:
        return "animated-infographics"
    for template, pattern in rules:
        if re.search(pattern,media):
            return template
    return "kinetic-typography" if text.endswith("!") else "cinematic-storytelling"


def direct(options, narration, prompt, index, mode=None):
    """Keep automatic shots on one visual language, with diagrams driven by subject matter."""
    data = options.model_dump(exclude_none=True)
    if mode in {"2d","motion","whiteboard","3d"}:
        layout = options.composition or Composition()
        process = layout.process
        if process=="auto":
            process = "data" if options.bars else process_for(narration) or process_for(prompt)
        if process:
            data["composition"] = layout.model_copy(update={"process":process}).model_dump()
    if mode and mode!="hybrid":
        data.update(overlay="none",palette="cinema",typography="sans",easing="ease-in-out")
        data["renderer"] = {"3d":"blender","documentary":"ffmpeg","motion":"remotion"}.get(mode,"hyperframes-2")
        if mode in {"2d","motion","whiteboard"} and options.renderer in {"hyperframes-2","remotion"}:
            data["renderer"] = options.renderer
        if mode=="3d":
            kind = "chart" if options.bars else subject(narration+" "+prompt) or "product"
            if process in {"evaporation","clouds","rain","river"}:
                kind = "water"
            elif process=="growth":
                kind = "leaf"
            data["blender"] = dict(template=kind,camera="orbit",samples=1)
        if mode=="motion" and options.bars:
            data.update(template="animated-infographics",overlay="bars")
        if mode=="documentary":
            data["camera"]="static"
        if mode in {"2d","whiteboard","motion","comic"}:
            data["camera"]="static"
            data["motion"]={}
        if data.get("transition") in (None,"fade","slide","zoom"):
            data["transition"]="cut"
        return Options.model_validate(data)
    if options.bars:
        return options
    data.update(overlay="none",palette="cinema",typography="sans",easing="ease-in-out")
    if options.transition in (None,"fade","slide","zoom"):
        data["transition"] = "cut"
    if options.renderer in (None,"auto"):
        data["renderer"] = "hyperframes-2"
        if re.search(r"\bchlorofil\w*\b|\bchlorophyll\b",narration.casefold()) and re.search(
                r"liś|liśc|leaf|leaves|forest|las", (narration+" "+prompt).casefold()):
            data.update(renderer="blender",blender=dict(template="leaf",camera="orbit",samples=1))
    if not options.motion:
        close = bool(re.search(r"macro|close.up|detail|zbliżenie",prompt.casefold()))
        # A controlled push, with a matching direction on adjacent detail shots.
        start,finish = ((1.12,1.04) if close else (1.05,1.16))
        data["motion"] = {"media":{"keyframes":[
            {"at":0,"x":-2 if index%2 else 2,"scale":start},
            {"at":1,"x":2 if index%2 else -2,"scale":finish}]}}
    return Options.model_validate(data)


def resolve(options, text, prompt=""):
    template = options.template
    if template=="auto":
        template = options.suggestion or automatic(text,prompt,options.bars)
    controls = {key:getattr(options,key) or TEMPLATES[template][key] for key in
                ("easing","camera","overlay","typography","palette","transition")}
    visual = dict(template=template,bars=[bar.model_dump() for bar in options.bars],**controls)
    if options.composition and options.composition.process!="auto":
        visual["composition"] = options.composition.model_dump()
    structured = template in {"animated-infographics", "kinetic-typography", "educational-explainer",
                              "modern-motion-graphics", "product-showcase"}
    if options.renderer == "ffmpeg":
        visual.update(renderer="ffmpeg", safeZones=options.safeZones)
    if options.renderer in {"hyperframes-2","remotion","blender"} or (
        options.renderer == "auto" and (structured or options.bars or options.motion or options.counter
                                        or options.treatment or template == "parallax")
    ):
        default = dict(mask="rounded" if template == "product-showcase" else "full",
                       gradient="spotlight" if template == "modern-motion-graphics" else "shade",
                       shadow="soft", parallax=.65 if template == "parallax" else 0)
        visual.update(renderer=options.renderer if options.renderer in {"remotion","blender"} else "hyperframes-2",
                      safeZones=options.safeZones,
                      motion={layer: motion.model_dump() for layer, motion in options.motion.items()},
                      counter=options.counter.model_dump() if options.counter else None,
                      treatment=dict(default, **(options.treatment.model_dump(exclude_none=True)
                                                 if options.treatment else {})))
    if options.renderer=="blender":
        config = (options.blender or BlenderOptions()).model_dump()
        if config["template"]=="auto":
            config["template"] = {"product-showcase":"product","animated-infographics":"chart",
                                  "modern-motion-graphics":"abstract"}.get(template,"typography")
        visual["blender"] = config
    return visual
