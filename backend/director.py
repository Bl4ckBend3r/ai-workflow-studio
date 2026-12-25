"""Shot planning and continuity, independent of the narration clock."""
from copy import deepcopy
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from backend import visual_engine


class Shot(BaseModel):
    model_config = ConfigDict(extra="forbid",allow_inf_nan=False)
    size: Literal["wide","medium","close","macro","aerial"] = "medium"
    renderer: Literal["auto","hyperframes-2","remotion","blender","ffmpeg"] = "auto"
    move: Literal["auto","hold","pan","tilt","track","orbit","follow"] = "auto"
    transition: Literal["cut","match","crossfade"] = "cut"
    weight: float = Field(default=1,ge=.1,le=10)
    reference: str | None = Field(default=None,pattern=r"^[a-zA-Z0-9_-]{1,80}$")
    foreground: str | None = Field(default=None,pattern=r"^[a-zA-Z0-9_-]{1,80}$")
    offset: float = Field(default=0,ge=0,le=600)
    focusX: float = Field(default=.5,ge=0,le=1)
    focusY: float = Field(default=.5,ge=0,le=1)
    action: Literal["auto","none","drift","fall","rise","orbit"] = "auto"


class Direction(BaseModel):
    model_config = ConfigDict(extra="forbid")
    profile: Literal["natural","warm","cool","noir"] = "natural"
    shots: list[Shot] = Field(min_length=1,max_length=8)


PROFILES = {
    "natural":"contrast(1.04) saturate(1.05)",
    "warm":"sepia(.14) saturate(1.14) contrast(1.06)",
    "cool":"hue-rotate(7deg) saturate(.86) contrast(1.08)",
    "noir":"grayscale(1) contrast(1.22)",
}
SCALES = {"wide":1.02,"medium":1.16,"close":1.46,"macro":2.1,"aerial":1.08}


def frame_counts(total, shots):
    if total<len(shots):
        raise ValueError("Za mało klatek dla liczby ujęć.")
    weights = [shot.weight for shot in shots]
    last = 0
    counts = []
    for i in range(len(shots)):
        end = i+1+round((total-len(shots))*sum(weights[:i+1])/sum(weights))
        counts.append(end-last)
        last = end
    return counts


def camera(shot, scene, prior):
    move = shot.move
    if move=="auto":
        move = {"wide":"pan","medium":"track","close":"follow","macro":"hold","aerial":"tilt"}[shot.size]
    scale = SCALES[shot.size]
    # A dedicated detail plate is already framed. Avoid magnifying its pixels twice.
    if shot.reference and shot.size=="macro":
        scale = 1.12
    if move!="hold":
        scale = max(scale,1.12)
    x = (.5-shot.focusX)*(scale-1)*100
    y = (.5-shot.focusY)*(scale-1)*100
    dx,dy = {"pan":(3,0),"tilt":(0,5),"track":(-4,0),"follow":(0,-3),
             "orbit":(3,1),"hold":(0,0)}[move]
    limit = (scale-1)*50
    def key(at,sign):
        return dict(at=at,scale=scale,x=max(-limit,min(limit,x+sign*dx)),y=max(-limit,min(limit,y+sign*dy)),
                    rotation=sign*1.5 if move=="orbit" else 0)
    keys = [key(0,-1),key(1,1)]
    if prior and shot.transition=="match":
        # Match the point of interest, retaining the new lens and framing.
        old = prior["focus"]
        keys[0]["x"] = (.5-old[0])*(scale-1)*100
        keys[0]["y"] = (.5-old[1])*(scale-1)*100
    action = shot.action
    if action=="auto":
        action = "fall" if scene.get("subject")=="leaf" and shot.size in {"wide","aerial"} else "drift"
    return dict(size=shot.size,move=move,focus=[shot.focusX,shot.focusY],keys=keys,action=action)


