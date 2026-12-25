"""Trusted HyperFrames and Remotion scene elements driven by the existing seek clock."""
import html
import json
import re


def keywords(text):
    tokens = re.findall(r"[^\W\d_]+", text)
    return list(dict.fromkeys(t for t in tokens if len(t)>3))[:4] or tokens[:3]


def compose(scene):
    mode = scene.get("productionMode")
    if mode not in {"2d","whiteboard","motion","comic","3d"}:
        return "","",""
    if scene.get("visual",{}).get("composition"):
        from backend import scene_composition
        return scene_composition.compose(scene)
    words = keywords(scene["story"])
    subject = scene["subject"]
    if mode=="comic":
        caption = html.escape(" ".join(scene["story"].split()[:10]))
        return """
        main .media{filter:contrast(1.35) saturate(.8);inset:6%;width:88%;height:72%;border:5px solid #111}
        main{background:#ffefd6}main .overlay{display:none}
        .bubble{position:absolute;top:10%;left:10%;max-width:76%;padding:.55em .9em;
          background:white;color:#111;font:bold calc(var(--title)*.54) Arial;border:3px solid #111;
          border-radius:1.4em;box-shadow:4px 5px #111;transform-origin:20% 100%}
        .bubble:after{content:'';position:absolute;left:20%;bottom:-1em;border:1em solid transparent;
          border-left-color:#111;border-top:none;transform:rotate(25deg)}
        """, f'<div class="bubble">{caption}</div>', """
        const bubble = document.querySelector('.bubble');
        function art(p){bubble.style.transform='scale('+ease(clamp(p*6),'ease-out')+')'}
        """
    if mode=="motion" and scene["visual"].get("bars"):
        return "","",""
    if mode=="motion" and subject=="water":
        return """
        .river{position:absolute;inset:14% 6% 25%;width:88%;height:61%;object-fit:contain}
        """,'<canvas class="river" width="600" height="600"></canvas>',"""
        const river=document.querySelector('.river').getContext('2d');
        function art(p){
          river.clearRect(0,0,600,600);
          const course=new Path2D('M30 90 C550 60 510 280 250 270 S90 475 570 500');
          river.lineCap='round';river.lineWidth=88;river.strokeStyle='#1e577b';river.stroke(course);
          river.strokeStyle='#83dfe9';river.lineWidth=6;
          river.setLineDash([25,38]);river.lineDashOffset=-p*280;river.stroke(course);
          river.setLineDash([]);
          for(let i=0;i<5;i++){
            let t=(p+i/5)%1, x=30+540*t, y=90+410*t;
            if(t<.5){let v=t*2; x=30+520*3*v*(1-v)**2+480*3*v*v*(1-v)+220*v**3;
              y=90-30*3*v*(1-v)**2+190*3*v*v*(1-v)+180*v**3}
            else{let v=(t-.5)*2;x=250-260*3*v*(1-v)**2-160*3*v*v*(1-v)+320*v**3;
              y=270-10*3*v*(1-v)**2+205*3*v*v*(1-v)+230*v**3}
            river.beginPath();river.arc(x,y,10,0,Math.PI*2);river.fillStyle='#ffdc85';river.fill();
          }
        }
        """
    if mode=="whiteboard" and not subject:
        terms = "".join(f'<b>{html.escape(word)}</b>' for word in words)
        return """
        main{background:#fffaf0;color:#16344d}main .overlay,main .wash{display:none}
        .notes{position:absolute;inset:10% 12% 30%;display:grid;align-content:center;
          gap:.75em;font:italic 600 calc(var(--title)*.7) 'Segoe Print',sans-serif;overflow-wrap:anywhere}
        .notes b{border-bottom:2px solid #197c7d;padding-bottom:.2em}
        """,f'<div class="notes">{terms}</div>',"""
        const notes=[...document.querySelectorAll('.notes b')];
        function art(p){notes.forEach((note,i)=>{
          const progress=clamp(p*notes.length*1.25-i);
          note.style.clipPath='inset(0 '+(100-progress*100)+'% 0 0)';
        })}
        """
    if mode=="2d" and not subject:
        return """
        .cutout{position:absolute;inset:15% 12% 32%;display:grid;place-content:center;
          color:#172737;background:#f5e8c9;padding:.9em;font:700 calc(var(--title)*.55) var(--font);overflow-wrap:anywhere}
        """,f'<div class="cutout">{html.escape(scene["story"])}</div>',"""
        const card=document.querySelector('.cutout');
        function art(p){
          const enter=ease(clamp(p*3),'ease-out');
          card.style.transform='translateY('+((1-enter)*120)+'%) rotate('+((1-enter)*-9)+'deg)';
        }
        """
    if mode=="motion" or not subject:
        terms = "".join(f'<strong>{html.escape(word)}</strong>' for word in words)
        return """
        .steps{position:absolute;inset:12% 10% 27%;display:flex;flex-direction:column;
          justify-content:center;gap:.45em;font:700 calc(var(--title)*.74) var(--font);overflow-wrap:anywhere}
        .steps strong{border-left:.1em solid var(--accent);padding-left:.5em}
        .steps strong+strong:before{content:'';display:block;color:var(--accent);font-size:.75em}
        """,f'<div class="steps">{terms}</div>',"""
        const terms = [...document.querySelectorAll('.steps strong')];
        function art(p){terms.forEach((term,i)=>{
          const v=ease(clamp(p*(terms.length+1)-i),'ease-out');
          term.style.opacity=v;term.style.transform='translateY('+((1-v)*45)+'%)';
        })}
        """
    # The 3D renderer handles the actual mesh. This drawing is its browser fallback.
    config = json.dumps(dict(subject=subject,board=mode=="whiteboard",match=scene.get("transition")=="match"))
    return """
        .drawing{position:absolute;left:7%;width:86%;height:65%;top:7%;object-fit:contain}
        main.paper{background:#faf8ef;color:#242b33}
        main.paper .wash,main.paper .overlay{display:none}
    """,'<canvas class="drawing" width="600" height="600"></canvas>',"const drawing="+config+";"+DRAW


