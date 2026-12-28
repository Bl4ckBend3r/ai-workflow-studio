"""Declarative scene parameters and fixed, seekable animation components."""
import functools
import json
import re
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
    known = {}
    if voice.provider=="canora":
        from backend import canora
        # Canora weights are pinned by revision and checksum; the adapter files cover its settings.
        files = [Path(canora.__file__),Path(canora.__file__).with_name("canora_worker.py")]
    else:
        binary,model = narration.piper_runtime(voice.piperVoice)
        files = [binary,model,model.with_suffix(".onnx.json")]
    version = [fingerprint(p,known) for p in (*files,Path(narration.__file__))]
    return [hashlib.sha256(json.dumps([line,voice.model_dump(),version],sort_keys=True).encode()).hexdigest()
            for line in lines]


def cached_speech(root,folder,lines,voice,reference):
    from backend import narration, resource_manager
    engine = narration.provider(voice,"pl-PL")
    if engine not in ("piper","canora"):
        return narration.synthesize(folder,lines,"pl-PL",voice,reference=reference)
    cache = root/"cache"/"code-voice"
    cache.mkdir(parents=True,exist_ok=True)
    audio = folder/"narration"
    audio.mkdir(parents=True,exist_ok=True)
    keys = voice_keys(lines,voice)
    stored = [cache/(key+".wav") for key in keys]
    missing = [i for i,path in enumerate(stored) if not (path.is_file() and path.resolve()==path)]
    for _ in range(len(lines)-len(missing)):
        resource_manager.hit("voice")
    if missing:
        # One call per changed set: Canora loads its model once for all missing lines.
        with tempfile.TemporaryDirectory(dir=cache) as tmp:
            for i,path in zip(missing,narration.synthesize(Path(tmp),[lines[i] for i in missing],"pl-PL",voice)):
                path.replace(stored[i])
    tracks = []
    for i,path in enumerate(stored):
        target = audio/f"scene-{i:02}.wav"
        shutil.copyfile(path,target)
        tracks.append(target)
    return tracks


HAND = "'Ink Free','Segoe Print',cursive"
BOLD = "'Arial Black','Segoe UI Black',Arial"
# Template Engine: each style is a fixed palette, type pair, ornament layer and default effect set.
STYLES = {
    "dark-red": dict(label="Dark Red Creator", bg=["#000000","#1c0306"], fg="#ffffff", ink="#ffffff", accent="#ff2a2a",
                     font=BOLD, weight="900", hand=HAND, decor="circles",
                     effects=["spring","underline","particles","glow","shake","zoom"]),
    "minimal": dict(label="Minimal Premium", bg=["#f4f1ea","#e6e0d3"], fg="#161616", ink="#f4f1ea", accent="#a8834a",
                    font="Georgia,serif", weight="700", hand="Georgia,serif", decor="lines", effects=["blur","zoom"]),
    "neon": dict(label="Tech Neon", bg=["#05010f","#16002e"], fg="#eafcff", ink="#05010f", accent="#00f0ff",
                 font="Consolas,monospace", weight="700", hand="Consolas,monospace", decor="grid",
                 effects=["glow","gradient","particles","blur"]),
    "edu": dict(label="Educational Motion", bg=["#17366a","#0b1c38"], fg="#ffffff", ink="#17366a", accent="#ffd23f",
                font="'Segoe UI',Arial", weight="800", hand="'Segoe Print','Ink Free',cursive", decor="shapes",
                effects=["spring","underline","zoom"]),
    "cinematic": dict(label="Cinematic Storytelling", bg=["#101215","#040506"], fg="#f3ede2", ink="#101215",
                      accent="#ffb36b", font="Georgia,serif", weight="700", hand="Georgia,serif", decor="letterbox",
                      effects=["parallax","blur","zoom","particles"]),
}
FONTS = {"bold":BOLD, "serif":"Georgia,serif", "mono":"Consolas,monospace", "hand":HAND}
# Animated SVG: fixed 24x24 path data drawn with a moving dash. Scene data only picks a name.
ICONS = {
    "bolt": "M13 2 L4 14 H11 L10 22 L20 9 H13 Z",
    "check": "M4 12.5 L9.5 18 L20.5 6",
    "heart": "M12 21 C5 15 2 11 2 7.5 C2 4.5 4.5 2.5 7.2 2.5 C9.2 2.5 11 3.7 12 5.5 C13 3.7 14.8 2.5 16.8 2.5 "
             "C19.5 2.5 22 4.5 22 7.5 C22 11 19 15 12 21 Z",
    "idea": "M9 18 H15 M10 21 H14 M12 3 C8 3 5.5 6 5.5 9.3 C5.5 11.8 7 13.4 8.5 14.6 V16 H15.5 V14.6 "
            "C17 13.4 18.5 11.8 18.5 9.3 C18.5 6 16 3 12 3 Z",
    "rocket": "M12 2 C16 5 17 10 15.5 15 H8.5 C7 10 8 5 12 2 Z M9 15 L6 19.5 L9.6 18.2 M15 15 L18 19.5 L14.4 18.2",
    "clock": "M12 3 A9 9 0 1 0 12.01 3 Z M12 7 V12 L15.5 14.5",
    "star": "M12 2.5 L14.9 8.6 L21.5 9.4 L16.6 13.9 L17.9 20.5 L12 17.2 L6.1 20.5 L7.4 13.9 L2.5 9.4 L9.1 8.6 Z",
    "chart": "M3 21 H21 M6 17 V12 M11 17 V7 M16 17 V10 M4 9 L10 5 L14 8 L20 3",
}
Effect = Literal["spring","blur","underline","zoom","parallax","shake","glow","gradient","particles"]


