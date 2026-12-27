"""Declarative scene parameters and fixed, seekable animation components."""
import json
import hashlib
import shutil
import tempfile
from pathlib import Path
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator

from backend import visual_engine


def image(root, component):
    from backend import media
    path,record = media.find(root,component.asset)
    if record["type"]!="image" or path.suffix not in (".png",".jpg",".jpeg",".webp") or path.resolve()!=path:
        raise ValueError("Wybierz lokalny obraz PNG, JPEG lub WebP.")
    return path


def voice_keys(lines,voice):
    from backend import narration
    from backend.reel import fingerprint
    binary,model = narration.piper_runtime(voice.piperVoice)
    known = {}
    version = [fingerprint(p,known) for p in (binary,model,model.with_suffix(".onnx.json"),Path(narration.__file__))]
    return [hashlib.sha256(json.dumps([line,voice.model_dump(),version],sort_keys=True).encode()).hexdigest()
            for line in lines]


def cached_speech(root,folder,lines,voice,reference):
    from backend import narration, resource_manager
    engine = narration.provider(voice,"pl-PL")
    if engine!="piper":
        return narration.synthesize(folder,lines,"pl-PL",voice,reference=reference)
    cache = root/"cache"/"code-voice"
    cache.mkdir(parents=True,exist_ok=True)
    audio = folder/"narration"
    audio.mkdir(parents=True,exist_ok=True)
    tracks = []
    for i,(line,key) in enumerate(zip(lines,voice_keys(lines,voice))):
        stored = cache/(key+".wav")
        if stored.is_file() and stored.resolve()==stored:
            resource_manager.hit("voice")
        else:
            with tempfile.TemporaryDirectory(dir=cache) as tmp:
                path, = narration.synthesize(Path(tmp),[line],"pl-PL",voice)
                path.replace(stored)
        target = audio/f"scene-{i:02}.wav"
        shutil.copyfile(stored,target)
        tracks.append(target)
    return tracks