def expand(compiled, scenes, fps, references):
    """Keep the original audio, subtitle and QC timeline intact."""
    result = []
    for parent,source in zip(compiled,scenes):
        if not source.direction:
            result.append(dict(parent,scene=len(result)+1,parent=parent["id"]))
            continue
        direction = source.direction
        counts = frame_counts(parent["frames"],direction.shots)
        cursor = 0
        for index,(shot,frames) in enumerate(zip(direction.shots,counts),1):
            part = deepcopy(parent)
            part.update(scene=len(result)+1,frames=frames,duration=frames/fps,parent=parent["id"],shot=index,
                        transition=shot.transition,captions=[])
            prior = result[-1].get("direction") if result else None
            details = camera(shot,parent,prior)
            details.update(profile=direction.profile,phase=cursor/parent["frames"],span=frames/parent["frames"])
            part["direction"] = details
            visual = part["visual"]
            visual["overlay"] = "bars" if visual["bars"] else "none"
            renderer = shot.renderer if shot.renderer!="auto" else visual.get("renderer","hyperframes-2")
            if renderer in ("classic","auto"):
                renderer="hyperframes-2"
            visual["renderer"] = renderer
            if renderer=="blender":
                kind = parent.get("subject") or ("chart" if visual["bars"] else "product")
                if kind=="product" and not shot.reference and not any(l["role"]=="image" for l in parent["layers"]):
                    raise ValueError("Ujęcie Blender wymaga obiektu, danych lub obrazu produktu.")
                visual.setdefault("blender",visual_engine.BlenderOptions(template=kind,samples=1).model_dump())
            else:
                visual.pop("blender",None)
            if renderer!="ffmpeg":
                visual.setdefault("motion",{})["media"] = visual_engine.Motion(keyframes=details["keys"]).model_dump()
                visual.setdefault("safeZones",True)
                visual.setdefault("counter",None)
                visual.setdefault("treatment",dict(mask="full",gradient="shade",shadow="soft",parallax=0))
            layers = [layer for layer in part["layers"] if layer["role"] in {"image","video"}]
            if not shot.reference:
                # Selective I2V clips cover only part of the parent scene.
                video = next((l for l in layers if l["role"]=="video"),None)
                still = next((l for l in layers if l["role"]=="image" and not l.get("graphic")),None)
                if video and still:
                    fits = video["offset"]+(cursor+frames)/fps <= video["length"]+.04
                    layers = [video if fits else still] + [l for l in layers if l.get("graphic")]
            if shot.reference:
                layers = [references[shot.reference]]
                visual.pop("composition",None)
                part.pop("productionMode",None)
                if renderer!="blender":
                    visual.update(overlay="none",bars=[],counter=None)
            if shot.foreground:
                layers.append(dict(references[shot.foreground],graphic=True))
            part["layers"] = []
            for layer in layers:
                layer = dict(layer,start=0,end=frames/fps)
                if layer["role"]=="video":
                    layer["offset"] = shot.offset if shot.reference else layer["offset"]+cursor/fps
                    if layer["offset"]+layer["end"]>layer["length"]+.04 and not (
                            part.get("productionMode")=="generative" and not shot.reference):
                        raise ValueError(f"Ujęcie {index}: materiał wideo jest za krótki.")
                part["layers"].append(layer)
            if not layers and not visual.get("composition") and renderer!="blender" and not visual["bars"]:
                raise ValueError("Ujęcie wymaga materiału referencyjnego lub kompozycji.")
            if not layers and renderer=="blender" and not visual.get("composition") and not visual["bars"]:
                part.update(productionMode="3d",subject=visual["blender"]["template"])
            if renderer=="ffmpeg" and not layers:
                raise ValueError("FFmpeg wymaga obrazu lub filmu.")
            if renderer=="blender" and visual["blender"]["template"]=="product" and not any(
                    l["role"]=="image" and not l.get("graphic") for l in layers):
                raise ValueError("Model produktu wymaga obrazu.")
            if layers and not visual.get("composition") and not visual["bars"]:
                if part.get("productionMode") in {"motion","whiteboard","2d"}:
                    part.pop("productionMode")
            if renderer=="blender" and visual["blender"]["template"] in {"abstract","typography"}:
                raise ValueError("Wybierz obiekt 3D, wykres lub obraz produktu.")
            if renderer=="blender" and not layers and visual["blender"]["template"]=="chart" and not visual["bars"]:
                raise ValueError("Wykres wymaga danych.")
            result.append(part)
            cursor += frames
    return result


def treatment(scene):
    """Apply the same grade and object clock to both browser renderers."""
    import json
    direction = scene["direction"]
    css = "main{filter:"+PROFILES[direction["profile"]]+"}main .timeline-graphic{z-index:3}"
    leaves = direction["action"]=="fall" and scene.get("subject")=="leaf" and not scene["visual"].get("composition") and not any(
        layer.get("graphic") for layer in scene["layers"])
    markup = '<canvas id="wind" width="540" height="960" style="position:absolute;inset:0;width:100%;height:100%;pointer-events:none"></canvas>' if leaves else ""
    script = "const shot="+json.dumps(direction)+";\n"+"""
    function directShot(t){
      const p=clamp(t/duration), q=shot.phase+p*shot.span, angle=q*Math.PI*2;
      const foreground=document.querySelector('.timeline-graphic');
      if(foreground && shot.action!=='none'){
        const x=shot.action==='orbit'?24*Math.sin(angle):32*(q-.5);
        const y=shot.action==='fall'?85*(q-.5):shot.action==='rise'?85*(.5-q):8*Math.cos(angle);
        foreground.style.transform='translate('+x+'%,'+y+'%) rotate('+(12*Math.sin(angle))+'deg)';
      }
      const background=document.querySelector('.media:not(.timeline-graphic)');
      if(background && shot.size==='aerial'){
        background.style.transform+=' perspective(1400px) rotateX('+(9-5*p)+'deg) scale(1.14)';
      }
      const canvas=document.querySelector('#wind');
      if(!canvas)return;
      const g=canvas.getContext('2d');
      g.clearRect(0,0,540,960);
      const blade=new Path2D('M0 26L-8 12 -23 10 -16 3 -27 -12 -10 -10 -5 -24 0 -18 6 -26 10 -10 26 -13 17 2 24 10 8 12Z');
      for(let i=0;i<7;i++){
        const h=(i*.39+q*1.65)%1, a=angle*2+i*4, z=.28+(i%3)*.17;
        g.save();
        g.translate(72*i+50+38*Math.sin(a),h*1120-80);
        g.rotate(a*.36);g.scale(z,z*(.3+.7*Math.cos(a)**2));
        g.globalAlpha=.88;g.shadowColor='#210d0470';g.shadowBlur=6;
        const light=g.createLinearGradient(-24,0,24,0);
        light.addColorStop(0,'#74260e');light.addColorStop(.55,i%2?'#e78727':'#c53c17');light.addColorStop(1,'#ffb84c');
        g.fillStyle=light;g.fill(blade);
        g.strokeStyle='#6b290f';g.lineWidth=1.5;g.stroke(new Path2D('M0 -16L0 34M0 9L-17 -6M0 9L16 -6'));
        g.restore();
      }
    }
    """
    return css,markup,script
