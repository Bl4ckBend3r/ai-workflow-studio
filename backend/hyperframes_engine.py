"""Layer motion for trusted HyperFrames templates."""
import html
import json


CSS = """
.hf2-content{position:absolute;inset:0;z-index:3;pointer-events:none}
.hf2 .media{clip-path:none;object-fit:cover}
.hf2[data-mask=rounded] .media{clip-path:inset(7% 9% 22% round 8%)}
.hf2[data-mask=diagonal] .media{clip-path:polygon(0 0,100% 0,100% 83%,0 100%)}
.hf2[data-mask=oval] .media{clip-path:ellipse(47% 42% at 50% 45%)}
.hf2[data-depth=on] .media[data-foreground]{mask-image:linear-gradient(90deg,transparent 4%,#000 55%)}
.hf2[data-mask] .media.timeline-graphic{clip-path:none;object-fit:contain;mask-image:none}
.hf2[data-gradient=none] .overlay{background:none}
.hf2[data-gradient=shade] .overlay{background:linear-gradient(0deg,#000c,transparent 64%)}
.hf2[data-gradient=spotlight] .overlay{background:radial-gradient(ellipse at 60% 35%,transparent 25%,#000b 100%)}
.hf2[data-shadow=none] .copy{text-shadow:none}
.hf2[data-shadow=soft] .copy{text-shadow:0 .06em .18em #000}
.hf2[data-shadow=strong] .copy{text-shadow:0 .07em .12em #000,0 0 .11em #000}
.hf2.hf2-wide .ve-bars{inset:12% 9% 19% 52%}
.hf2-wide.hf2-chart .copy{right:53%;bottom:16%}
.hf2-wide.hf2-chart .hf2-counter{top:26%;right:53%}
.hf2.hf2-square .ve-bars{inset:10% 10% 48%}
.hf2-square.ve-animated-infographics .copy{bottom:8%}
.hf2-safe .hf2-content{clip-path:inset(10% 12% 20% 8%)}
.hf2-safe .copy{bottom:28%;left:10%;right:14%}
.hf2-safe.ve-kinetic-typography .copy{bottom:38%}
.hf2-portrait.hf2-chart .copy{bottom:25%}
.hf2-square.hf2-chart .copy{bottom:9%}
.hf2-safe .ve-bars{inset:15% 16% 51% 11%}
.hf2-safe .subtitle.bottom{bottom:21%}
.hf2-safe .subtitle.top{top:12%}
.hf2-safe .subtitle{left:10%;right:14%}
.hf2-counter{position:absolute;z-index:3;top:51%;left:10%;right:14%;width:fit-content;
  padding:.2em .45em;background:var(--bg);border-left:.1em solid var(--accent);
  color:var(--accent);font:700 calc(var(--title)*1.2)/1.1 var(--font);font-variant-numeric:tabular-nums}
.hf2-counter small{display:block;color:var(--ink);font-size:.35em;overflow-wrap:anywhere}
.hf2-guide{position:absolute;inset:10% 12% 20% 8%;z-index:8;border:1px dashed #fff8;pointer-events:none}
"""


def counter_markup(counter):
    if counter is None:
        return ""
    suffix = html.escape(counter["suffix"])
    label = html.escape(counter["label"])
    return (f'<div class="hf2-counter" data-motion="counter" data-value="{counter["value"]}">'
            f'<span>0</span>{suffix}<small>{label}</small></div>')


