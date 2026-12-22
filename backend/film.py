"""Offline HyperFrames composition. No project content is evaluated as script."""
import html
from pathlib import Path
from pydantic import BaseModel, Field
from typing import Literal
from backend.tool_resolver import resolve_tool, tool_environment
from backend.processes import check_cancelled, run_command
from backend.narration import windows_speech


class Film(BaseModel):
    text: str = Field(max_length=12000)
    scenes: int = Field(ge=1, le=12)
    duration: int = Field(ge=1, le=60)
    format: Literal["9:16","16:9","1:1"] = "16:9"
    fps: Literal[24,30,60] = 30
    resolution: Literal[720,1080] = 720
    style: Literal["Noc","Świt"] = "Noc"
    transition: Literal["Cięcie","Przenikanie"] = "Cięcie"
    animation: Literal[
        "Typografia", "Motion Graphics", "2D", "Infografika", "Parallax 2.5D", "Izometria",
    ] = "Typografia"
    subtitles: bool = True
    music: bool = False
    effects: bool = False
    voice: Literal["none", "pl-PL", "en-US"] = "none"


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
    graphics = {
        "Parallax 2.5D": '<div class="parallax"><span></span><span></span><span></span></div>',
        "Izometria": '<div class="isometry"><span></span><span></span><span></span></div>',
    }
    graphic = graphics.get(f.animation, "<i></i>")
    cards = []
    for i,line in enumerate(lines):
        title = html.escape(line) if f.subtitles or f.animation=="Typografia" else ""
        cards.append(f'<section style="background:{colors[i%3]}">{graphic}<small>{i+1:02} / {f.scenes:02}</small><b>{title}</b></section>')
    return f"""<!doctype html><meta charset="utf-8"><style>
    *{{box-sizing:border-box}}body{{margin:0;color:white;font: bold {min(w,h)//12}px Arial}}
    main,section{{width:{w}px;height:{h}px;overflow:hidden;position:absolute}}
    section{{padding:9%;display:flex;flex-direction:column;justify-content:center;gap:30px}}
    small{{font-size:.42em;letter-spacing:6px;color:#75efcf;position:relative}}
    b{{overflow-wrap:anywhere;position:relative;font-size:.86em}}
    i{{position:absolute;width:60%;aspect-ratio:1;right:-20%;top:10%;border:1em solid #ffffff20;border-radius:50%}}
    .parallax{{position:absolute;inset:0;overflow:hidden}}
    .parallax span{{position:absolute;width:140%;height:72%;right:-30%;bottom:-22%;
      clip-path:polygon(0 72%,24% 22%,38% 62%,60% 8%,81% 58%,100% 18%,100% 100%,0 100%)}}
    .parallax span:nth-child(1){{background:#c9c4ff55;bottom:-4%}}
    .parallax span:nth-child(2){{background:#3babb8;bottom:-24%;left:-24%}}
    .parallax span:nth-child(3){{background:#123544;bottom:-45%;right:-21%}}
    .isometry{{position:absolute;inset:0;transform-origin:75% 55%}}
    .isometry span{{position:absolute;width:28%;height:48%;top:25%;left:62%}}
    .isometry span:nth-child(1){{background:#92fae0;clip-path:polygon(50% 0,100% 25%,50% 50%,0 25%)}}
    .isometry span:nth-child(2){{background:#287b83;clip-path:polygon(0 25%,50% 50%,50% 100%,0 75%)}}
    .isometry span:nth-child(3){{background:#49bab4;clip-path:polygon(50% 50%,100% 25%,100% 75%,50% 100%)}}
    </style><main data-composition-id="root" data-start="0" data-duration="{f.duration}" data-width="{w}" data-height="{h}">{''.join(cards)}</main>
    <script>
    const cards=[...document.querySelectorAll('section')], duration={f.duration}, mode='{f.animation}';
    let time=0;
    function seek(t){{
      time=t;
      cards.forEach((card,i)=>{{
        const p=t*cards.length/duration-i, k=Math.min(1,Math.max(0,p*5));
        card.style.opacity=p<0?0:({int(f.transition=="Przenikanie")}&&i?k:1);
        const q=Math.min(1,Math.max(0,p)), ring=card.querySelector('i');
        if(mode==='Parallax 2.5D'){{
          card.querySelectorAll('.parallax span').forEach((layer,j)=>{{
            layer.style.transform='translateX('+((q-.5)*[7,-16,28][j])+'%)';
          }});
        }} else if(mode==='Izometria'){{
          const box=card.querySelector('.isometry');
          box.style.transform='translateY('+(-6*Math.sin(q*Math.PI))+'%) scale('+(0.82+0.18*k)+')';
        }} else {{
          ring.style.transform='translateX('+(-15*q)+'%) scale('+(0.6+0.5*q)+')';
          if(mode==='2D') ring.style.background='#65ffcf55';
          if(mode==='Motion Graphics')ring.style.borderRadius=(10+q*35)+'%';
          if(mode==='Infografika')ring.style.cssText='left:9%;top:80%;height:4%;border:0;border-radius:0;background:#75efcf;width:'+(82*(i+k)/cards.length)+'%';
        }}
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
    binary = resolve_tool("hyperframes")
    browser = resolve_tool("chrome")
    if not binary or not browser:
        raise ValueError("Render wymaga HyperFrames i Chrome. Sprawdź listę Integracje.")
    (folder/"index.html").write_text(composition(f),encoding="utf-8")
    ffmpeg = resolve_tool("ffmpeg")
    if not ffmpeg:
        raise ValueError("Dodaj FFmpeg do PATH")
    if f.voice != "none":
        windows_speech(folder, f.text.strip().splitlines(), f.voice, f.duration, ffmpeg)
    args = [binary,"render",".","--fps",str(f.fps),"--workers","1","--output","video.mp4"]
    env = dict(tool_environment("node","ffmpeg","ffprobe"), HYPERFRAMES_BROWSER_PATH=browser,
               HYPERFRAMES_NO_TELEMETRY="1", HYPERFRAMES_CHROME_SANDBOX="1")
    run_command(args, folder, env=env, timeout=360)

    has_soundtrack = f.music or f.effects
    if has_soundtrack:
        soundtrack(folder/"sound.wav",f)
    if f.voice != "none" and has_soundtrack:
        run_command([ffmpeg, "-v", "error", "-y", "-i", "voice.wav", "-i", "sound.wav",
                     "-filter_complex", "[1:a]volume=0.35[bg];[0:a][bg]amix=duration=first",
                     "combined.wav"], folder, timeout=60)
        (folder/"combined.wav").replace(folder/"sound.wav")
    elif f.voice != "none":
        (folder/"voice.wav").replace(folder/"sound.wav")
    if has_soundtrack or f.voice != "none":
        run_command([ffmpeg,"-v","error","-y","-i","video.mp4","-i","sound.wav",
                     "-c:v","copy","-c:a","aac","mixed.mp4"], folder, timeout=60)
        (folder/"mixed.mp4").replace(folder/"video.mp4")


def soundtrack(path, f):
    import math
    import wave
    from array import array
    rate = 22050
    with wave.open(str(path),"wb") as out:
        out.setparams((1,2,rate,0,"NONE",""))
        for sec in range(f.duration):
            check_cancelled()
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
