"""Fixed HyperFrames templates. Composition data is never executed as code."""
import html
import json
from dataclasses import dataclass

from backend import hyperframes_engine, reel_quality
from backend.visual_engine import CATALOG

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

VISUAL_CSS = """
.ve .overlay{background:linear-gradient(0deg,#0009,transparent 58%)}
.ve .frame{display:none}
.ve .wash{background:radial-gradient(ellipse at 68% 28%,var(--accent),transparent 65%);opacity:.2}
.ve .copy{bottom:20%;font-size:var(--title);line-height:1.04}
.ve-effect{position:absolute;inset:0;pointer-events:none;z-index:2;--progress:0;--intro:0}
.ve-effect i{display:block;position:absolute}
.ve-kinetic-typography .copy{bottom:35%;font-size:calc(var(--title)*1.32);letter-spacing:-.08em;text-align:center;text-transform:uppercase;text-shadow:.05em .05em var(--bg)}
.ve-word{display:inline-block}
.ve-ribbon i{inset:36% -9% 43%;background:var(--accent);opacity:.62;transform:rotate(-11deg) scaleX(var(--intro))}
.ve-animated-infographics .copy{bottom:13%;font-size:calc(var(--title)*.78);padding:.45em;background:var(--bg);border-left:3px solid var(--accent)}
.ve-bars{inset:12% 9% 42%;display:flex;align-items:end;gap:4%;border-bottom:1px solid var(--accent);background:repeating-linear-gradient(0deg,#fff1 0 1px,transparent 1px 24%)}
.ve-bars span{position:relative;display:flex;flex-direction:column;justify-content:end;width:100%;height:100%;min-width:0}
.ve-bars b{display:block;background:var(--accent);height:calc(var(--value)*var(--intro));min-height:1px;border-radius:4px 4px 0 0}
.ve-bars small{color:var(--ink);font:500 calc(var(--title)*.34)/1.1 Arial;overflow-wrap:anywhere;padding-top:.3em}
.ve-cinematic-storytelling .copy{bottom:17%;left:10%;border-left:3px solid var(--accent);padding-left:.6em}
.ve-letterbox i{inset:0;border-top:solid var(--bg) 26px;border-bottom:solid var(--bg) 30px;opacity:var(--intro)}
.ve-letterbox i+i{inset:11% 8%;border:0;border-top:1px solid var(--accent);border-bottom:1px solid var(--accent);transform:scaleX(var(--intro))}
.ve-parallax .copy{bottom:31%;max-width:80%;text-shadow:0 3px 15px var(--bg)}
.ve-depth i{inset:15% 15% 40%;border:2px solid var(--accent);transform:translateX(calc((var(--progress) - .5)*70%)) rotate(-20deg);opacity:.6}
.ve-depth i+i{inset:33% 24% 19%;background:var(--accent);transform:translateX(calc((.5 - var(--progress))*90%)) rotate(18deg);opacity:.22}
.ve-modern-motion-graphics .copy{bottom:33%;letter-spacing:-.045em;line-height:.96}
.ve-orbit i{width:75%;aspect-ratio:1;right:-16%;top:9%;border:15px solid var(--accent);border-radius:50%;transform:rotate(calc(var(--progress)*175deg)) scale(var(--intro));border-right-color:transparent}
.ve-orbit i+i{width:47%;right:10%;top:18%;border:3px dashed var(--ink);transform:rotate(calc(var(--progress)*-200deg)) scale(var(--intro))}
.ve-minimalist-editorial .copy{bottom:22%;left:10%;right:13%;font-weight:500;line-height:1.18}
.ve-minimalist-editorial .overlay{background:linear-gradient(0deg,var(--bg) 7%,transparent 80%)}
.ve-rule i{inset:12% 10%;border-top:1px solid var(--accent);border-bottom:1px solid var(--accent);transform:scaleX(var(--intro));transform-origin:left}
.ve-product-showcase .media{clip-path:inset(5% 10% 27% round 8%);object-fit:contain}
.ve-product-showcase .copy{text-align:center;bottom:10%;font-size:calc(var(--title)*.78)}
.ve-spotlight i{inset:6% 10% 28%;border:2px solid var(--accent);border-radius:9%;opacity:var(--intro);background:linear-gradient(112deg,transparent 32%,#fff5 50%,transparent 66%);background-size:230% 100%;background-position:calc(var(--progress)*170%) 0}
.ve-educational-explainer .copy{bottom:21%;padding:.55em;background:var(--bg);border:1px solid var(--accent);border-radius:.2em;font-size:calc(var(--title)*.74);line-height:1.27}
.ve-highlight i{inset:12% 10% auto;height:5%;background:var(--accent);clip-path:polygon(0 20%,100% 0,95% 90%,2% 100%);transform:scaleX(var(--intro));transform-origin:left}
.ve-highlight i+i{inset:28% 12% auto;height:2%;opacity:.55}
"""