DRAW = """
const canvas=document.querySelector('.drawing'), ctx=canvas.getContext('2d');
if(drawing.board)document.querySelector('main').classList.add('paper');
const shapes={
 leaf:[['M300 490 Q50 375 105 170 Q245 180 300 55 Q360 180 495 170 Q550 375 300 490Z','#75ad69'],
       ['M300 530 L300 135 M300 260 L170 220 M300 335 L430 250 M300 410 L200 355',null]],
 water:[['M300 45 Q125 290 125 365 A175 175 0 0 0 475 365 Q475 290 300 45Z','#48bce3'],
        ['M185 350 Q180 415 245 440',null]],
 planet:[['M300 100 A200 200 0 1 1 299 100Z','#1d88be'],
         ['M155 175 L230 140 L285 210 L241 295 L315 355 L265 455 L215 350 L142 285Z','#7cba72'],
         ['M380 142 L472 230 L395 290 L345 250Z','#c6d889']],
 sun:[['M300 155 A145 145 0 1 1 299 155Z','#ffd16a'],
      ['M300 50V118 M300 482V550 M50 300H118 M482 300H550 M129 129L172 172 M428 428L471 471 M129 471L172 428 M428 172L471 129',null]],
 book:[['M300 175 Q211 118 68 156 L68 465 Q197 420 300 481 Q400 420 532 465 L532 156 Q380 118 300 175Z','#ffe7af'],
       ['M300 175V481 M120 219L240 230 M120 270L240 281 M360 230L480 219 M360 281L480 270',null]]
};
function art(p){
 ctx.clearRect(0,0,600,600);ctx.save();ctx.translate(300,300);
 const phase=ease(p,'ease-in-out');
 if(!drawing.board){
   if(drawing.subject==='water')ctx.translate(0,160*(phase-(drawing.match?0:.5)));
   if(drawing.subject==='leaf')ctx.rotate(.34*Math.sin(phase*Math.PI*2));
   if(drawing.subject==='planet'||drawing.subject==='sun')ctx.rotate(phase*.8);
   if(drawing.subject==='book')ctx.scale(.65+.35*phase,1);
 }
 ctx.translate(-300,-300);ctx.lineJoin='round';ctx.lineCap='round';
 ctx.strokeStyle=drawing.board?'#232932':'#fff4d8';ctx.lineWidth=drawing.board?7:5;
 shapes[drawing.subject].forEach(([path,color],i)=>{
   const shape=new Path2D(path);
   const progress=clamp(p*shapes[drawing.subject].length*1.35-i);
   if(drawing.board){ctx.setLineDash([2600,2600]);ctx.lineDashOffset=2600*(1-progress)}
   if(color && (!drawing.board||progress===1)){
     ctx.fillStyle=color;ctx.globalAlpha=drawing.board?.22:1;ctx.fill(shape);ctx.globalAlpha=1;
   }
   ctx.stroke(shape);
 });
 ctx.restore();
}
"""