BLOCKS = Path(__file__).with_name("hf_blocks")
# Vendored HyperFrames registry primitives (Apache-2.0); GSAP from the HyperFrames CLI vendor folder.
TEXT_BLOCKS = ("headline-slam","per-word-rise","marker-highlight")
BLOCK_NAMES = ["headline-slam","per-word-rise","marker-highlight","count-up","chart-story","constellation-hub"]


@functools.cache
def block_source(name):
    page = (BLOCKS/f"{name}.html").read_text(encoding="utf-8")
    inner = re.search(r"<template>(.*)</template>",page,re.S).group(1)
    # The scene owns timing: HyperFrames would hide inner clips after their own data-duration.
    inner = re.sub(r'\sdata-(?:composition-id|start|duration|track-index|fps)="[^"]*"',"",inner)
    return re.sub(r"<script>(.*?)</script>","",inner,flags=re.S), re.findall(r"<script>(.*?)</script>",inner,re.S)


def block_vars(params, text):
    words = text.split()
    title = params.title or text[:80]
    longest = max(title.split(),key=len,default="")
    return {
        "headline-slam": dict(text=title,accent_word_index=0),
        "per-word-rise": dict(text=" ".join(words[:16]),split="word"),
        "marker-highlight": dict(text=title,emphasis_word=longest.strip(".,!?:;"),
                                 style="circle" if params.style=="dark-red" else "highlight",draw_at=1.2),
        "count-up": dict(start=0,end=params.number,suffix=params.unit,
                         glow="glow" in (params.effects or (STYLES.get(params.style) or {}).get("effects",[]))),
        "chart-story": dict(type="bars",data=", ".join(f"{b.value:g}" for b in params.bars),
                            labels=", ".join(b.label for b in params.bars),unit=params.unit or "%",
                            emphasize=len(params.bars)-1),
        "constellation-hub": dict(hub_label=title if len(title)<=12 else max(title.split(),key=len)[:12],
                                  nodes=",".join(params.steps)),
    }[params.block] | dict(accent="green",exit="none")


