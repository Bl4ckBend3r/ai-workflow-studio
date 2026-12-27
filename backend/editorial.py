"""Editorial Motion Graphics Reel on top of the 2D Animation Studio pipeline.

Creative Director: one cached Claude request returns a validated production plan.
Asset Resolver: every material comes from the built-in vector library below.
Scene Composer: deterministic multi-layer HyperFrames compositions; the browser only
seeks a pure function of time, so a cached scene renders identically.
Soundtrack: local FFmpeg music bed and effects, mixed with the existing ducking mixer.
Quality Gate: blocks export before and after rendering.
"""
import hashlib
import html
import json
import re
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator

from backend.processes import run_command

CATALOG = json.loads(Path(__file__).with_name("editorial.json").read_text(encoding="utf-8"))
MotionStyle = Literal[tuple(CATALOG["styles"])]
Kind = Literal[tuple(CATALOG["kinds"])]
SECONDS, FPS, WIDTH, HEIGHT = 30, 24, 1080, 1920
WORDS_PER_SECOND = 2.3
TEXT_KINDS = {"word", "card"}
# Pixel zones of the 1080 x 1920 frame. Captions are burned below GRAPHICS by libass
# (bottom alignment, 18 % margin), so no layer of a composition can reach them.
HEADLINE = (65, 190, 950, 206)
RAIL = (65, 404, 950, 50)
GRAPHICS = (65, 470, 950, 890)
CAPTION_TOP = 1400

# name: (SVG path in a 100 x 100 box, drawn as a stroke)
ICONS = {
    "arrow": ("M8 42H62V22L94 50 62 78V58H8Z", False),
    "bee": ("M30 62a26 18 0 1 0 52 0a26 18 0 1 0-52 0Z M46 46H52V78H46Z M60 46H66V78H60Z M20 50a12 12 0 1 0 .1 0Z "
            "M44 44C26 32 30 8 46 18 54 23 52 38 48 44Z M62 44C80 32 76 8 60 18 52 23 54 38 58 44Z M82 60 96 63 82 67Z", False),
    "bolt": ("M58 4 18 56H46L38 96 82 40H54Z", False),
    "book": ("M8 18C24 12 40 14 48 22V90C40 82 24 80 8 86Z M92 18C76 12 60 14 52 22V90C60 82 76 80 92 86Z", False),
    "bulb": ("M50 6a30 30 0 0 1 18 54V72H32V60A30 30 0 0 1 50 6Z M34 78H66V86H34Z M40 90H60V96H40Z", False),
    "chart": ("M10 84H90V90H10Z M18 80V50H32V80Z M42 80V30H56V80Z M66 80V14H80V80Z", False),
    "check": ("M10 52 22 40 40 58 78 20 90 32 40 82Z", False),
    "clock": ("M50 6a44 44 0 1 0 .1 0Z M50 16a34 34 0 1 1-.1 0Z M47 24h6v26h18v6H47Z", False),
    "drop": ("M50 6C50 6 18 46 18 64a32 32 0 0 0 64 0C82 46 50 6 50 6Z", False),
    "eye": ("M4 50C24 18 76 18 96 50 76 82 24 82 4 50Z M50 30a20 20 0 1 1-.1 0Z M50 40a10 10 0 1 1-.1 0Z", False),
    "flower": ("M50 6a15 15 0 1 1-.1 0Z M84 34a15 15 0 1 1-.1 0Z M72 74a15 15 0 1 1-.1 0Z M28 74a15 15 0 1 1-.1 0Z "
               "M16 34a15 15 0 1 1-.1 0Z", False),
    "globe": ("M50 8a42 42 0 1 0 .1 0Z M8 50H92 M50 8C28 30 28 70 50 92 M50 8C72 30 72 70 50 92", True),
    "heart": ("M50 88C20 66 6 50 6 32a22 22 0 0 1 44-6 22 22 0 0 1 44 6C94 50 80 66 50 88Z", False),
    "hexagon": ("M50 6 88 28V72L50 94 12 72V28Z", False),
    "jar": ("M30 8H70V22H30Z M28 26H72C82 34 84 44 84 52V84C84 90 80 94 74 94H26C20 94 16 90 16 84V52C16 44 18 34 28 26Z", False),
    "leaf": ("M86 14C40 14 14 40 14 86 60 86 86 60 86 14Z", False),
    "person": ("M50 8a16 16 0 1 1-.1 0Z M20 92C20 60 34 48 50 48S80 60 80 92Z", False),
    "sprout": ("M47 94V50H53V94Z M50 54C30 54 16 40 16 20 36 20 50 34 50 54Z M50 46C50 26 64 12 84 12 84 32 70 46 50 46Z", False),
    "star": ("M50 6 61 38H95L67 58 78 92 50 72 22 92 33 58 5 38H39Z", False),
    "sun": ("M50 30a20 20 0 1 0 .1 0Z M50 4V16 M50 84V96 M4 50H16 M84 50H96 M17 17 26 26 M74 74 83 83 M83 17 74 26 M26 74 17 83", True),
    "wave": ("M4 40C20 24 34 24 50 40S80 56 96 40 M4 64C20 48 34 48 50 64S80 80 96 64", True),
}
HINTS = {"pszczoł": "bee", "kwiat": "flower", "miód": "jar", "miod": "jar", "wod": "drop", "deszcz": "drop",
         "słońc": "sun", "czas": "clock", "minut": "clock", "godzin": "clock", "świat": "globe", "ziemi": "globe",
         "liś": "leaf", "roślin": "sprout", "nasion": "sprout", "wiedz": "book", "książ": "book", "pomysł": "bulb",
         "energi": "bolt", "prąd": "bolt", "serc": "heart", "widz": "eye", "ludz": "person", "człowiek": "person",
         "procent": "chart", "dane": "chart", "fal": "wave", "morz": "wave"}