# The render clock drives every layer. It can seek backwards or render frames out of order.
SCRIPT = """
const tracks = [...document.querySelectorAll('[data-motion]')];
const frame = (at, x=0, y=0, scale=1, opacity=1)=>({at,x,y,scale,opacity,rotation:0});
const cameraFrames = {
  static:[frame(0),frame(1)], pan:[frame(0,-6,0,1.16),frame(1,6,0,1.16)],
  zoom:[frame(0),frame(1,0,0,1.22)],
  'ken-burns':[frame(0,-5,0,1.12),frame(1,5,0,1.23)]
};
const pop = ['modern-motion-graphics','product-showcase'].includes(template);
const defaults = {
  media:cameraFrames[camera],
  title:[frame(0,0,pop?0:30,pop ? .82 : 1,0),frame(.23),frame(1)],
  overlay:[frame(0,0,0,.92,0),frame(.37),frame(1)],
  chart:[frame(0,0,12,1,0),frame(.16),frame(1)],
  counter:[frame(0,0,25,.85,0),frame(.19),frame(1)]
};
function seekLayers(t){
  tracks.forEach(el=>{
    const name=el.dataset.motion, spec=layerMotion[name] || {};
    const start=+(el.dataset.on ?? 0), end=+(el.dataset.off ?? duration);
    const phase=clamp((t-start)/(end-start));
    const begin=spec.start ?? 0, finish=spec.end ?? 1;
    const progress=clamp((phase-begin)/(finish-begin));
    const curve=spec.easing || easing;
    const keys=spec.keyframes?.length ? spec.keyframes : defaults[name];
    const next=keys.findIndex(key=>key.at>=progress);
    const right=keys[next<0?keys.length-1:next], left=keys[Math.max(0,next<0?keys.length-1:next-1)];
    const p=left===right?0:ease((progress-left.at)/(right.at-left.at),curve);
    const mix=key=>left[key]+(right[key]-left[key])*p;
    const depth=parallax*(el.hasAttribute('data-foreground') ? 1 : -.45);
    const shift=name==='media' ? depth*(progress-.5)*18 : 0;
    const scale=mix('scale')+(name==='media' ? Math.abs(depth)*.2 : 0);
    const rotation=mix('rotation');
    el.style.transform='translate('+(mix('x')+shift)+'%,'+mix('y')+'%) scale('+scale+') rotate('+rotation+'deg)';
    el.style.opacity=phase<begin?0:clamp(mix('opacity'));
    const intro=clamp(ease(clamp(progress/.5),curve));
    el.style.setProperty('--intro',intro);
    el.style.setProperty('--progress',ease(progress,curve));
    if(name==='counter')el.firstElementChild.textContent=Math.round(+el.dataset.value*intro);
    if(name==='title'){
      const words=[...el.querySelectorAll('.ve-word')];
      if(words.length)words.forEach((word,index)=>{
        const reveal=clamp(ease(clamp(progress*3.5-index/words.length),curve));
        word.style.opacity=reveal;
        word.style.transform='translateY('+((1-reveal)*70)+'%)';
      });
      else if(!pop)el.style.clipPath='inset(0 '+((1-intro)*100)+'% 0 0)';
    }
  });
}
"""


def timeline(visual):
    # Motion contains only finite numbers and validated layer/easing names.
    return f'const layerMotion={json.dumps(visual["motion"])}, parallax={visual["treatment"]["parallax"]};\n{SCRIPT}'


def placement_timeline(placements):
    return f"const positions={json.dumps(placements)};\n" + """
function seekPlacements(time) {
  for (const element of nodes) {
    if (element.dataset.placement === undefined) continue;
    const {transform, motion} = positions[+element.dataset.placement];
    const phase = clamp((time - +element.dataset.on) / (+element.dataset.off - +element.dataset.on));
    const start = motion.start ?? 0, end = motion.end ?? 1;
    const progress = clamp((phase-start)/(end-start));
    const keys = motion.keyframes || [];
    const index = keys.findIndex(key => key.at >= progress);
    const right = keys[index < 0 ? keys.length-1 : index];
    const left = keys[index < 0 ? keys.length-1 : Math.max(0,index-1)];
    const value = (key, fallback) => {
      if (!left) return fallback;
      if (left === right) return left[key];
      const step = ease((progress-left.at)/(right.at-left.at),motion.easing || 'linear');
      return left[key]+(right[key]-left[key])*step;
    };
    element.style.translate = ((transform.x ?? 0)+value('x',0))+'% '+((transform.y ?? 0)+value('y',0))+'%';
    element.style.rotate = ((transform.rotation ?? 0)+value('rotation',0))+'deg';
    element.style.scale = (transform.scale ?? 1)*value('scale',1);
    element.style.filter = 'opacity('+clamp((transform.opacity ?? 1)*value('opacity',1))+')';
  }
}
"""