class Component(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["auto","kinetic","statistics","motion","image","diagram"] = "auto"
    title: str = Field(default="",max_length=80)
    bars: list[visual_engine.Bar] = Field(default_factory=list,max_length=4)
    steps: list[str] = Field(default_factory=list,max_length=4)
    asset: str | None = Field(default=None,pattern=r"^[a-f0-9]{32}$")
    accent: str = Field(default="#ffcb64",pattern=r"^#[a-fA-F0-9]{6}$")

    @model_validator(mode="after")
    def validate_component(self):
        if any(not x.strip() or len(x)>40 for x in self.steps):
            raise ValueError("Etap diagramu wymaga etykiety do 40 znaków.")
        if self.kind=="image" and not self.asset:
            raise ValueError("Wybierz obraz do opowieści.")
        if self.kind=="statistics" and not self.bars:
            raise ValueError("Dodaj co najmniej jedną wartość procentową.")
        if self.kind=="diagram" and len(self.steps)<2:
            raise ValueError("Podaj co najmniej dwa etapy diagramu.")
        return self

    def resolve(self, text):
        if self.kind!="auto":
            return self.kind
        if self.asset:
            return "image"
        if self.bars:
            return "statistics"
        if len(self.steps)>=2:
            return "diagram"
        return "kinetic" if len(text.split())<=6 else "motion"


class PlannedScene(BaseModel):
    model_config = ConfigDict(extra="forbid",str_strip_whitespace=True)
    narration: str = Field(min_length=1,max_length=240)
    title: str = Field(min_length=1,max_length=64)
    steps: list[str] = Field(default_factory=list,max_length=4)
    bars: list[visual_engine.Bar] = Field(default_factory=list,max_length=4)


def validated_plan(raw, count):
    data = json.loads(raw)
    if not isinstance(data,dict) or set(data)!={"scenes"} or not isinstance(data["scenes"],list) or len(data["scenes"])!=count:
        raise ValueError("Plan musi zawierać wyłącznie listę scen.")
    entries = []
    for row in data["scenes"]:
        scene = PlannedScene.model_validate(row)
        params = Component(title=scene.title,steps=scene.steps,bars=scene.bars)
        entries.append(dict(text=scene.narration,illustration=dict(code=params.model_dump())))
    return entries


def compose(scene):
    params = Component.model_validate(scene["illustration"]["code"])
    text = scene["story"]
    kind = params.resolve(text)
    payload = dict(params.model_dump(),kind=kind,title=params.title or text[:80],
                   words=text.split()[:16],beat=scene.get("beat"))
    data = json.dumps(payload,ensure_ascii=False).replace("<","\\u003c")
    css = """.code-stage{position:absolute;inset:0;width:100%;height:100%;z-index:4}
    main .overlay,main .frame{display:none}main .media{object-fit:cover}"""
    markup = '<canvas class="code-stage" width="1080" height="1920"></canvas>'
    return css,markup,"const spec="+data+";\n"+COMMON+COMPONENTS[kind]


COMMON = """
const pen=document.querySelector('.code-stage').getContext('2d');
const accent=spec.accent, white='#f9f8f2', navy='#102939';
function label(text,x,y,size,color=white,width=430){
  pen.font='bold '+size+'px Arial';pen.fillStyle=color;pen.textAlign='center';
  pen.fillText(text,x,y,width)
}
function panel(p){
  pen.setTransform(2,0,0,2,0,0);pen.clearRect(0,0,540,960);
  const ramp=pen.createLinearGradient(0,0,540,960);
  ramp.addColorStop(0,'#1c5162');ramp.addColorStop(1,navy);
  pen.fillStyle=ramp;pen.fillRect(0,0,540,960);
  if(spec.kind!=='motion')label(spec.title,270,173,35,white)
}
function progress(p,start,span){return ease(clamp((p-start)/span))}
function art(p){
  if(spec.kind!=='image')panel(p);
  draw(p)
}
"""

COMPONENTS = {
    "kinetic": """
function draw(p){
  const words=spec.words, spacing=Math.min(77,410/words.length);
  words.forEach((word,i)=>{
    const reveal=progress(p,i/words.length*.62,.18);
    pen.save();pen.globalAlpha=reveal;
    label(word,270,460+(i-(words.length-1)/2)*spacing+52*(1-reveal),Math.min(64,spacing*.85),i%2?white:accent);
    pen.restore()
  })
}
""",
    "statistics": """
function draw(p){
  spec.bars.forEach((bar,i)=>{
    const q=progress(p,.06+i*.13,.43), y=320+i*102;
    label(bar.label,165,y,26,white,206);
    label(Math.round(q*bar.value)+'%',436,y,38,accent,130);
    pen.fillStyle='#ffffff2a';pen.fillRect(62,y+19,416,17);
    pen.fillStyle=accent;pen.fillRect(62,y+19,q*bar.value*4.16,17)
  })
}
""",
    "motion": """
function draw(p){
  const t=progress(p,.04,.65);
  pen.save();pen.translate(270,460);pen.rotate(-.16*(1-t));
  pen.fillStyle=accent;pen.fillRect(-202,-100,404*t,200);
  pen.beginPath();pen.rect(-202,-100,404*t,200);pen.clip();
  label(spec.title,0,16,50,navy,366);pen.restore();
  const words=spec.words;
  label(words.join(' '),270,630+50*(1-t),31,white)
}
""",
    "image": """
function draw(p){
  pen.setTransform(2,0,0,2,0,0);pen.clearRect(0,0,540,960);
  const ramp=pen.createLinearGradient(0,0,0,960);
  ramp.addColorStop(0,'#071a27df');ramp.addColorStop(.4,'#071a2700');ramp.addColorStop(1,'#071a27cc');
  pen.fillStyle=ramp;pen.fillRect(0,0,540,960);
  label(spec.title,270,164+36*(1-progress(p,0,.2)),46,white)
}
""",
    "diagram": """
function draw(p){
  const count=spec.steps.length;
  spec.steps.forEach((step,i)=>{
    const y=320+i*104,q=progress(p,i/count*.72,.19);
    if(i){
      pen.strokeStyle=accent;pen.lineWidth=4;pen.beginPath();pen.moveTo(270,y-76);
      pen.lineTo(270,y-76+44*q);pen.stroke()
    }
    pen.save();pen.globalAlpha=q;
    pen.fillStyle=i%2?white:accent;pen.fillRect(65,y-32,410,60);
    label(step,270,y+7,27,navy,360);pen.restore()
  })
}
""",
}
