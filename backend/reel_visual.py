"""Fixed HyperFrames templates. Composition data is never executed as code."""
import html
import json
from dataclasses import dataclass


@dataclass(frozen=True)
class Preset:
    label: str
    font: str
    colors: tuple[str, str, str]
    layout: str
    camera: str
    motion: str
    transition: str


PRESETS = {
    "cinematic": Preset("Cinematic", "Georgia", ("#121723", "#a46a42", "#faead2"),
                        "cinematic", "ken-burns", "rise", "crossfade"),
    "kinetic": Preset("Kinetic Typography", "Arial Black", ("#200e3e", "#d9fd50", "#ffffff"),
                      "kinetic", "static", "pop", "zoom"),
    "documentary": Preset("Documentary", "Georgia", ("#23211e", "#d3b893", "#ffffff"),
                          "documentary", "pan", "reveal", "fade"),
    "data": Preset("Data Storytelling", "Consolas", ("#101e2b", "#78eaff", "#f0fbff"),
                   "data", "static", "rise", "slide"),
    "product": Preset("Product Promo", "Arial", ("#1c1029", "#ffa6dd", "#ffffff"),
                      "product", "zoom", "pop", "cut"),
}

CSS = """
*{box-sizing:border-box}body{margin:0}main{overflow:hidden;position:relative;background:var(--bg);color:var(--ink);font-family:var(--font)}
.media,.wash,.overlay{position:absolute;inset:0;width:100%;height:100%;object-fit:cover}
.wash{background:linear-gradient(135deg,var(--bg),transparent 90%)}
.overlay{background:linear-gradient(0deg,#000d,transparent 58%);pointer-events:none}
.copy{position:absolute;z-index:3;left:8%;right:8%;bottom:22%;overflow-wrap:anywhere;white-space:pre-line;font-weight:700;font-size:var(--title);line-height:1.04}
.frame{position:absolute;z-index:2;pointer-events:none}
.cinematic .frame{inset:6%;border-top:2px solid var(--accent);border-bottom:2px solid var(--accent)}
.kinetic .copy{bottom:42%;text-align:center;text-transform:uppercase;letter-spacing:-.07em;text-shadow:.06em .06em var(--bg)}
.kinetic .frame{inset:32% 4%;transform:rotate(-8deg);background:var(--accent);mix-blend-mode:color}
.documentary .copy{right:18%;bottom:19%;border-left:.1em solid var(--accent);padding-left:.6em;font-size:calc(var(--title)*.71)}
.documentary .frame{inset:5% 5% auto;height:9%;border-bottom:1px solid var(--accent)}
.data .copy{bottom:31%;left:10%;right:10%;background:var(--bg);border-left:.16em solid var(--accent);padding:.5em;font-size:calc(var(--title)*.68)}
.data .frame{inset:10%;background:repeating-linear-gradient(90deg,transparent 0 11%,var(--accent) 11% 11.3%);opacity:.28;mask-image:linear-gradient(#000,transparent 70%)}
.product .media{clip-path:inset(5% 8% 23% round 8%);object-fit:contain}
.product .copy{bottom:15%;text-align:center;color:var(--ink);font-size:calc(var(--title)*.78)}
.product .frame{inset:4% 7% 22%;border:3px solid var(--accent);border-radius:8%}
.subtitle{position:absolute;z-index:5;left:7%;right:7%;text-align:center;white-space:pre-line;overflow-wrap:anywhere;paint-order:stroke fill}
.subtitle.bottom{bottom:6%}.subtitle.top{top:7%}.subtitle.center{top:47%}
.subtitle mark{color:var(--accent);background:transparent}
"""


