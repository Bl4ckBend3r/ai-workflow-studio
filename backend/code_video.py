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
    theme: Literal["navy","dark"] = "navy"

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
const accent=spec.accent, white='#f9f8f2', navy='#102939', dark=spec.theme==='dark';
const bounce=q=>q<=0?0:1+2.2*(q-1)**3+1.2*(q-1)**2;
function label(text,x,y,size,color=white,width=430,glow=0){
  pen.font='bold '+size+'px Arial';pen.fillStyle=color;pen.textAlign='center';
  if(glow){pen.shadowColor=color;pen.shadowBlur=glow}
  pen.fillText(text,x,y,width);pen.shadowBlur=0
}
function box(x,y,w,h,r){pen.beginPath();pen.roundRect?pen.roundRect(x,y,w,h,r):pen.rect(x,y,w,h)}
function lines(words,size,width){
  pen.font='bold '+size+'px Arial';const rows=[''];
  words.forEach(w=>{const next=(rows[rows.length-1]+' '+w).trim();
    if(pen.measureText(next).width>width&&rows[rows.length-1])rows.push(w);else rows[rows.length-1]=next});
  return rows
}
function network(p){
  // Deterministic drifting nodes: every frame is a pure function of p, so seek() stays exact.
  const t=p*duration, dots=[];
  for(let i=0;i<22;i++){
    const a=Math.sin(i*12.9898)*43758.5453, b=Math.sin(i*78.233)*12345.678;
    dots.push([(a-Math.floor(a))*540+Math.sin(t*.35+i)*14,(b-Math.floor(b))*960+Math.cos(t*.3+i*1.7)*14])
  }
  pen.lineWidth=1;
  dots.forEach((d,i)=>dots.slice(i+1).forEach(e=>{const g=Math.hypot(d[0]-e[0],d[1]-e[1]);
    if(g<130){pen.strokeStyle=accent+(Math.round((1-g/130)*40)+16).toString(16).padStart(2,'0');
      pen.beginPath();pen.moveTo(d[0],d[1]);pen.lineTo(e[0],e[1]);pen.stroke()}}));
  dots.forEach((d,i)=>{pen.fillStyle=accent+'66';pen.beginPath();pen.arc(d[0],d[1],1.6+(i%3)*.6,0,6.3);pen.fill()})
}
function panel(p){
  pen.setTransform(2,0,0,2,0,0);pen.clearRect(0,0,540,960);
  const ramp=pen.createLinearGradient(0,0,540,960);
  ramp.addColorStop(0,dark?'#0b1020':'#1c5162');ramp.addColorStop(1,dark?'#03040a':navy);
  pen.fillStyle=ramp;pen.fillRect(0,0,540,960);
  if(dark){
    const glow=pen.createRadialGradient(270,470,0,270,470,430);
    glow.addColorStop(0,accent+'26');glow.addColorStop(1,accent+'00');
    pen.fillStyle=glow;pen.fillRect(0,0,540,960);
    pen.strokeStyle='#ffffff0a';pen.lineWidth=1;
    for(let g=0;g<=540;g+=45){pen.beginPath();pen.moveTo(g,0);pen.lineTo(g,960);pen.stroke()}
    for(let g=0;g<=960;g+=45){pen.beginPath();pen.moveTo(0,g);pen.lineTo(540,g);pen.stroke()}
    network(p)
  }
  if(spec.kind!=='motion'){
    const q=progress(p,0,.12);
    pen.save();pen.globalAlpha=q;label(spec.title,270,173+18*(1-q),35,white,460,dark?12:0);
    pen.fillStyle=accent;box(270-60*q,190,120*q,4,2);pen.fill();pen.restore()
  }
}
function progress(p,start,span){return ease(clamp((p-start)/span))}
function art(p){
  if(spec.kind!=='image')panel(p);
  // Slow camera push gives depth without moving text out of the safe zone.
  const z=1+.035*p;pen.save();pen.translate(270,480);pen.scale(z,z);pen.translate(-270,-480);
  draw(p);pen.restore()
}
"""

COMPONENTS = {
    "kinetic": """
function draw(p){
  const words=spec.words, size=Math.min(60,560/Math.max(5,words.length)+14), rows=[[]];
  pen.font='bold '+size+'px Arial';
  words.forEach(w=>{const row=rows[rows.length-1];
    if(row.length&&pen.measureText(row.concat(w).join(' ')).width>430)rows.push([w]);else row.push(w)});
  let n=0;const top=470-(rows.length-1)*size*.62;
  rows.forEach((row,r)=>{
    const total=pen.measureText(row.join(' ')).width;let x=270-total/2;
    row.forEach(word=>{
      const q=clamp((p-n/words.length*.55)/.12), s=bounce(q), w=pen.measureText(word).width, hot=n%3===0;
      pen.save();pen.globalAlpha=clamp(q*2);pen.translate(x+w/2,top+r*size*1.24);pen.scale(s,s);
      pen.font='bold '+size+'px Arial';pen.textAlign='center';pen.fillStyle=hot?accent:white;
      if(hot){pen.shadowColor=accent;pen.shadowBlur=18}
      pen.fillText(word,0,0);pen.restore();
      x+=w+pen.measureText(' ').width;n++
    })
  })
}
""",
    "statistics": """
