"""Offline HyperFrames composition. No project content is evaluated as script."""
import html
import os
import shutil
import subprocess
from pathlib import Path
from pydantic import BaseModel, Field
from typing import Literal


class Film(BaseModel):
    text: str = Field(max_length=12000)
    scenes: int = Field(ge=1, le=12)
    duration: int = Field(ge=1, le=60)
    format: Literal["9:16","16:9","1:1"] = "16:9"
    fps: Literal[24,30,60] = 30
    resolution: Literal[720,1080] = 720
    style: Literal["Noc","Świt"] = "Noc"
    transition: Literal["Cięcie","Przenikanie"] = "Cięcie"
    animation: Literal["Typografia","Motion Graphics","2D","Infografika"] = "Typografia"
    subtitles: bool = True
    music: bool = False
    effects: bool = False


def composition(f: Film):
    h = f.resolution
    w = h if f.format=="1:1" else h*16//9
    if f.format=="9:16":
        w,h = h,w
    lines = f.text.strip().splitlines()
    if len(lines)!=f.scenes or any(not x.strip() or len(x)>90 for x in lines):
        raise ValueError("Wpisz po jednej linii na scenę, do 90 znaków.")
    if f.scenes>f.duration:
        raise ValueError("Każda scena wymaga minimum sekundy.")
    colors = ["#111639","#074945","#38225f"] if f.style=="Noc" else ["#953354","#783b19","#573868"]
    cards = []
    for i,line in enumerate(lines):
        title = html.escape(line) if f.subtitles or f.animation=="Typografia" else ""
        cards.append(f'<section style="background:{colors[i%3]}"><i></i><small>{i+1:02} / {f.scenes:02}</small><b>{title}</b></section>')
    return f"""<!doctype html><meta charset="utf-8"><style>
    *{{box-sizing:border-box}}body{{margin:0;color:white;font: bold {min(w,h)//12}px Arial}}
    main,section{{width:{w}px;height:{h}px;overflow:hidden;position:absolute}}
    section{{padding:9%;display:flex;flex-direction:column;justify-content:center;gap:30px}}
    small{{font-size:.42em;letter-spacing:6px;color:#75efcf}}
    b{{overflow-wrap:anywhere;position:relative;font-size:.86em}}
    i{{position:absolute;width:60%;aspect-ratio:1;right:-20%;top:10%;border:1em solid #ffffff20;border-radius:50%}}
    </style><main data-composition-id="root" data-start="0" data-duration="{f.duration}" data-width="{w}" data-height="{h}">{''.join(cards)}</main>
    <script>
    const cards=[...document.querySelectorAll('section')], duration={f.duration}, mode='{f.animation}';
    let time=0;
    function seek(t){{
      time=t;
      cards.forEach((card,i)=>{{
        const p=t*cards.length/duration-i, k=Math.min(1,Math.max(0,p*5));
        card.style.opacity=p<0?0:({int(f.transition=="Przenikanie")}&&i?k:1);
        const ring=card.querySelector('i');
        ring.style.transform='translateX('+(-15*p)+'%) scale('+(0.6+0.5*p)+')';
        if(mode==='2D') ring.style.background='#65ffcf55';
        if(mode==='Motion Graphics')ring.style.borderRadius=(10+p*35)+'%';
        if(mode==='Infografika')ring.style.cssText='left:9%;top:80%;height:4%;border:0;border-radius:0;background:#75efcf;width:'+(82*(i+k)/cards.length)+'%';
        card.querySelector('b').style.transform='translateY('+((1-k)**3*100)+'px)';
      }});
      return tl;
    }}
    const tl={{duration:()=>duration,totalDuration:()=>duration,seek,pause:()=>tl,play:()=>tl,
      time:t=>t===undefined?time:seek(t),totalTime:t=>t===undefined?time:seek(t),paused:()=>true}};
    seek(0);window.__timelines=window.__timelines||{{}};window.__timelines["root"]=tl;
    </script>"""


def render(data, folder: Path):
    f = Film.model_validate(data)
    binary = shutil.which("hyperframes")
    if not binary or not Path(os.getenv("HYPERFRAMES_BROWSER_PATH","")).is_file():
        raise ValueError("Dodaj HyperFrames do PATH i ustaw HYPERFRAMES_BROWSER_PATH na lokalny Chrome.")
    (folder/"index.html").write_text(composition(f),encoding="utf-8")
    args = [binary,"render",".","--fps",str(f.fps),"--workers","1","--output","video.mp4"]
    result = subprocess.run(args,cwd=folder,env=dict(os.environ,HYPERFRAMES_NO_TELEMETRY="1",
                            HYPERFRAMES_CHROME_SANDBOX="1"),shell=False,timeout=360,
                            capture_output=True,encoding="utf-8",errors="replace")
    if result.returncode:
        raise RuntimeError((result.stdout+result.stderr)[-1500:])

    if f.music or f.effects:
        soundtrack(folder/"sound.wav",f)
        subprocess.run([shutil.which("ffmpeg"),"-v","error","-y","-i","video.mp4","-i","sound.wav",
                        "-c:v","copy","-c:a","aac","mixed.mp4"],cwd=folder,check=True,timeout=60,shell=False)
        (folder/"mixed.mp4").replace(folder/"video.mp4")


def soundtrack(path, f):
    import math
    import wave
    from array import array
    rate = 22050
    with wave.open(str(path),"wb") as out:
        out.setparams((1,2,rate,0,"NONE",""))
        for sec in range(f.duration):
            samples = array("h")
            for j in range(rate):
                t = sec+j/rate
                beat = t%0.5
                note = (220,330,440,494,392,330,294,247)[int(2*t)%8]
                phase = t%(f.duration/f.scenes)
                value = 2500*math.sin(math.tau*beat*note)*(1-2*beat)**2 if f.music else 0
                if f.effects and phase<0.15:
                    value += 4200*math.sin(math.tau*880*phase)*(1-phase/0.15)
                samples.append(int(value))
            out.writeframes(samples.tobytes())