AUTO = {"kinetic-typography": ("mask-up", "slide-left"), "animated-collage": ("drop", "fall"),
        "parallax": ("rise", "fade"), "motion-graphics": ("pop", "scale"), "animated-infographics": ("mask-up", "fade"),
        "editorial-animation": ("mask-left", "mask-down"), "three-d": ("flip", "fade")}


class Layer(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    kind: Kind
    text: str = Field(default="", max_length=48)
    asset: str | None = Field(default=None, max_length=24)
    value: float | None = Field(default=None, ge=-1e9, le=1e9, allow_inf_nan=False)
    unit: str = Field(default="", max_length=12)
    x: float = Field(default=10, ge=0, le=100, allow_inf_nan=False)
    y: float = Field(default=10, ge=0, le=100, allow_inf_nan=False)
    w: float = Field(default=30, ge=2, le=100, allow_inf_nan=False)
    h: float = Field(default=20, ge=1, le=100, allow_inf_nan=False)
    color: Literal["accent", "alt", "ink", "paper", "muted"] = "accent"
    depth: int = Field(default=1, ge=0, le=3, strict=True)
    rotate: float = Field(default=0, ge=-45, le=45, allow_inf_nan=False)
    enter: Literal[tuple(CATALOG["enters"])] = "auto"
    exit: Literal[tuple(CATALOG["exits"])] = "auto"
    at: float = Field(default=0, ge=0, le=.85, allow_inf_nan=False)
    anchor: str | None = Field(default=None, max_length=48)


class Design(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    style: MotionStyle = "editorial-animation"
    palette: Literal[tuple(CATALOG["palettes"])] = "sunrise"
    camera: Literal[tuple(CATALOG["cameras"])] = "push-in"
    mood: Literal[tuple(CATALOG["moods"])] = "warm"
    transition: Literal[tuple(CATALOG["transitions"])] = "crossfade"
    headline: str = Field(default="", max_length=42)
    highlight: list[str] = Field(default_factory=list, max_length=3)
    stagger: float = Field(default=.14, ge=0, le=.5, allow_inf_nan=False)
    layers: list[Layer] = Field(default_factory=list, max_length=10)

    @field_validator("highlight")
    @classmethod
    def single_words(cls, value):
        if any(not re.fullmatch(r"[\w-]{1,32}", word) for word in value):
            raise ValueError("Wyróżnij pojedyncze słowa z narracji.")
        return value


class Director(BaseModel):
    model_config = ConfigDict(extra="forbid")
    provider: Literal["claude"] = "claude"
    consent: StrictBool = False
    scenes: int = Field(default=6, ge=6, le=12, strict=True)


class PlanScene(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    title: str = Field(min_length=1, max_length=60)
    narration: str = Field(min_length=1, max_length=240)
    anchor: str | None = Field(default=None, max_length=48)
    design: Design


class Plan(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    title: str = Field(default="", max_length=80)
    scenes: list[PlanScene] = Field(min_length=6, max_length=12)


def prompt(topic, count, duration=SECONDS):
    words = int(duration*WORDS_PER_SECOND*.85)
    options = {key: ", ".join(CATALOG[key]) for key in
               ("styles", "palettes", "cameras", "moods", "transitions", "kinds", "enters", "exits", "icons")}
    return f"""Jesteś dyrektorem kreatywnym animowanych rolek motion graphics w stylu After Effects.
Zwróć wyłącznie JSON, bez komentarzy i bez dodatkowych kluczy:
{{"title":"tytuł","scenes":[{{"title":"krótki tytuł sceny","narration":"kwestia polskiego lektora","anchor":"słowo z narracji",
"design":{{"style":"","palette":"","camera":"","mood":"","transition":"","headline":"do 42 znaków","highlight":["słowo"],
"stagger":0.14,"layers":[{{"kind":"","text":"","asset":null,"value":null,"unit":"","x":0,"y":0,"w":30,"h":20,
"color":"accent","depth":1,"rotate":0,"enter":"auto","exit":"auto","at":0.1,"anchor":null}}]}}}}]}}
Dokładnie {count} scen; każda ma inny układ i ruch. Cała narracja to najwyżej {words} słów, bo rolka trwa {duration} s.
Narracja po polsku, 6-12 słów na scenę, naturalne zdania. Unikaj jednoliterowych słów (w, z, i, a, o, u), bo utrudniają synchronizację napisów. highlight: 1-3 pojedyncze słowa wypowiadane w tej scenie.
style: {options['styles']}. palette (wspólna dla rolki): {options['palettes']}. camera: {options['cameras']}.
mood (jak w scenie 1): {options['moods']}. transition: {options['transitions']}.
kind: {options['kinds']}. enter: {options['enters']}. exit: {options['exits']}.
asset tylko dla kind icon, jedno z: {options['icons']}.
Każda scena 3-7 warstw, co najmniej dwie graficzne (nie word ani card). x,y,w,h to procenty pola grafiki pod nagłówkiem
i nad napisami; warstwy nie mogą się zasłaniać tekstem. counter i bar wymagają value (bar 0-100), tylko dla liczb
z narracji. depth 0-3, rotate od -45 do 45. text najwyżej 48 znaków, unit najwyżej 12. at to moment wejścia jako ułamek sceny 0-0.85; anchor warstwy to słowo z narracji.
Bez kodu, adresów URL i opisów poza JSON.
Temat: {topic}"""


def _fit_layer(layer):
    for name, field in Layer.model_fields.items():
        value = layer.get(name)
        bounds = {type(m).__name__: m for m in field.metadata}
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            if "Ge" in bounds:
                value = max(bounds["Ge"].ge, value)
            if "Le" in bounds:
                value = min(bounds["Le"].le, value)
            layer[name] = value
        elif isinstance(value, str) and name in ("text", "unit") and "MaxLen" in bounds:
            layer[name] = value[:bounds["MaxLen"].max_length].strip()


def entries(text, count, duration=SECONDS):
    """Creative Director answer -> storyboard entries. Raises on any invalid plan."""
    match = re.search(r"\{.*\}", text, re.S)
    raw = json.loads(match.group(0) if match else text)
    # Claude overshoots purely visual limits; fit them instead of losing the paid request.
    for scene in (raw.get("scenes") or []) if isinstance(raw, dict) else []:
        design = (scene or {}).get("design") if isinstance(scene, dict) else None
        if isinstance(design, dict) and isinstance(design.get("headline"), str):
            design["headline"] = design["headline"][:42].strip()
        for layer in (design or {}).get("layers") or [] if isinstance(design, dict) else []:
            if isinstance(layer, dict):
                _fit_layer(layer)
    plan = Plan.model_validate(raw)
    if len(plan.scenes) != count:
        raise ValueError("Plan Creative Director ma niewłaściwą liczbę scen.")
    if len({s.narration.casefold() for s in plan.scenes}) != count:
        raise ValueError("Każda scena wymaga osobnej kwestii lektora.")
    if sum(len(s.narration.split()) for s in plan.scenes) > duration*WORDS_PER_SECOND:
        raise ValueError("Narracja planu jest za długa na rolkę.")
    result = []
    for scene in plan.scenes:
        resolve(scene.design)
        result.append(dict(text=scene.title, narration=scene.narration,
                           illustration=dict(style="editorial", anchor=scene.anchor, design=scene.design.model_dump())))
    return result


def icon_for(text, index):
    lowered = text.casefold()
    found = [name for stem, name in HINTS.items() if stem in lowered]
    return found[0] if found else sorted(ICONS)[(index*7) % len(ICONS)]


def default_design(index, title, narration, style="editorial-animation"):
    """Deterministic composition when no Creative Director plan is used."""
    words = [w.strip(".,!?;:„”\"()") for w in narration.split()]
    words = [w for w in words if w]
    key = max(words, key=len) if words else title.split()[0]
    second = sorted(words, key=len)[-2] if len(words) > 1 else key
    icon = icon_for(narration, index)
    numbers = re.findall(r"\d+(?:[.,]\d+)?", narration)
    def L(kind, x, y, w, h, **extra):
        return dict(kind=kind, x=x, y=y, w=w, h=h, **extra)
    layers = {
        "editorial-animation": [L("card", 6, 4, 70, 26, text=key[:48]), L("line", 6, 36, 62, 3, color="ink"),
                                L("icon", 58, 44, 36, 44, asset=icon), L("circle", 8, 54, 30, 34, color="alt", depth=0)],
        "kinetic-typography": [L("word", 2, 6, 96, 26, text=key[:48]), L("word", 8, 38, 84, 18, text=second[:48], color="alt"),
                               L("block", 0, 64, 100, 7, color="ink", enter="slide-left"),
                               L("ring", 68, 74, 26, 24, depth=2)],
        "animated-collage": [L("card", 4, 6, 60, 30, text=key[:48], rotate=-5), L("dots", 50, 34, 46, 46, color="alt", depth=0),
                             L("icon", 60, 4, 32, 32, asset=icon, rotate=8),
                             L("block", 8, 52, 48, 32, color="muted", rotate=4, depth=0),
                             L("word", 12, 86, 76, 13, text=second[:48], color="ink")],
        "parallax": [L("circle", 62, 2, 30, 30, color="alt", depth=0), L("icon", 8, 20, 40, 44, asset=icon, depth=2),
                     L("word", 6, 76, 88, 18, text=key[:48], color="ink", depth=3)],
        "motion-graphics": [L("ring", 20, 8, 60, 60), L("circle", 36, 24, 28, 28, color="alt"),
                            L("icon", 41, 30, 18, 18, asset=icon, color="paper"), L("line", 6, 76, 88, 3, color="ink"),
                            L("word", 8, 82, 84, 16, text=key[:48], color="ink")],
        "animated-infographics": [L("icon", 4, 8, 28, 30, asset=icon), L("icon", 36, 8, 28, 30, asset=icon, color="alt"),
                                  L("icon", 68, 8, 28, 30, asset=icon, color="ink"), L("line", 4, 46, 92, 3, color="ink"),
                                  L("word", 6, 56, 88, 18, text=key[:48])],
        "three-d": [L("card", 10, 4, 80, 30, text=key[:48]), L("icon", 32, 44, 36, 40, asset=icon),
                    L("ring", 66, 58, 28, 30, color="alt", depth=2)],
    }[style]
    if numbers:
        value = float(numbers[0].replace(",", "."))
        layers[-1] = L("counter", 6, 56, 88, 30, value=value, text=second[:48])
        if style == "animated-infographics" and 0 <= value <= 100:
            layers.append(L("bar", 74, 56, 20, 40, value=value, color="alt"))
    for i, layer in enumerate(layers):
        layer.setdefault("at", round(min(.6, .04+i*.08), 2))
    cameras = list(CATALOG["cameras"])[1:]
    transitions = ["crossfade", "slide", "zoom", "fade"]
    return Design(style=style, palette=list(CATALOG["palettes"])[index % len(CATALOG["palettes"])],
                  camera=cameras[index % len(cameras)], transition=transitions[index % len(transitions)],
                  headline=title[:42], highlight=[re.sub(r"[^\w-]", "", key)[:32] or "a"], layers=layers)


def resolve(design):
    """Asset Resolver: every required material must exist locally."""
    design = Design.model_validate(design) if isinstance(design, dict) else design
    manifest = []
    for i, layer in enumerate(design.layers):
        if layer.kind == "icon":
            if layer.asset not in ICONS:
                raise ValueError(f"Brak materiału „{layer.asset}” w bibliotece wektorowej.")
            manifest.append(dict(layer=i, asset=layer.asset, source="builtin-vector",
                                 digest=hashlib.sha256(ICONS[layer.asset][0].encode()).hexdigest()[:16]))
        if layer.kind in {"counter", "bar"} and layer.value is None:
            raise ValueError("Licznik i słupek wymagają wartości.")
        if layer.kind in TEXT_KINDS and not layer.text:
            raise ValueError("Warstwa tekstowa wymaga treści.")
    if len(design.layers) < 2 or all(layer.kind in TEXT_KINDS for layer in design.layers):
        raise ValueError("Pusta kompozycja: wymagane są co najmniej dwie warstwy, w tym graficzna.")
    return manifest


def synchronize(scene, final=False):
    """Fix animation times after narration: anchors use observed word times only."""
    from backend.word_captions import normalize
    art = scene["illustration"]
    design = Design.model_validate(art["design"])
    duration = scene["duration"]
    words = [w for cue in scene["captions"] for w in cue.get("words", []) if w.get("start") is not None]
    def spoken(token):
        return next((w for w in words if normalize(w["text"]) == normalize(token)), None)
    starts = []
    for i, layer in enumerate(design.layers):
        word = spoken(layer.anchor) if layer.anchor else None
        start = word["start"] if word else layer.at*duration+i*design.stagger
        starts.append(round(min(max(0, start), max(0, duration-.9)), 3))
    highlights, missing = [], []
    for token in design.highlight:
        word = spoken(token)
        if word:
            highlights.append(dict(text=token, start=round(word["start"], 3), end=round(word["end"], 3)))
        else:
            missing.append(token)
    art["timing"] = dict(layers=starts, highlights=highlights, missing=missing, final=final, duration=duration)
    return art["timing"]


def _box(layer):
    left, top, width, height = GRAPHICS
    w, h = min(layer.w, 100), min(layer.h, 100)
    if layer.kind == "bar":
        h = max(h, 30)  # room for the value label and a visible fill
    x, y = min(layer.x, 100-w), min(layer.y, 100-h)
    return round(left+x*width/100), round(top+y*height/100), round(w*width/100), round(h*height/100)


def _number(value):
    return f"{value:,.0f}".replace(",", " ") if float(value).is_integer() else f"{value:.1f}".replace(".", ",")


def _element(i, layer):
    left, top, width, height = _box(layer)
    style = f"left:{left}px;top:{top}px;width:{width}px;height:{height}px;--c:var(--{layer.color})"
    text = html.escape(layer.text)
    inner = ""
    if layer.kind == "icon":
        path, stroke = ICONS[layer.asset]
        paint = 'fill="none" stroke="var(--c)" stroke-width="7"' if stroke else 'fill="var(--c)" fill-rule="evenodd"'
        inner = f'<svg viewBox="0 0 100 100"><path d="{path}" {paint} stroke-linecap="round" stroke-linejoin="round"/></svg>'
    elif layer.kind == "line":
        inner = '<svg viewBox="0 0 100 10" preserveAspectRatio="none"><path d="M1 5H99" pathLength="1"/></svg>'
    elif layer.kind == "counter":
        size = round(min(height*.62, width/(.64*max(3, len(_number(layer.value))+len(layer.unit)))))
        inner = (f'<b style="font-size:{size}px">0</b>'
                 + (f'<small>{text}</small>' if text else ""))
    elif layer.kind == "bar":
        value = max(0, min(100, layer.value))
        inner = (f'<b>{_number(layer.value)}{html.escape(layer.unit)}</b><i style="height:{value*.78:.1f}%"></i>'
                 + (f'<small>{text}</small>' if text else ""))
    elif layer.kind == "word":
        size = round(min(height*.82, width/(.84*max(3, len(layer.text)))))
        inner = f'<span style="font-size:{size}px">{text}</span>'
    elif layer.kind == "card":
        size = round(max(30, min(86, (width*height*.5/(.75*max(4, len(layer.text))))**.5)))
        inner = f'<span style="font-size:{size}px">{text}</span>'
    return f'<div class="ed-el ed-{layer.kind}" data-el="{i}" style="{style}">{inner}</div>'


def _torn(seed, points=9):
    digest = hashlib.sha256(str(seed).encode()).digest()
    top = [f"{i*100/(points-1):.0f}% {digest[i]%6}%" for i in range(points)]
    bottom = [f"{100-i*100/(points-1):.0f}% {94+digest[i+points]%6}%" for i in range(points)]
    return "polygon(" + ",".join(top+bottom) + ")"


def _decorations(design, index, key):
    style = design.style
    left, top, width, height = GRAPHICS
    def deco(kind, x, y, w, h, motion, depth=0, extra="", inner="", opacity=1):
        return (f'<div class="ed-deco ed-{kind}" data-deco="{motion}" data-depth="{depth}" data-opacity="{opacity:g}" '
                f'style="left:{x:.0f}px;top:{y:.0f}px;width:{w:.0f}px;height:{h:.0f}px;{extra}">{inner}</div>')
    if style == "kinetic-typography":
        return (deco("stripes", -320, top+height*.30, WIDTH+640, 300, "slide", extra="transform:rotate(-8deg)")
                + deco("ghost", -40, top-40, WIDTH+80, 420, "slide-slow", inner=html.escape(key.upper())))
    if style == "animated-collage":
        return "".join(deco("paper", left+[40, 420, 120][i], top+[10, 300, 600][i], [520, 520, 640][i], [360, 330, 260][i],
                            "float", extra=f"clip-path:{_torn(index*3+i)};transform:rotate({[-4, 6, -2][i]}deg)")
                       for i in range(3)) + deco("tape", left+300, top-10, 220, 54, "float", extra="transform:rotate(-12deg)")
    if style == "parallax":
        return "".join(deco("hill", -200+i*160, top+height*(.55+i*.12), WIDTH+400, 700, "none", depth=i,
                            opacity=.55+i*.15) for i in range(3))
    if style == "motion-graphics":
        return ("".join(deco("halo", WIDTH/2-260-i*110, top+120-i*110, 520+i*220, 520+i*220, "pulse", opacity=.5-i*.12)
                        for i in range(3)) + deco("orbit", WIDTH/2-380, top-60, 760, 760, "spin", inner="<i></i><i></i><i></i>"))
    if style == "animated-infographics":
        return deco("grid", left, top, width, height, "none") + deco("axis", left, top+height-6, width, 6, "draw")
    if style == "three-d":
        faces = "".join(f'<i style="transform:{t} translateZ(110px)"></i>' for t in
                        ("rotateY(0deg)", "rotateY(90deg)", "rotateY(180deg)", "rotateY(-90deg)", "rotateX(90deg)", "rotateX(-90deg)"))
        return (deco("floor", -400, top+height*.48, WIDTH+800, 900, "floor", extra="transform:rotateX(72deg)")
                + deco("cube", left+40, top+height*.70, 220, 220, "cube", inner=faces))
    return (deco("rule", left, HEADLINE[1]-24, width, 4, "draw")
            + deco("numeral", left+width-420, top-30, 420, 420, "float", inner=f"{index+1:02}"))


CSS = """
.ed-world{position:absolute;inset:0;overflow:hidden;z-index:3;background:var(--bg);color:var(--ink);
 font-family:'Segoe UI',Arial,sans-serif;--display:'Arial Black','Segoe UI Black',Impact,sans-serif;--serif:Georgia,'Times New Roman',serif}
.ed-cam{position:absolute;inset:0;transform-origin:50% 42%;transform-style:preserve-3d}
.ed-three .ed-cam{perspective:1500px}
.ed-el,.ed-deco{position:absolute;box-sizing:border-box}
.ed-el svg{display:block;width:100%;height:100%;overflow:visible}
.ed-block{background:var(--c);border-radius:20px}
.ed-circle{background:var(--c);border-radius:50%}
.ed-ring{border:18px solid var(--c);border-radius:50%}
.ed-line svg path{stroke:var(--c);stroke-width:7;fill:none;stroke-linecap:round;stroke-dasharray:1 1}
.ed-dots{background:radial-gradient(circle,var(--c) 30%,transparent 33%) 0 0/36px 36px;border-radius:50%}
.ed-card{background:var(--paper);color:var(--ink);border-radius:12px;box-shadow:0 26px 60px #0004;display:flex;
 align-items:center;padding:0 6%;font-family:var(--serif);font-weight:700;line-height:1.08;overflow:hidden}
.ed-card:before{content:"";position:absolute;left:0;top:0;bottom:0;width:14px;background:var(--c)}
.ed-word{display:flex;align-items:center;color:var(--c);font-family:var(--display);font-weight:900;
 text-transform:uppercase;line-height:.95;white-space:nowrap;letter-spacing:-.01em}
.ed-counter{display:flex;flex-direction:column;justify-content:center;color:var(--c);font-family:var(--display)}
.ed-counter b{font-weight:900;line-height:1;white-space:nowrap}
.ed-counter small,.ed-bar small{font:700 34px 'Segoe UI',Arial,sans-serif;color:var(--ink)}
.ed-bar{display:flex;flex-direction:column;justify-content:flex-end;align-items:center;border-bottom:8px solid var(--ink)}
.ed-bar i{display:block;width:64%;background:var(--c);border-radius:16px 16px 0 0;transform-origin:50% 100%}
.ed-bar b{font:900 46px var(--display);color:var(--ink);margin-bottom:12px}
.ed-head{position:absolute;display:flex;flex-wrap:wrap;align-content:flex-end;gap:0 .26em;color:var(--ink);
 font-weight:800;line-height:1.04;font-family:var(--display)}
.ed-editorial-animation .ed-head,.ed-animated-collage .ed-head{font-family:var(--serif);font-weight:700}
.ed-head span{display:inline-block}
.ed-rail{position:absolute;display:flex;gap:18px;align-items:center}
.ed-pill{display:inline-block;background:var(--accent);color:var(--paper);font:900 32px var(--display);
 padding:6px 24px;border-radius:40px;text-transform:uppercase;white-space:nowrap}
.ed-veil{position:absolute;left:0;right:0;bottom:0;height:34%;background:linear-gradient(0deg,#000b 10%,#0000)}
.ed-stripes{background:repeating-linear-gradient(90deg,var(--muted) 0 60px,transparent 60px 120px);opacity:.55}
.ed-ghost{font:900 360px var(--display);color:transparent;-webkit-text-stroke:3px var(--muted);white-space:nowrap;line-height:1}
.ed-paper{background:var(--paper);box-shadow:0 18px 40px #0003}
.ed-tape{background:var(--alt);opacity:.75}
.ed-hill{background:var(--muted);border-radius:50% 50% 0 0}
.ed-hill[data-depth="1"]{background:var(--alt)}
.ed-hill[data-depth="2"]{background:var(--accent)}
.ed-halo{border:3px solid var(--muted);border-radius:50%}
.ed-orbit i{position:absolute;width:34px;height:34px;border-radius:50%;background:var(--alt);left:363px;top:-17px}
.ed-orbit i:nth-child(2){left:-17px;top:363px;background:var(--accent)}
.ed-orbit i:nth-child(3){left:743px;top:363px;background:var(--muted)}
.ed-grid{background:repeating-linear-gradient(0deg,var(--muted) 0 2px,transparent 2px 90px),
 repeating-linear-gradient(90deg,var(--muted) 0 2px,transparent 2px 95px);opacity:.6}
.ed-axis,.ed-rule{background:var(--ink);transform-origin:0 50%}
.ed-floor{background:repeating-linear-gradient(0deg,var(--muted) 0 3px,transparent 3px 120px),
 repeating-linear-gradient(90deg,var(--muted) 0 3px,transparent 3px 120px);transform-origin:50% 0}
.ed-cube{transform-style:preserve-3d}
.ed-cube i{position:absolute;inset:0;background:var(--accent);opacity:.85;border:4px solid var(--paper)}
.ed-numeral{font:700 380px var(--serif);color:var(--muted);line-height:1;text-align:right}
"""

SCRIPT = """
const ED=(()=>{
 const D=EDDESIGN, els=[...document.querySelectorAll('.ed-el')], decos=[...document.querySelectorAll('.ed-deco')];
 const cam=document.querySelector('.ed-cam'), head=[...document.querySelectorAll('.ed-head span')];
 const pills=[...document.querySelectorAll('.ed-pill')];
 const c=n=>Math.min(1,Math.max(0,n)), out=p=>1-(1-p)**3, back=p=>1+2.4*(p-1)**3+1.4*(p-1)**2;
 const io=p=>p*p*(3-2*p), FX=[.3,.6,1,1.5];
 function camera(t){
  const p=io(c(t/D.duration)); let x=0,y=0,s=1,r=0;
  if(D.camera==='push-in')s=1+.08*p;
  if(D.camera==='pull-out')s=1.1-.1*p;
  if(D.camera==='pan-left'){x=46-92*p;s=1.07}
  if(D.camera==='pan-right'){x=-46+92*p;s=1.07}
  if(D.camera==='tilt'){r=-1.6+3.2*p;s=1.06}
  if(D.camera==='drift'){x=Math.sin(t*.8)*20;y=Math.cos(t*.6)*14;s=1.05}
  cam.style.transform=`translate(${x}px,${y}px) rotate(${r}deg) scale(${s})`;
  return [x,y];
 }
 function pose(kind,p,m){
  const q=1-p; const o={x:0,y:0,s:1,r:0,ry:0,a:1,clip:'none'};
  if(kind==='fade'||kind==='auto')o.a=p;
  if(kind==='rise'){o.y=q*150;o.a=c(p*2)}
  if(kind==='drop'){o.y=-q*320;o.r=-q*14;o.a=c(p*3)}
  if(kind==='fall'){o.y=q*260;o.r=q*10;o.a=p}
  if(kind==='slide-left'){o.x=-q*m;o.a=c(p*2)}
  if(kind==='slide-right'){o.x=q*m;o.a=c(p*2)}
  if(kind==='scale'){o.s=.35+.65*p;o.a=c(p*2)}
  if(kind==='pop'){o.s=Math.max(0,back(p));o.a=c(p*3)}
  if(kind==='rotate'){o.r=-q*90;o.s=.6+.4*p;o.a=c(p*2)}
  if(kind==='flip'){o.ry=q*95;o.a=c(p*2.5)}
  if(kind==='mask-up')o.clip=`inset(${q*100}% 0 0 0)`;
  if(kind==='mask-left'||kind==='draw')o.clip=`inset(0 ${q*100}% 0 0)`;
  if(kind==='mask-down')o.clip=`inset(0 0 ${q*100}% 0)`;
  return o;
 }
 function place(el,o,base,dx,dy){
  el.style.opacity=o.a;
  el.style.clipPath=o.clip;
  el.style.transform=`translate(${o.x+dx}px,${o.y+dy}px) rotate(${base+o.r}deg) rotateY(${o.ry}deg) scale(${o.s})`;
 }
 function seek(t){
  const [cx,cy]=camera(t), leave=D.final?99:D.duration-.42;
  els.forEach((el,i)=>{
   const L=D.layers[i], e=c((t-L.start)/.62), p=['pop','scale'].includes(L.enter)?e:out(e);
   let o=pose(L.enter,p,760);
   if(t<L.start)o.a=0;
   if(L.exit!=='none'&&t>leave){const x=c((t-leave)/.42), q=pose(L.exit,1-x*x,760);
    o={...o,x:o.x+q.x,y:o.y+q.y,s:o.s*q.s,r:o.r+q.r,a:Math.min(o.a,q.a),clip:q.clip==='none'?o.clip:q.clip}}
   if(['icon','circle','dots'].includes(L.kind))o.y+=Math.sin(t*1.7+i)*8;
   if(L.kind==='ring')o.s*=1+.03*Math.sin(t*2.3+i);
   place(el,o,L.rotate,cx*(FX[L.depth]-1),cy*(FX[L.depth]-1));
   if(L.kind==='line')el.querySelector('path').style.strokeDashoffset=1-out(c((t-L.start)/.9));
   if(L.kind==='counter'){const v=L.value*out(c((t-L.start)/1.5));
    el.querySelector('b').textContent=v.toLocaleString('pl-PL',{maximumFractionDigits:L.decimals,minimumFractionDigits:L.decimals})+L.unit}
   if(L.kind==='bar')el.querySelector('i').style.transform=`scaleY(${out(c((t-L.start-.12)/1.1))})`;
  });
  decos.forEach((el,i)=>{
   const m=el.dataset.deco, d=+el.dataset.depth, a=out(c(t/.5));
   if(el.dataset.base===undefined)el.dataset.base=el.style.transform||'';
   const tr=el.dataset.base;
   let extra='';
   if(m==='slide')extra=`translateX(${-t*42}px)`;
   if(m==='slide-slow')extra=`translateX(${-t*22}px)`;
   if(m==='float')extra=`translateY(${Math.sin(t*1.1+i)*12}px)`;
   if(m==='pulse')extra=`scale(${1+.05*Math.sin(t*2+i)})`;
   if(m==='spin')extra=`rotate(${t*24}deg)`;
   if(m==='draw')extra=`scaleX(${out(c(t/1))})`;
   if(m==='cube')extra=`rotateX(${-18+t*22}deg) rotateY(${t*46}deg)`;
   if(m==='floor')el.style.backgroundPosition=`0 ${t*60}px`;
   const px=cx*(FX[d]-1), py=cy*(FX[d]-1);
   el.style.transform=`translate(${px}px,${py}px) ${tr} ${extra}`;
   el.style.opacity=a*(+el.dataset.opacity);
  });
  head.forEach((el,i)=>{const p=out(c((t-.08-i*.07)/.55)); el.style.opacity=p;
   el.style.transform=`translateY(${(1-p)*60}px)`;
   if(t>leave){el.style.opacity=p*(1-c((t-leave)/.42))}});
  pills.forEach((el,i)=>{const h=D.highlights[i], p=c((t-h.start)/.38);
   el.style.opacity=t<h.start?0:1; el.style.transform=`scale(${t<h.start?0:Math.max(0,back(p))})`});
 }
 return {seek};
})();
function art(p){ED.seek(p*duration)}
"""


def compose(scene):
    """Scene Composer: CSS, markup and a seekable script for reel_visual.composition."""
    art = scene["illustration"]
    design = Design.model_validate(art["design"])
    timing = art.get("timing") or dict(layers=[layer.at*scene["duration"] for layer in design.layers],
                                       highlights=[], final=False, duration=scene["duration"])
    colors = CATALOG["palettes"][design.palette]
    entry, leave = AUTO[design.style]
    layers = []
    for layer, start in zip(design.layers, timing["layers"]):
        enter = layer.enter if layer.enter != "auto" else "draw" if layer.kind == "line" else entry
        layers.append(dict(kind=layer.kind, start=start, enter=enter, exit=leave if layer.exit == "auto" else layer.exit,
                           rotate=layer.rotate, depth=layer.depth, value=layer.value or 0, unit=layer.unit,
                           decimals=0 if layer.value is None or float(layer.value).is_integer() else 1))
    words = re.sub(r"[^\w\s-]", "", " ".join(w for w in design.highlight)) or design.headline
    index = scene.get("scene", 1)-1
    left, top, width, height = HEADLINE
    title = design.headline or ""
    size = 96 if len(title) <= 16 else 80 if len(title) <= 26 else 64
    headline = "".join(f"<span>{html.escape(word)}</span>" for word in title.split())
    rail = "".join(f'<span class="ed-pill">{html.escape(h["text"])}</span>' for h in timing["highlights"])
    palette = ";".join(f"--{name}:{value}" for name, value in colors.items() if name != "label")
    markup = (f'<div class="ed-world ed-{design.style}{" ed-three" if design.style == "three-d" else ""}" style="{palette}">'
              f'<div class="ed-cam">{_decorations(design, index, words.split()[0] if words else "")}'
              + "".join(_element(i, layer) for i, layer in enumerate(design.layers))
              + f'<div class="ed-head" style="left:{left}px;top:{top}px;width:{width}px;height:{height}px;font-size:{size}px">'
                f'{headline}</div>'
              + f'<div class="ed-rail" style="left:{RAIL[0]}px;top:{RAIL[1]}px;width:{RAIL[2]}px;height:{RAIL[3]}px">{rail}</div>'
              + '</div><div class="ed-veil"></div></div>')
    payload = dict(camera=design.camera, duration=scene["duration"], final=bool(timing.get("final")),
                   layers=layers, highlights=timing["highlights"])
    script = SCRIPT.replace("EDDESIGN", json.dumps(payload).replace("<", "\\u003c"))
    return CSS, markup, script


CHORDS = {"warm": [(261.63, 329.63, 392.0), (220.0, 261.63, 329.63), (174.61, 220.0, 261.63), (196.0, 246.94, 293.66)],
          "bright": [(293.66, 369.99, 440.0), (246.94, 293.66, 369.99), (196.0, 246.94, 293.66), (220.0, 277.18, 329.63)],
          "calm": [(220.0, 261.63, 329.63), (174.61, 220.0, 261.63), (261.63, 329.63, 392.0), (196.0, 246.94, 293.66)],
          "pulse": [(220.0, 261.63, 329.63), (196.0, 246.94, 293.66), (174.61, 220.0, 261.63), (164.81, 207.65, 246.94)]}


def expressions(durations, mood, highlights):
    """Deterministic aevalsrc expressions: chord bed with pulse, whooshes at cuts, ticks on highlights."""
    chords, start = [], 0
    for i, length in enumerate(durations):
        a, b, c = CHORDS[mood][i % 4]
        chords.append(f"between(t,{start:.3f},{start+length:.3f})*(sin(2*PI*{a}*t)+0.8*sin(2*PI*{b}*t)"
                      f"+0.6*sin(2*PI*{c}*t)+0.9*sin(PI*{a}*t/2))")
        start += length
    beat = 60/(104 if mood in {"pulse", "bright"} else 88)
    music = (f"0.05*({'+'.join(chords)})*(0.75+0.25*sin(2*PI*t/4))"
             f"+0.3*sin(2*PI*52*t)*exp(-16*mod(t,{beat:.4f}))"
             f"+0.05*(random(0)-0.5)*exp(-70*mod(t+{beat/2:.4f},{beat:.4f}))")
    cuts, effects = 0, []
    for length in durations[:-1]:
        cuts += length
        effects.append(f"0.6*(random(1)-0.5)*exp(-(t-{cuts:.3f})*(t-{cuts:.3f})/0.03)")
    effects += [f"0.22*sin(2*PI*1480*t)*exp(-38*max(t-{at:.3f},0))*gte(t,{at:.3f})" for at in highlights]
    return music, "+".join(effects) or "0"


def soundtrack(compiled, folder, cache, ffmpeg):
    """Audio Mixer input: adds music and effects layers unless the workflow imported its own."""
    layers = [layer for scene in compiled for layer in scene["layers"]]
    total = sum(scene["duration"] for scene in compiled)
    design = Design.model_validate(compiled[0]["illustration"]["design"])
    offset, ticks = 0, []
    for scene in compiled:
        ticks += [offset+h["start"] for h in scene["illustration"].get("timing", {}).get("highlights", [])]
        offset += scene["duration"]
    music, effects = expressions([s["duration"] for s in compiled], design.mood, ticks)
    tracks = []
    for role, expression, chain, gain in (
            ("music", music, f"lowpass=f=2600,aecho=0.8:0.5:70:0.2,afade=t=in:d=1.2,afade=t=out:st={total-2:.3f}:d=2", .5),
            ("effect", effects, "highpass=f=380,lowpass=f=7000", .55)):
        if any(layer["role"] == role for layer in layers):
            continue
        key = hashlib.sha256(json.dumps([role, expression, chain, total]).encode()).hexdigest()[:24]
        target = cache/f"{key}.wav"
        if not target.is_file():
            cache.mkdir(parents=True, exist_ok=True)
            partial = cache/f"{key}.partial.wav"
            run_command([ffmpeg, "-v", "error", "-y", "-f", "lavfi", "-i",
                         f"aevalsrc='{expression}':s=48000:d={total:.3f}", "-af", chain, "-ac", "2",
                         "-c:a", "pcm_s16le", str(partial)], folder, timeout=180)
            partial.replace(target)
        compiled[0]["layers"].append(dict(role=role, path=target, node=f"editorial-{role}", start=0, end=total,
                                          offset=0, gain=gain, fadeIn=0, fadeOut=0, generated=True))
        tracks.append(role)
    return tracks


def gate(compiled, settings):
    """Quality Gate before rendering: nothing is exported with missing parts."""
    problems = []
    if (settings.format, settings.resolution, settings.fps) != ("9:16", 1080, FPS):
        problems.append("Rolka wymaga 1080 × 1920 i 24 FPS.")
    frames = sum(scene["frames"] for scene in compiled)
    if frames != SECONDS*FPS:
        problems.append(f"Oś czasu ma {frames} klatek zamiast {SECONDS*FPS}.")
    for scene in compiled:
        art = scene.get("illustration") or {}
        if art.get("style") != "editorial" or not art.get("design"):
            problems.append(f"Scena {scene['id']}: brak kompozycji.")
            continue
        try:
            resolve(art["design"])
        except ValueError as exc:
            problems.append(f"Scena {scene['id']}: {exc}")
        if not any(layer["role"] == "voice" for layer in scene["layers"]):
            problems.append(f"Scena {scene['id']}: brak narracji.")
        check = scene.get("speechCheck") or {}
        if check.get("coverage") != 1 or not check.get("timingValid"):
            problems.append(f"Scena {scene['id']}: napisy bez wiarygodnej synchronizacji słów.")
    roles = {layer["role"] for scene in compiled for layer in scene["layers"]}
    if "music" not in roles:
        problems.append("Brak muzyki w tle.")
    if settings.captionStyle.position != "bottom" or settings.captionStyle.size > 6:
        problems.append("Napisy muszą leżeć w dolnej strefie bezpiecznej (rozmiar do 6 %).")
    if problems:
        raise ValueError("Eksport zablokowany: " + " ".join(problems))


def verify(path, ffprobe, folder, compiled):
    """Quality Gate after rendering: exact frames and codecs, else the MP4 is removed."""
    raw = run_command([ffprobe, "-v", "error", "-count_packets", "-show_entries",
                       "stream=codec_type,codec_name,width,height,r_frame_rate,nb_read_packets:format=duration",
                       "-of", "json", str(path)], folder, timeout=120)
    info = json.loads(raw)
    video = next((s for s in info["streams"] if s["codec_type"] == "video"), {})
    audio = next((s for s in info["streams"] if s["codec_type"] == "audio"), {})
    result = dict(width=video.get("width"), height=video.get("height"), fps=video.get("r_frame_rate"),
                  frames=int(video.get("nb_read_packets", 0)), video=video.get("codec_name"),
                  audio=audio.get("codec_name"), duration=round(float(info["format"]["duration"]), 3))
    expected = dict(width=WIDTH, height=HEIGHT, fps=f"{FPS}/1", frames=SECONDS*FPS, video="h264", audio="aac")
    wrong = [key for key, value in expected.items() if result[key] != value]
    if abs(result["duration"]-SECONDS) > .05:
        wrong.append("duration")
    if wrong:
        path.unlink(missing_ok=True)
        raise ValueError("Eksport zablokowany: FFprobe " + ", ".join(f"{k}={result.get(k)}" for k in wrong))
    timing = [scene["illustration"]["timing"] for scene in compiled]
    return dict(result, passed=True, safeZones=dict(headline=[HEADLINE[1], HEADLINE[1]+HEADLINE[3]],
                graphics=[GRAPHICS[1], GRAPHICS[1]+GRAPHICS[3]], captionsFrom=CAPTION_TOP),
                assets=[resolve(scene["illustration"]["design"]) for scene in compiled],
                highlights=[t["highlights"] for t in timing], unmatchedHighlights=[t["missing"] for t in timing],
                generatedAudio=sorted({l["role"] for s in compiled for l in s["layers"] if l.get("generated")}))