def visual_overlay(visual, overlay, engine2=False):
    if overlay=="none":
        return ""
    body = "<i></i><i></i>"
    if overlay=="bars":
        if visual["bars"]:
            body = "".join(
                f'<span><b style="--value:{bar["value"]:g}%"></b><small>{html.escape(bar["label"])} · {bar["value"]:g}%</small></span>'
                for bar in visual["bars"])
        else:
            body = "".join(f'<span><b style="--value:{value}%"></b></span>' for value in (45,72,56,86))
    motion = f' data-motion="{"chart" if overlay=="bars" else "overlay"}"' if engine2 else ""
    return f'<div class="ve-effect ve-{overlay}"{motion} aria-hidden="true">{body}</div>'


def composition(scene, width, height, preset, subtitles, *, preview=False, react=False):
    from backend import scene_art
    art_css, art_markup, art_script = scene_art.compose(scene)
    if scene.get("illustration"):
        from backend import illustration
        art_css, art_markup, art_script = illustration.compose(scene)
    shot_script = ""
    if scene.get("direction"):
        from backend import director
        grade,foreground,shot_script = director.treatment(scene)
        art_css += grade
        art_markup += foreground
    bg, accent, ink = preset.colors
    font = preset.font
    visual = scene.get("visual")
    engine2 = visual is not None and visual.get("renderer") in {"hyperframes-2","remotion","blender"}
    template = visual["template"] if visual else ""
    if visual:
        bg, accent, ink = CATALOG["palettes"][visual["palette"]]["colors"]
        font = CATALOG["typography"][visual["typography"]]["font"]
    media_parts, text_parts, react_media, placements, track = [], [], [], [], 0
    for layer in scene["layers"]:
        start, end = layer["start"], layer["end"]
        timing = f'data-on="{start}" data-off="{end}"'
        if layer.get("transform") or layer.get("motion"):
            timing += f' data-placement="{len(placements)}"'
            placements.append(dict(transform=layer.get("transform") or {}, motion=layer.get("motion") or {}))
        graphic = layer.get("graphic")
        if engine2 and layer["role"] in {"image", "video", "text"}:
            motion_kind = "overlay" if graphic else "title" if layer["role"] == "text" else "media"
            timing += f' data-motion="{motion_kind}"'
            if layer["role"] in {"image","video"} and media_parts:
                timing += " data-foreground"
        media_class = "media layer timeline-graphic" if graphic else "media layer"
        if react and layer["role"] in {"image","video"}:
            target = f"react-media-{len(react_media)}"
            react_media.append(dict(id=target, file=layer["file"], role=layer["role"], start=start, end=end,
                                    graphic=bool(graphic)))
            media_parts.append(f'<div id="{target}" class="{media_class}" {timing}></div>')
        elif layer["role"] == "image":
            media_parts.append(f'<img class="{media_class}" {timing} src="{layer["file"]}">')
        elif layer["role"] == "video":
            # HyperFrames captures native video frames using its standard clip contract.
            track += 1
            media_parts.append(f'<video id="media-{track}" class="{media_class} clip" {timing} muted playsinline '
                               f'data-start="{start}" data-duration="{end-start:.8f}" data-track-index="{track}" '
                               f'src="{layer["file"]}"></video>')
        elif layer["role"] == "text":
            copy = html.escape(layer["text"])
            if template=="kinetic-typography":
                copy = " ".join(f'<span class="ve-word">{word}</span>' for word in copy.split())
            text_parts.append(f'<div class="copy layer" {timing}>{copy}</div>')
    cues = []
    caption_px, caption_pos, _, caption_fit = reel_quality.caption_metrics(scene,(width,height),subtitles)
    for cue in scene["captions"]:
        words = cue.get("words", [])
        content = html.escape(cue["text"])
        if words:
            content = " ".join(
                f'<span data-word-start="{w["start"]}" data-word-end="{w["end"]}">{html.escape(w["text"])}</span>'
                for w in words
            )
        style = (f"font-family:{subtitles.font};color:{subtitles.color};"
                 f"font-size:{caption_px}px;"
                 f"-webkit-text-stroke:{min(width,height)*subtitles.outline/100:g}px #000")
        if caption_fit:
            style += ";left:13%;right:13%;bottom:22%"
        cues.append(f'<div class="subtitle layer {caption_pos}" style="{style}" '
                    f'data-on="{cue["start"]}" data-off="{cue["end"]}">{content}</div>')
    duration = scene["duration"]
    security = '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; img-src data:; style-src \'unsafe-inline\'; script-src \'unsafe-inline\'">' if preview else ""
    playback = (f"const fit=()=>document.querySelector('main').style.zoom=Math.min(innerWidth/{width},innerHeight/{height});"
                "addEventListener('resize',fit);fit();"
                "requestAnimationFrame(function tick(t){seek((t/1000)%duration);requestAnimationFrame(tick)});") if preview else ""
    layout = f"ve ve-{template}" if visual else preset.layout
    overlay = visual_overlay(visual, visual["overlay"], engine2) if visual else ""
    easing = visual["easing"] if visual else "linear"
    content = "".join(text_parts + cues)
    treatment = ""
    if engine2:
        layout += " hf2 " + ("hf2-wide" if width > height else "hf2-square" if width == height else "hf2-portrait")
        if not scene.get("illustration") and (visual["bars"] or visual["overlay"] == "bars"):
            layout += " hf2-chart"
            if visual["overlay"] != "bars":
                overlay += visual_overlay(visual, "bars", engine2)
        style = visual["treatment"]
        depth = "on" if style["parallax"] else "off"
        treatment = (f' data-mask="{style["mask"]}" data-gradient="{style["gradient"]}"'
                     f' data-shadow="{style["shadow"]}" data-depth="{depth}"')
        safe = height > width and visual["safeZones"]
        if safe:
            layout += " hf2-safe"
        counter = hyperframes_engine.counter_markup(visual["counter"])
        content = f'<div class="hf2-content">{counter}{content}</div>'
        if preview and safe:
            content += '<div class="hf2-guide" aria-hidden="true"></div>'
    css = (CSS + (VISUAL_CSS if visual else "") + (hyperframes_engine.CSS if engine2 else "")
           + ".media.layer.timeline-graphic{object-fit:contain;clip-path:none;mask-image:none}" + art_css)
    markup = f"""
    <main class="{layout}"{treatment} data-composition-id="root" data-start="0" data-duration="{duration}"
      data-width="{width}" data-height="{height}" style="width:{width}px;height:{height}px;
      --bg:{bg};--accent:{accent};--ink:{ink};--font:{font};--title:{round(min(width,height)*0.084)}px">
    <div class="wash"></div>{''.join(media_parts)}<div class="overlay"></div><div class="frame"></div>{overlay}{art_markup}{content}
    </main>"""
    script = f"""
    const nodes = [...document.querySelectorAll('.layer')], words = [...document.querySelectorAll('[data-word-start]')];
    const duration={duration}, camera={json.dumps(scene["camera"])}, motion={json.dumps(preset.motion)};
    const template={json.dumps(template)}, easing={json.dumps(easing)}, effect=document.querySelector('.ve-effect');
    const clamp=n=>Math.min(1,Math.max(0,n));
    function ease(p,curve=easing){{
      if(curve==='ease-in')return p*p;
      if(curve==='ease-out')return 1-(1-p)**3;
      if(curve==='ease-in-out')return p*p*(3-2*p);
      if(curve==='back-out')return 1+2.7*(p-1)**3+1.7*(p-1)**2;
      return p;
    }}
    {hyperframes_engine.timeline(visual) if engine2 else ''}
    {hyperframes_engine.placement_timeline(placements) if placements else ''}
    {art_script}
    {shot_script}
    let time=0;
    function seek(t){{
      time=t;
      {'art(clamp(t/duration));' if art_script else ''}
      if(effect && !{json.dumps(engine2)}){{
        effect.style.setProperty('--progress',ease(clamp(t/duration)));
        effect.style.setProperty('--intro',clamp(ease(clamp(t/(duration*.45)))));
      }}
      nodes.forEach(el=>{{
        const start=+el.dataset.on, end=+el.dataset.off;
        const progress=clamp((t-start)/(end-start)), p=ease(progress), intro=clamp(ease(clamp(progress*5)));
        el.style.visibility=t>=start&&t<end?'visible':'hidden';
        if({json.dumps(engine2)})return;
        if(el.classList.contains('media') && !el.classList.contains('timeline-graphic')){{
          let scale=1, x=0;
          if(camera==='pan'){{scale=1.16;x=(p-.5)*12;}}
          if(camera==='zoom')scale=1+p*.22;
          if(camera==='ken-burns'){{scale=1.09+p*.14;x=(p-.5)*10;}}
          el.style.transform='translateX('+x+'%) scale('+scale+')';
        }} else if(el.classList.contains('copy')) {{
          el.style.opacity=intro;
          if(template==='kinetic-typography'){{
            [...el.children].forEach((word,index)=>{{
              const phase=ease(clamp(progress*5-index/Math.max(1,el.children.length)));
              word.style.opacity=clamp(phase);
              word.style.transform='translateY('+((1-phase)*65)+'%) scale('+(.65+.35*phase)+')';
            }});
          }} else if(['animated-infographics','minimalist-editorial','educational-explainer'].includes(template) || (!template&&motion==='reveal')){{
            el.style.clipPath='inset(0 '+((1-intro)*100)+'% 0 0)';
          }} else if(['modern-motion-graphics','product-showcase'].includes(template) || (!template&&motion==='pop')){{
            el.style.transform='scale('+(.82+ease(clamp(progress*5))*.18)+')';
          }} else if(template || motion==='rise')el.style.transform='translateY('+((1-intro)*55)+'%)';
        }}
      }});
      {'seekLayers(t);' if engine2 else ''}
      {'seekPlacements(t);' if placements else ''}
      {'directShot(t);' if shot_script else ''}
      words.forEach(el=>{{el.style.color=t>=+el.dataset.wordStart&&t<+el.dataset.wordEnd?'var(--accent)':'';}});
      return tl;
    }}
    const tl={{duration:()=>duration,totalDuration:()=>duration,seek,pause:()=>tl,play:()=>tl,
      time:t=>t===undefined?time:seek(t),totalTime:t=>t===undefined?time:seek(t),paused:()=>true}};
    """
    if react:
        return css, markup, script, react_media
    return (f'<!doctype html><meta charset="utf-8">{security}<style>{css}</style>{markup}'
            f'<script>{script}seek(0);window.__timelines={{root:tl}};{playback}</script>')