function draw(p){
  spec.bars.forEach((bar,i)=>{
    const q=progress(p,.08+i*.1,.38), y=300+i*112, a=clamp((p-.04-i*.1)/.08);
    pen.save();pen.globalAlpha=a;pen.translate(-30*(1-a),0);
    pen.fillStyle='#ffffff10';box(48,y-42,444,92,16);pen.fill();
    pen.textAlign='left';pen.font='bold 25px Arial';pen.fillStyle=white;pen.fillText(bar.label,72,y);
    pen.textAlign='right';pen.font='bold 36px Arial';pen.fillStyle=accent;pen.shadowColor=accent;pen.shadowBlur=14;
    pen.fillText(Math.round(q*bar.value)+'%',468,y+2);pen.shadowBlur=0;
    pen.fillStyle='#ffffff1c';box(72,y+18,396,14,7);pen.fill();
    const fill=pen.createLinearGradient(72,0,468,0);fill.addColorStop(0,accent+'88');fill.addColorStop(1,accent);
    pen.fillStyle=fill;pen.shadowColor=accent;pen.shadowBlur=16;box(72,y+18,Math.max(14,396*q*bar.value/100),14,7);pen.fill();
    pen.restore()
  })
}
""",
    "motion": """
function draw(p){
  const t=progress(p,.02,.4), s=bounce(clamp((p-.02)/.3));
  pen.save();pen.translate(270,400);pen.rotate(-.12*(1-t));pen.scale(.85+.15*s,.85+.15*s);
  pen.shadowColor=accent;pen.shadowBlur=30*t;pen.fillStyle=accent;box(-210,-96,420*t,192,26);pen.fill();pen.shadowBlur=0;
  pen.beginPath();box(-210,-96,420*t,192,26);pen.clip();
  label(spec.title,0,16,54,navy,370);pen.restore();
  pen.strokeStyle=accent+'55';pen.lineWidth=2;
  for(let k=0;k<3;k++){const r=150+k*36+((p*duration*30+k*25)%60);
    pen.globalAlpha=clamp(t)*(1-(r-150)/170);pen.beginPath();pen.arc(270,400,r,0,6.3);pen.stroke()}
  pen.globalAlpha=1;
  lines(spec.words,34,420).forEach((row,i)=>{
    const q=progress(p,.25+i*.08,.18);
    pen.save();pen.globalAlpha=q;label(row,270,640+i*48+24*(1-q),34,white,440);pen.restore()
  })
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
  const count=spec.steps.length, gap=Math.min(118,440/count), top=300, t=p*duration;
  spec.steps.forEach((step,i)=>{
    const y=top+i*gap, q=progress(p,i/count*.6,.16), s=bounce(clamp((p-i/count*.6)/.16));
    if(i){
      const l=progress(p,i/count*.6-.06,.08), y0=y-gap+32, y1=y-32;
      pen.strokeStyle=accent+'aa';pen.lineWidth=3;pen.beginPath();pen.moveTo(270,y0);pen.lineTo(270,y0+(y1-y0)*l);pen.stroke();
      if(l>=1){const f=((t*.9+i*.37)%1);pen.fillStyle=white;pen.shadowColor=accent;pen.shadowBlur=14;
        pen.beginPath();pen.arc(270,y0+(y1-y0)*f,4.5,0,6.3);pen.fill();pen.shadowBlur=0}
    }
    pen.save();pen.globalAlpha=clamp(q*1.5);pen.translate(270,y);pen.scale(s,s);
    pen.fillStyle=dark?'#0f1a2ecc':'#ffffff22';box(-205,-30,410,60,16);pen.fill();
    pen.strokeStyle=accent;pen.lineWidth=2;pen.shadowColor=accent;pen.shadowBlur=16;box(-205,-30,410,60,16);pen.stroke();pen.shadowBlur=0;
    pen.fillStyle=accent;pen.beginPath();pen.arc(-172,0,15,0,6.3);pen.fill();
    pen.font='bold 17px Arial';pen.textAlign='center';pen.fillStyle=navy;pen.fillText(i+1,-172,6);
    label(step,14,9,27,white,330);pen.restore()
  })
}
""",
}