def composition(scene, width, height, preset, subtitles):
    bg, accent, ink = preset.colors
    font = preset.font
    media_parts, text_parts, track = [], [], 0
    for layer in scene["layers"]:
        start, end = layer["start"], layer["end"]
        timing = f'data-on="{start}" data-off="{end}"'
        if layer["role"] == "image":
            media_parts.append(f'<img class="media layer" {timing} src="{layer["file"]}">')
        elif layer["role"] == "video":
            # HyperFrames captures native video frames using its standard clip contract.
            track += 1
            media_parts.append(f'<video id="media-{track}" class="media layer clip" {timing} muted playsinline '
                               f'data-start="{start}" data-duration="{end-start:.8f}" data-track-index="{track}" '
                               f'src="{layer["file"]}"></video>')
        elif layer["role"] == "text":
            text_parts.append(f'<div class="copy layer" {timing}>{html.escape(layer["text"])}</div>')
    cues = []
    for cue in scene["captions"]:
        words = cue.get("words", [])
        content = html.escape(cue["text"])
        if words:
            content = " ".join(
                f'<span data-word-start="{w["start"]}" data-word-end="{w["end"]}">{html.escape(w["text"])}</span>'
                for w in words
            )
        style = (f"font-family:{subtitles.font};color:{subtitles.color};"
                 f"font-size:{round(min(width,height)*subtitles.size/100)}px;"
                 f"-webkit-text-stroke:{min(width,height)*subtitles.outline/100:g}px #000")
        cues.append(f'<div class="subtitle layer {subtitles.position}" style="{style}" '
                    f'data-on="{cue["start"]}" data-off="{cue["end"]}">{content}</div>')
    duration = scene["duration"]
    return f"""<!doctype html><meta charset="utf-8"><style>{CSS}</style>
    <main class="{preset.layout}" data-composition-id="root" data-start="0" data-duration="{duration}"
      data-width="{width}" data-height="{height}" style="width:{width}px;height:{height}px;
      --bg:{bg};--accent:{accent};--ink:{ink};--font:{font};--title:{round(min(width,height)*0.084)}px">
    <div class="wash"></div>{''.join(media_parts)}<div class="overlay"></div><div class="frame"></div>{''.join(text_parts)}{''.join(cues)}
    </main>
    <script>
    const nodes = [...document.querySelectorAll('.layer')], words = [...document.querySelectorAll('[data-word-start]')];
    const duration={duration}, camera={json.dumps(scene["camera"])}, motion={json.dumps(preset.motion)};
    let time=0;
    function seek(t){{
      time=t;
      nodes.forEach(el=>{{
        const start=+el.dataset.on, end=+el.dataset.off;
        const p=Math.min(1,Math.max(0,(t-start)/(end-start))), intro=Math.min(1,p*5);
        el.style.visibility=t>=start&&t<end?'visible':'hidden';
        if(el.classList.contains('media')){{
          let scale=1, x=0;
          if(camera==='pan'){{scale=1.16;x=(p-.5)*12;}}
          if(camera==='zoom')scale=1+p*.22;
          if(camera==='ken-burns'){{scale=1.09+p*.14;x=(p-.5)*10;}}
          el.style.transform='translateX('+x+'%) scale('+scale+')';
        }} else if(el.classList.contains('copy')) {{
          el.style.opacity=intro;
          if(motion==='rise')el.style.transform='translateY('+((1-intro)*55)+'%)';
          if(motion==='pop')el.style.transform='scale('+(.82+intro*.18)+')';
          if(motion==='reveal')el.style.clipPath='inset(0 '+((1-intro)*100)+'% 0 0)';
        }}
      }});
      words.forEach(el=>{{el.style.color=t>=+el.dataset.wordStart&&t<+el.dataset.wordEnd?'var(--accent)':'';}});
      return tl;
    }}
    const tl={{duration:()=>duration,totalDuration:()=>duration,seek,pause:()=>tl,play:()=>tl,
      time:t=>t===undefined?time:seek(t),totalTime:t=>t===undefined?time:seek(t),paused:()=>true}};
    seek(0);window.__timelines={{root:tl}};
    </script>"""
