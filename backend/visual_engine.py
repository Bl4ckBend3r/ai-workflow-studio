"""Validated per-scene controls and deterministic template selection."""
import json
import re
from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

CATALOG = json.loads(Path(__file__).with_name("visual_catalog.json").read_text(encoding="utf-8"))
TEMPLATES = CATALOG["templates"]


class Bar(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    label: Annotated[str, StringConstraints(min_length=1,max_length=45)]
    value: float = Field(ge=0,le=100,allow_inf_nan=False)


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


def resolve(options, text, prompt=""):
    template = options.template
    if template=="auto":
        template = options.suggestion or automatic(text,prompt,options.bars)
    controls = {key:getattr(options,key) or TEMPLATES[template][key] for key in
                ("easing","camera","overlay","typography","palette","transition")}
    return dict(template=template,bars=[bar.model_dump() for bar in options.bars],**controls)