class Component(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["auto","kinetic","statistics","motion","image","diagram",
                  "reveal","counter","chart","mockup","character","svg","block"] = "auto"
    block: Literal[tuple(BLOCK_NAMES)] = "headline-slam"
    title: str = Field(default="",max_length=80)
    bars: list[visual_engine.Bar] = Field(default_factory=list,max_length=4)
    steps: list[str] = Field(default_factory=list,max_length=4)
    asset: str | None = Field(default=None,pattern=r"^[a-f0-9]{32}$")
    accent: str = Field(default="#ffcb64",pattern=r"^#[a-fA-F0-9]{6}$")
    theme: Literal["navy","dark"] = "navy"
    style: Literal["custom","dark-red","minimal","neon","edu","cinematic"] = "custom"
    effects: list[Effect] | None = Field(default=None,max_length=9)
    intensity: float = Field(default=1,ge=0,le=2,allow_inf_nan=False)
    font: Literal["style","bold","serif","mono","hand"] = "style"
    number: float = Field(default=0,ge=0,le=1e9,allow_inf_nan=False)
    unit: str = Field(default="",max_length=6)
    icon: Literal["bolt","check","heart","idea","rocket","clock","star","chart"] = "bolt"

    @model_validator(mode="after")
    def validate_component(self):
        if any(not x.strip() or len(x)>40 for x in self.steps):
            raise ValueError("Etap diagramu wymaga etykiety do 40 znaków.")
        if self.kind=="image" and not self.asset:
            raise ValueError("Wybierz obraz do opowieści.")
        if self.kind=="character" and not self.asset:
            raise ValueError("Wybierz postać PNG z przezroczystym tłem.")
        if self.kind=="counter" and not self.number:
            raise ValueError("Podaj liczbę licznika.")
        if self.kind=="chart" and len(self.bars)<2:
            raise ValueError("Wykres wymaga co najmniej dwóch wartości.")
        if self.kind=="statistics" and not self.bars:
            raise ValueError("Dodaj co najmniej jedną wartość procentową.")
        if self.kind=="block" and self.block=="count-up" and not self.number:
            raise ValueError("Podaj liczbę licznika.")
        if self.kind=="block" and self.block=="chart-story" and len(self.bars)<2:
            raise ValueError("Wykres wymaga co najmniej dwóch wartości.")
        if self.kind=="block" and self.block=="constellation-hub" and len(self.steps)<2:
            raise ValueError("Podaj co najmniej dwa etapy diagramu.")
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
    look = STYLES.get(params.style)
    effects = params.effects if params.effects is not None else (look["effects"] if look else [])
    font = FONTS.get(params.font) or (look["font"] if look else "Arial")
    payload = dict(params.model_dump(),kind=kind,title=params.title or text[:80],words=text.split()[:16],
                   beat=scene.get("beat"),effects=effects,font=font,path=ICONS[params.icon],
                   look={k:v for k,v in look.items() if k not in ("label","effects")} if look else None)
    data = json.dumps(payload,ensure_ascii=False).replace("<","\\u003c")
    css = """.code-stage{position:absolute;inset:0;width:100%;height:100%;z-index:4}
    main .overlay,main .frame{display:none}main .media{object-fit:cover}"""
    if kind=="character":
        # The canvas draws the PNG itself (white outline); the <img> only loads it.
        css += "main img.media{opacity:0}"
    markup = '<canvas class="code-stage" width="1080" height="1920"></canvas>'
    if kind=="block":
        body, scripts = block_source(params.block)
        gsap = (BLOCKS/"gsap.min.js").read_text(encoding="utf-8")
        # Data blocks sit under the canvas title; text blocks use the whole safe area.
        top = "7%" if params.block in TEXT_BLOCKS else "24%"
        css += f".hf-block{{position:absolute;left:4%;right:4%;top:{top};bottom:27%;z-index:5;--bg:transparent}}"
        markup += (f'<script>{gsap}</script><div class="hf-block" style="--brand:{params.accent};--accent:{params.accent};'
                   f'--accent-2:{params.accent};--fg:{(look or {}).get("fg","#f9f8f2")};--font-display:{font}">'
                   '</div>')
        mount = ("window.__hyperframes={getVariables:()=>("+json.dumps(block_vars(params,text),ensure_ascii=False).replace("<","\\u003c")
                 +")};const hfHost=document.querySelector('.hf-block');"
                 # Injected from a string: a <template> in the page would be mounted again by HyperFrames.
                 +"hfHost.innerHTML="+json.dumps(body).replace("<","\\u003c")+";"
                 "document.getElementById('root').dataset.duration=duration;"
                 +"".join("{const s=document.createElement('script');s.textContent="+json.dumps(x).replace("<","\\u003c")+";hfHost.append(s)}" for x in scripts)
                 # HyperFrames would treat the block root as a timed clip and hide it after its own data-duration.
                 +"['data-duration','data-fps'].forEach(a=>document.getElementById('root').removeAttribute(a));"
                 +f"const hfTimeline=(window.__timelines||{{}})[{json.dumps(params.block)}];\n")
        return css,markup,"const spec="+data+";\n"+mount+COMMON+COMPONENTS[kind]
    return css,markup,"const spec="+data+";\n"+COMMON+COMPONENTS[kind]


COMMON = """
const TEXT_BLOCKS=""" + json.dumps(TEXT_BLOCKS) + """;
const pen=document.querySelector('.code-stage').getContext('2d');
const accent=spec.accent, dark=spec.theme==='dark', I=spec.intensity, fx=new Set(spec.effects);
const L=spec.look||{bg:dark?['#0b1020','#03040a']:['#1c5162','#102939'],fg:'#f9f8f2',ink:'#102939',
  weight:'bold',hand:spec.font,decor:dark?'network':'none'};
const white=L.fg, navy=L.ink, F=spec.font, W=L.weight, G=fx.has('glow')?16*I:0;
const bounce=q=>q<=0?0:1+2.2*(q-1)**3+1.2*(q-1)**2;
const spring=q=>bounce(q)+(fx.has('spring')?I*.12*Math.sin(clamp(q)*14)*(1-clamp(q)):0);
// Parallax: ornaments and the character drift by depth; text stays put inside the safe zone.
function sway(p){return fx.has('parallax')?Math.sin(p*duration*.35)*26*I:0}
function rnd(i,k){const a=Math.sin(i*12.9898+k*78.233)*43758.5453;return a-Math.floor(a)}
function font(size,family=F,weight=W){return weight+' '+size+'px '+family}
function label(text,x,y,size,color=white,width=430,glow=0){
  pen.font=font(size);pen.fillStyle=color;pen.textAlign='center';
  const g=Math.max(glow,G);if(g){pen.shadowColor=glow?color:accent;pen.shadowBlur=g}
  pen.fillText(text,x,y,width);pen.shadowBlur=0
}
function box(x,y,w,h,r){pen.beginPath();pen.roundRect?pen.roundRect(x,y,w,h,r):pen.rect(x,y,w,h)}
function lines(words,size,width){
  pen.font=font(size);const rows=[''];
  words.forEach(w=>{const next=(rows[rows.length-1]+' '+w).trim();
    if(pen.measureText(next).width>width&&rows[rows.length-1])rows.push(w);else rows[rows.length-1]=next});
  return rows
}
// Motion blur: fading copies trail behind an element while it is still travelling.
function blurred(q,travel,paint){
  if(fx.has('blur')&&q>0&&q<1){const a=pen.globalAlpha;
    for(let k=3;k>0;k--){pen.globalAlpha=a*.14;paint(travel*(1-q)*k*.3*I)}pen.globalAlpha=a}
  paint(0)
}
function scribble(x,y,w,q,seed){
  if(q<=0)return;pen.save();pen.strokeStyle=accent;pen.lineWidth=5;pen.lineCap=pen.lineJoin='round';
  pen.beginPath();const n=28;
  for(let i=0;i<=Math.round(n*q);i++){const u=i/n,px=x-w/2+u*w,py=y+Math.sin(u*8+seed)*2.4-(u-.5)**2*8+rnd(seed,i)*1.4;
    i?pen.lineTo(px,py):pen.moveTo(px,py)}
  pen.stroke();pen.restore()
}
function ring(x,y,rx,ry,q,seed){
  if(q<=0)return;pen.save();pen.strokeStyle=accent;pen.lineWidth=4;pen.lineCap='round';pen.beginPath();
  const n=44;for(let i=0;i<=Math.round(n*q*1.08);i++){const u=i/n*6.283-2.2,k=1+(rnd(seed,i)-.5)*.05+i/n*.07;
    const px=x+Math.cos(u)*rx*k,py=y+Math.sin(u)*ry*k;i?pen.lineTo(px,py):pen.moveTo(px,py)}
  pen.stroke();pen.restore()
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
function particles(p){
  const t=p*duration,s=sway(p);
  for(let i=0;i<36;i++){const z=.35+rnd(i,1)*.9,x=((rnd(i,2)*540+Math.sin(t*.4+i)*12*z+s*z)%540+540)%540,
    y=((rnd(i,3)*960-t*(10+22*z)*Math.max(.3,I))%960+960)%960;
    pen.fillStyle=i%4?white+'2e':accent+'99';pen.beginPath();pen.arc(x,y,.8+z*1.7,0,6.3);pen.fill()}
}
function decor(p){
  const t=p*duration,s=sway(p);
  if(L.decor==='network'){
    const glow=pen.createRadialGradient(270,470,0,270,470,430);
    glow.addColorStop(0,accent+'26');glow.addColorStop(1,accent+'00');
    pen.fillStyle=glow;pen.fillRect(0,0,540,960);
    pen.strokeStyle='#ffffff0a';pen.lineWidth=1;
    for(let g=0;g<=540;g+=45){pen.beginPath();pen.moveTo(g,0);pen.lineTo(g,960);pen.stroke()}
    for(let g=0;g<=960;g+=45){pen.beginPath();pen.moveTo(0,g);pen.lineTo(540,g);pen.stroke()}
    network(p)
  }else if(L.decor==='circles'){
    const glow=pen.createRadialGradient(270,980,0,270,980,620);
    glow.addColorStop(0,accent+'55');glow.addColorStop(1,accent+'00');pen.fillStyle=glow;pen.fillRect(0,0,540,960);
    [[470,120,150,.6],[60,820,190,1],[500,690,70,1.4]].forEach(([x,y,r,z],i)=>{
      const q=progress(p,.05*i,.5);pen.save();pen.translate(x+s*z,y);pen.rotate(t*.12*(i%2?-1:1));
      pen.strokeStyle=accent+(i==2?'cc':'55');pen.lineWidth=i==2?3:2;pen.beginPath();pen.arc(0,0,r,0,6.283*q);pen.stroke();pen.restore()})
  }else if(L.decor==='lines'){
    pen.strokeStyle=white+'26';pen.lineWidth=1;const q=progress(p,0,.4);
    pen.beginPath();pen.moveTo(36,60);pen.lineTo(36+468*q,60);pen.moveTo(504,900);pen.lineTo(504-468*q,900);pen.stroke();
    pen.fillStyle=accent;pen.beginPath();pen.arc(36+s,60,3,0,6.3);pen.fill()
  }else if(L.decor==='grid'){
    const glow=pen.createLinearGradient(0,560,0,960);glow.addColorStop(0,accent+'00');glow.addColorStop(1,accent+'30');
    pen.fillStyle=glow;pen.fillRect(0,560,540,400);pen.strokeStyle=accent+'40';pen.lineWidth=1;
    for(let k=-8;k<=8;k++){pen.beginPath();pen.moveTo(270+k*12+s*.3,600);pen.lineTo(270+k*110+s,960);pen.stroke()}
    for(let k=0;k<9;k++){const y=600+360*((k/9+t*.08)%1)**2;pen.beginPath();pen.moveTo(0,y);pen.lineTo(540,y);pen.stroke()}
  }else if(L.decor==='shapes'){
    for(let i=0;i<9;i++){const z=.5+rnd(i,4),x=rnd(i,5)*540+s*z,y=(rnd(i,6)*960+Math.sin(t*.6+i)*16);
      pen.save();pen.translate(x,y);pen.rotate(t*.3*(i%2?1:-1)+i);pen.globalAlpha=.16;pen.strokeStyle=i%3?white:accent;pen.lineWidth=3;
      pen.beginPath();if(i%3==0)pen.arc(0,0,14*z,0,6.3);else if(i%3==1){pen.moveTo(0,-14*z);pen.lineTo(12*z,10*z);pen.lineTo(-12*z,10*z);pen.closePath()}
      else{pen.moveTo(-12*z,0);pen.lineTo(12*z,0);pen.moveTo(0,-12*z);pen.lineTo(0,12*z)}pen.stroke();pen.restore()}
  }else if(L.decor==='letterbox'){
    const v=pen.createRadialGradient(270,480,180,270,480,620);v.addColorStop(0,'#00000000');v.addColorStop(1,'#000000c0');
    pen.fillStyle=v;pen.fillRect(0,0,540,960);
    const glow=pen.createRadialGradient(400+s,260,0,400+s,260,360);glow.addColorStop(0,accent+'2a');glow.addColorStop(1,accent+'00');
    pen.fillStyle=glow;pen.fillRect(0,0,540,960)
  }
}
function backdrop(p){
  const t=p*duration;let a=[0,0,540,960];
  if(fx.has('gradient')){const r=t*.22;a=[270-Math.cos(r)*330,480-Math.sin(r)*560,270+Math.cos(r)*330,480+Math.sin(r)*560]}
  const ramp=pen.createLinearGradient(...a);ramp.addColorStop(0,L.bg[0]);ramp.addColorStop(1,L.bg[1]);
  if(fx.has('gradient'))ramp.addColorStop(.5+.3*Math.sin(t*.5),accent+'38');
  pen.fillStyle=ramp;pen.fillRect(0,0,540,960)
}
function panel(p){
  pen.setTransform(2,0,0,2,0,0);pen.clearRect(0,0,540,960);
  backdrop(p);decor(p);if(fx.has('particles'))particles(p);
  if(!['motion','mockup'].includes(spec.kind)&&!(spec.kind==='block'&&TEXT_BLOCKS.includes(spec.block))){
    const q=progress(p,0,.12);
    pen.save();pen.globalAlpha=q;blurred(q,40,o=>label(spec.title,270,173+18*(1-q)+o,35,white,460,dark?12:0));
    if(fx.has('underline')){pen.font=font(35);scribble(270,198,Math.min(460,pen.measureText(spec.title).width)+20,progress(p,.1,.2),3)}
    else{pen.fillStyle=accent;box(270-60*q,190,120*q,4,2);pen.fill()}
    pen.restore()
  }
}
function progress(p,start,span){return ease(clamp((p-start)/span))}
function bump(p,at,width){return Math.max(0,1-Math.abs(p-at)/width)**2}
function art(p){
  if(spec.kind!=='image')panel(p);
  const t=p*duration;
  // Slow camera push gives depth without moving text out of the safe zone.
  let z=1+.035*p,x=0,y=0;
  if(fx.has('zoom'))z+=.07*I*(1-progress(p,0,.16))+.035*I*bump(p,.55,.1);
  if(fx.has('shake')){const k=I*4*(Math.exp(-t*5)+(p>.5?Math.exp(-(p-.5)*duration*6):0));x=k*Math.sin(t*57);y=k*Math.cos(t*43)}
  pen.save();pen.translate(270+x,480+y);pen.scale(z,z);pen.translate(-270,-480);
  draw(p);pen.restore()
}
"""

COMPONENTS = {
    # The registry block draws itself in DOM; the canvas keeps the style backdrop under it.
    "block": "function draw(p){hfTimeline&&hfTimeline.seek(p*duration,false)}\n",
    "kinetic": """
function draw(p){
  const words=spec.words, size=Math.min(60,560/Math.max(5,words.length)+14), rows=[[]], hand=L.hand!==F;
  pen.font=font(size);
  words.forEach(w=>{const row=rows[rows.length-1];
    if(row.length&&pen.measureText(row.concat(w).join(' ')).width>430)rows.push([w]);else row.push(w)});
  let n=0;const top=470-(rows.length-1)*size*.62;
  rows.forEach((row,r)=>{
    pen.font=font(size);const total=pen.measureText(row.join(' ')).width;let x=270-total/2;
    row.forEach(word=>{
      const q=clamp((p-n/words.length*.55)/.12), s=spring(q), hot=n%3===0, y=top+r*size*1.24;
      const face=hot&&hand?font(size*1.15,L.hand,'bold'):font(size);pen.font=face;const w=pen.measureText(word).width;
      pen.save();pen.globalAlpha=clamp(q*2);
      blurred(q,36,o=>{pen.save();pen.translate(x+w/2,y+o);pen.scale(s,s);
        pen.font=face;pen.textAlign='center';pen.fillStyle=hot?accent:white;
        if(hot){pen.shadowColor=accent;pen.shadowBlur=18}
        pen.fillText(word,0,0);pen.restore()});
      pen.restore();
      if(hot&&n===0&&fx.has('underline'))ring(x+w/2,y-size*.32,w*.68+16,size*.72,progress(p,.18,.22),7);
      pen.font=font(size);x+=w+pen.measureText(' ').width;n++
    })
  })
}
""",
    "statistics": """
function draw(p){
  spec.bars.forEach((bar,i)=>{
    const q=progress(p,.08+i*.1,.38), y=300+i*112, a=clamp((p-.04-i*.1)/.08);
    pen.save();pen.globalAlpha=a;pen.translate(-30*(1-a),0);
    pen.fillStyle=white+'10';box(48,y-42,444,92,16);pen.fill();
    pen.textAlign='left';pen.font=font(25);pen.fillStyle=white;pen.fillText(bar.label,72,y);
    pen.textAlign='right';pen.font=font(36);pen.fillStyle=accent;pen.shadowColor=accent;pen.shadowBlur=14;
    pen.fillText(Math.round(q*bar.value)+'%',468,y+2);pen.shadowBlur=0;
    pen.fillStyle=white+'1c';box(72,y+18,396,14,7);pen.fill();
    const fill=pen.createLinearGradient(72,0,468,0);fill.addColorStop(0,accent+'88');fill.addColorStop(1,accent);
    pen.fillStyle=fill;pen.shadowColor=accent;pen.shadowBlur=16;box(72,y+18,Math.max(14,396*q*bar.value/100),14,7);pen.fill();
    pen.restore()
  })
}
""",
    "motion": """
function draw(p){
  const t=progress(p,.02,.4), s=spring(clamp((p-.02)/.3));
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
    pen.save();pen.globalAlpha=q;blurred(q,24,o=>label(row,270,640+i*48+24*(1-q)+o,34,white,440));pen.restore()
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
    const y=top+i*gap, q=progress(p,i/count*.6,.16), s=spring(clamp((p-i/count*.6)/.16));
    if(i){
      const l=progress(p,i/count*.6-.06,.08), y0=y-gap+32, y1=y-32;
      pen.strokeStyle=accent+'aa';pen.lineWidth=3;pen.beginPath();pen.moveTo(270,y0);pen.lineTo(270,y0+(y1-y0)*l);pen.stroke();
      if(l>=1){const f=((t*.9+i*.37)%1);pen.fillStyle=white;pen.shadowColor=accent;pen.shadowBlur=14;
        pen.beginPath();pen.arc(270,y0+(y1-y0)*f,4.5,0,6.3);pen.fill();pen.shadowBlur=0}
    }
    pen.save();pen.globalAlpha=clamp(q*1.5);pen.translate(270,y);pen.scale(s,s);
    pen.fillStyle=dark&&!spec.look?'#0f1a2ecc':white+'16';box(-205,-30,410,60,16);pen.fill();
    pen.strokeStyle=accent;pen.lineWidth=2;pen.shadowColor=accent;pen.shadowBlur=16;box(-205,-30,410,60,16);pen.stroke();pen.shadowBlur=0;
    pen.fillStyle=accent;pen.beginPath();pen.arc(-172,0,15,0,6.3);pen.fill();
    pen.font=font(17);pen.textAlign='center';pen.fillStyle=navy;pen.fillText(i+1,-172,6);
    label(step,14,9,27,white,330);pen.restore()
  })
}
""",
    "reveal": """
function draw(p){
  const rows=lines(spec.words,44,440).slice(0,6), top=470-(rows.length-1)*31;
  rows.forEach((row,i)=>{
    const q=progress(p,.06+i*.11,.2), y=top+i*62;pen.font=font(44);
    const w=Math.min(440,pen.measureText(row).width), left=270-w/2-8;
    pen.save();pen.beginPath();pen.rect(left,y-50,(w+16)*q,68);pen.clip();
    blurred(q,28,o=>label(row,270,y+18*(1-q)+o,44,white,440));pen.restore();
    if(q>0&&q<1){pen.fillStyle=accent;pen.shadowColor=accent;pen.shadowBlur=12;pen.fillRect(left+(w+16)*q-5,y-48,5,62);pen.shadowBlur=0}
  })
}
""",
    "counter": """
function draw(p){
  const q=progress(p,.1,.5), v=spec.number*q, big=spec.number>=100;
  const text=(big?Math.round(v):Math.round(v*10)/10).toLocaleString('pl-PL')+spec.unit;
  pen.save();pen.lineWidth=14;pen.strokeStyle=accent+'22';pen.beginPath();pen.arc(270,430,168,0,6.3);pen.stroke();
  pen.strokeStyle=accent;pen.lineCap='round';pen.shadowColor=accent;pen.shadowBlur=16+G;
  pen.beginPath();pen.arc(270,430,168,-1.571,-1.571+6.283*q);pen.stroke();pen.restore();
  const s=spring(clamp((p-.04)/.25));pen.save();pen.translate(270,462);pen.scale(s,s);
  label(text,0,0,Math.min(96,560/Math.max(3,text.length)),white,300,G);pen.restore();
  lines(spec.words,30,440).slice(0,2).forEach((row,i)=>{const a=progress(p,.35+i*.08,.18);
    pen.save();pen.globalAlpha=a;label(row,270,664+i*40+20*(1-a),30,white,460);pen.restore()})
}
""",
    "chart": """
function draw(p){
  const n=spec.bars.length, x0=74, x1=466, base=650, h=330, gap=(x1-x0)/n, tops=[];
  pen.lineWidth=1;for(let k=1;k<=4;k++){pen.strokeStyle=white+'16';pen.beginPath();pen.moveTo(x0,base-h*k/4);pen.lineTo(x1,base-h*k/4);pen.stroke()}
  pen.strokeStyle=white+'55';pen.lineWidth=2;pen.beginPath();pen.moveTo(x0,base);pen.lineTo(x0+(x1-x0)*progress(p,0,.15),base);pen.stroke();
  spec.bars.forEach((bar,i)=>{
    const q=progress(p,.1+i*.09,.34), s=spring(clamp((p-.1-i*.09)/.34)), bh=h*bar.value/100*s, cx=x0+gap*(i+.5), w=gap*.56;
    const fill=pen.createLinearGradient(0,base-bh,0,base);fill.addColorStop(0,accent);fill.addColorStop(1,accent+'44');
    pen.fillStyle=fill;pen.shadowColor=accent;pen.shadowBlur=12+G;box(cx-w/2,base-bh,w,Math.max(0,bh),8);pen.fill();pen.shadowBlur=0;
    pen.globalAlpha=clamp(q*2);label(Math.round(bar.value*q)+'%',cx,base-bh-14,24,white,gap);
    label(bar.label,cx,base+34,17,white,gap-6);pen.globalAlpha=1;tops.push([cx,base-h*bar.value/100])
  });
  const l=progress(p,.55,.25);if(l>0){pen.strokeStyle=white;pen.lineWidth=3;pen.setLineDash([900]);pen.lineDashOffset=900*(1-l);
    pen.beginPath();tops.forEach(([x,y],i)=>i?pen.lineTo(x,y-26):pen.moveTo(x,y-26));pen.stroke();pen.setLineDash([])}
}
""",
    "mockup": """
function draw(p){
  const s=spring(clamp((p-.02)/.3)), t=p*duration, items=spec.steps.length?spec.steps:lines(spec.words,22,200).slice(0,4);
  pen.save();pen.translate(270,470+120*(1-s));pen.rotate(-.05*(1-progress(p,0,.4)));
  pen.shadowColor='#000000aa';pen.shadowBlur=40;pen.fillStyle='#0c0d10';box(-140,-280,280,560,40);pen.fill();pen.shadowBlur=0;
  pen.fillStyle=L.bg[0];box(-128,-268,256,536,30);pen.fill();pen.save();box(-128,-268,256,536,30);pen.clip();
  pen.fillStyle=accent;pen.fillRect(-128,-268,256,96);pen.font=font(13);pen.textAlign='left';pen.fillStyle=navy;pen.fillText('9:41',-106,-246);
  label(spec.title,0,-196,24,navy,220);
  items.forEach((item,i)=>{const q=progress(p,.22+i*.1,.16),y=-150+i*84;
    pen.save();pen.globalAlpha=q;pen.translate(60*(1-q),0);pen.fillStyle=white+'14';box(-112,y,224,68,14);pen.fill();
    pen.fillStyle=accent;pen.beginPath();pen.arc(-84,y+34,13,0,6.3);pen.fill();
    pen.font=font(15);pen.textAlign='left';pen.fillStyle=white;pen.fillText(item,-62,y+40,166);pen.restore()});
  const k=items.length-1, tap=progress(p,.62,.08);if(tap>0){const y=-150+k*84+34,r=10+30*((t*1.4)%1);
    pen.strokeStyle=white;pen.globalAlpha=1-((t*1.4)%1);pen.lineWidth=3;pen.beginPath();pen.arc(70,y,r,0,6.3);pen.stroke();pen.globalAlpha=1}
  pen.restore();pen.restore()
}
""",
    "character": """
let cut=null;
function cutout(img){
  // White sticker outline: a white silhouette stamped around the PNG, built once after it loads.
  const k=640/img.naturalHeight,w=img.naturalWidth*k,h=640,pad=16,c=document.createElement('canvas'),m=document.createElement('canvas');
  c.width=m.width=w+pad*2;c.height=m.height=h+pad*2;const g=c.getContext('2d'),mg=m.getContext('2d');
  mg.drawImage(img,pad,pad,w,h);mg.globalCompositeOperation='source-in';mg.fillStyle='#fff';mg.fillRect(0,0,m.width,m.height);
  for(let a=0;a<24;a++)g.drawImage(m,Math.cos(a/24*6.283)*9,Math.sin(a/24*6.283)*9);
  g.drawImage(img,pad,pad,w,h);return c
}
function draw(p){
  const img=document.querySelector('img.media');
  if(!cut&&img&&img.complete&&img.naturalWidth)cut=cutout(img);
  const s=spring(clamp((p-.04)/.3)), t=p*duration;
  lines(spec.words,30,430).slice(0,2).forEach((row,i)=>{const a=progress(p,.12+i*.08,.16);
    pen.save();pen.globalAlpha=a;blurred(a,24,o=>label(row,270,250+i*42+18*(1-a)+o,30,white,440));pen.restore()});
  if(!cut)return;
  const h=390,w=cut.width*h/cut.height;
  pen.save();pen.translate(270+sway(p)*.7,722);pen.rotate(-.08*(1-s)+.018*Math.sin(t*1.4));pen.scale(s,s);
  pen.shadowColor='#000000b0';pen.shadowBlur=34;pen.drawImage(cut,-w/2,-h,w,h);pen.restore()
}
""",
    "svg": """
function draw(p){
  const q=progress(p,.06,.42), s=spring(clamp((p-.02)/.3)), icon=new Path2D(spec.path);
  pen.save();pen.translate(270,430);pen.scale(s,s);pen.rotate(-.1*(1-q));pen.translate(-132,-132);pen.scale(11,11);
  pen.lineWidth=1.3;pen.lineCap=pen.lineJoin='round';pen.strokeStyle=accent;pen.shadowColor=accent;pen.shadowBlur=18+G;
  pen.setLineDash([120]);pen.lineDashOffset=120*(1-q);pen.stroke(icon);pen.setLineDash([]);
  pen.globalAlpha=progress(p,.42,.2)*.25;pen.fillStyle=accent;pen.fill(icon);pen.restore();
  lines(spec.words,30,440).slice(0,2).forEach((row,i)=>{const a=progress(p,.3+i*.08,.18);
    pen.save();pen.globalAlpha=a;blurred(a,24,o=>label(row,270,664+i*40+20*(1-a)+o,30,white,460));pen.restore()})
}
""",
}
