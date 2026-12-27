"""Reusable illustrated sets. All paths and drawing operations are local constants."""
import json


def compose(scene):
    if scene["illustration"].get("style")=="code":
        from backend import code_video
        return code_video.compose(scene)
    if scene["illustration"].get("style")=="editorial":
        from backend import editorial
        return editorial.compose(scene)
    settings = dict(scene["illustration"],variation=scene.get("variation",0),
                    beat=scene.get("beat"),
                    words=scene.get("story","").split()[:10],
                    bars=scene["visual"].get("bars",[]),motion=scene["visual"].get("motion",{}).get("media",{}))
    payload = json.dumps(settings).replace("<","\\u003c")
    css = ".studio-world{position:absolute;inset:0;width:100%;height:100%;z-index:3}"
    return css,'<canvas class="studio-world" width="1080" height="1920"></canvas>',"const design="+payload+";\n"+DRAW


DRAW = """
const pen=document.querySelector('.studio-world').getContext('2d');
const {style,action,pose,expression,variation,bars}=design;
const paper=style==='paper', comic=style==='cartoon', deep=style==='parallax';
const ink='#263552', gold='#ffc144', milk='#fffae5', green='#23846d';
const colors={
 flat:['#84dce7','#fff2c7','#47ac85','#0a645d'],
 cartoon:['#70d6ff','#fff3b1','#80cb59','#288554'],
 parallax:['#65b9da','#ffecda','#61aa91','#18475c'],
 paper:['#85b9c9','#f9e1b9','#72a77b','#305c57'],
 motion:['#2a4168','#6278ae','#41999d','#193855'],
 infographic:['#c9eeea','#ffffeb','#79bbaf','#275973']
}[style];
function paint(shape,fill,line=0,stroke=ink){
  if(fill){pen.fillStyle=fill;pen.fill(shape)}
  if(line||comic){pen.strokeStyle=stroke;pen.lineWidth=line||2.6;pen.stroke(shape)}
}
function path(d,fill,line=0,color=ink){paint(new Path2D(d),fill,line,color)}
function oval(x,y,w,h,fill,line=0){
  const shape=new Path2D();shape.ellipse(x,y,w,h,0,0,Math.PI*2);paint(shape,fill,line)
}
function layer(x,y,scale,angle,draw){
  pen.save();pen.translate(x,y);pen.rotate(angle);pen.scale(scale,scale);
  if(paper){pen.shadowColor='#17234355';pen.shadowBlur=6;pen.shadowOffsetY=4}
  draw();pen.restore()
}
function flower(x,y,s,angle,color){
  layer(x,y,s,angle,()=>{
    path('M-8 0 Q-25 185 4 510 L20 510 Q-10 185 9 0Z',green);
    for(let i=0;i<3;i++)layer(0,115+i*74,1,i%2?-.25:.2,()=>{
      if(i%2)pen.scale(-1,1);
      path('M0 0 Q36 -83 112 -44 Q90 26 0 0','#63b760');
      path('M0 0 Q48 -19 88 -36',null,2,green)
    });
    for(let i=0;i<9;i++)layer(0,0,1,i*2*Math.PI/9,()=>{
      path('M-13 0 Q-46 -65 -11 -85 Q0 -94 13 -84 Q46 -60 13 0Z',color);
      path('M0 -20 Q-8 -47 1 -73',null,3,'#ffffff82')
    });
    oval(0,0,41,37,'#e28d2f');oval(0,-6,39,32,gold);
    for(let i=0;i<23;i++){
      const a=i*2.4,r=Math.sqrt(i)*6;oval(r*Math.sin(a),r*Math.cos(a)-6,2.4,2.4,'#a85e24')
    }
  })
}
function bee(x,y,scale,tilt,t,pollen){
  const {keyframes:keys,start,end,easing:curve}=design.motion;
  if(keys?.length){
    const p=clamp((t/duration-start)/(end-start));
    const a=keys.filter(k=>k.at<=p).at(-1)||keys[0], b=keys.find(k=>k.at>=p)||keys.at(-1);
    const q=a===b?0:ease((p-a.at)/(b.at-a.at),curve||easing);
    const mix=k=>a[k]+(b[k]-a[k])*q;
    x+=mix('x')*5.4;y+=mix('y')*9.6;scale*=mix('scale');tilt+=mix('rotation')*Math.PI/180;
    pen.globalAlpha=mix('opacity');
  }
  layer(x,y,scale,tilt,()=>{
    const wing=Math.cos(t*84)*.34;
    for(const side of [-1,1])layer(-19,side*7,1,wing+side*.4,()=>{
      path('M0 0 C-111 -37 -40 -113 -10 -67 Q8 -37 0 0','#ebffffce',2,'#83bed8');
      path('M0 0 Q-13 -50 -40 -68 M-15 -39 L-43 -34',null,1.8,'#92c6da')
    });
    for(let i=0;i<3;i++)layer(i*20-23,19,1,Math.sin(t*9+i)*.15,()=>{
      path('M0 0 Q-7 23 7 28 L14 32',null,5)
    });
    path('M-38 -9 L-62 7 L-36 12Z',ink);
    oval(-9,0,44,32,gold,3);
    pen.save();const mask=new Path2D();mask.ellipse(-9,0,44,32,0,0,Math.PI*2);pen.clip(mask);
    for(const x of [-43,-14,15])path('M'+x+' -38 q18 34 3 76 h14 q16 -42 -3 -76Z',ink);
    pen.restore();
    oval(35,-7,31,31,'#ffde72',3);
    path('M21 -33 Q6 -60 -8 -55 M40 -38 Q46 -63 62 -60',null,3);
    oval(-8,-55,5,5,ink);oval(62,-60,5,5,ink);
    for(const ex of [28,51]){
      const blink=t%2.1<.09;
      oval(ex,-11,5,blink?1:expression==='curious'?9:7,ink);
      if(!blink)oval(ex+1,-14,1.9,1.9,milk)
    }
    oval(18,1,6,3,'#f08b62');oval(58,1,5,3,'#f08b62');
    path(expression==='focused'?'M33 8 L44 7':'M33 5 Q40 17 48 4',null,2.7);
    if(pollen)for(let i=0;i<9;i++)oval(-36+i*6,28+3*Math.sin(i),4,4,'#ff9b27')
  });
  pen.globalAlpha=1
}
function garden(t,travel){
  const grad=pen.createLinearGradient(0,0,0,650);
  grad.addColorStop(0,colors[0]);grad.addColorStop(1,colors[1]);pen.fillStyle=grad;pen.fillRect(-60,-60,680,1100);
  for(let i=0;i<3;i++)layer(35+i*224+travel*.3+t*12,105+i%2*92,1,0,()=>{
    path('M-100 0 Q-93 -27 -59 -19 Q-36 -100 24 -42 Q69 -47 87 0Z','#ffffff92')
  });
  layer(travel*.45,0,1,0,()=>path('M-80 480 Q5 299 170 390 T450 366 L640 323 V1050 H-80Z',colors[2]));
  layer(travel,0,1,0,()=>{
    path('M-70 530 Q110 366 278 499 T650 468 V1030 H-70Z',colors[3]);
    for(let i=0;i<24;i++)layer(i*27-45,540+Math.sin(i)*44,1,.08*Math.sin(t*4+i),()=>{
      path('M0 140 Q29 40 14 0 Q57 32 30 180Z','#52a77c')
    })
  })
}
function diagram(p){
  layer(270,390,1,0,()=>{
    path('M-220 -190 H220 V190 H-220Z',milk,5,ink);
    const data=bars.length?bars:[];
    if(data.length){
      pen.textAlign='center';pen.font='bold 18px Segoe UI';
      for(let i=0;i<data.length;i++){
        const x=(i-(data.length-1)/2)*390/data.length,h=data[i].value*2.5*ease(clamp(p*2-i*.18));
        pen.fillStyle=i%2?green:'#ed7655';pen.fillRect(x-32,116-h,64,h);
        pen.fillStyle=ink;pen.fillText(Math.round(h/2.5)+'%',x,105-h);pen.fillText(data[i].label,x,147,90)
      }
    }else if(action==='explain'||action==='compare'){
      const words=design.words, rows=Math.ceil(words.length/2);
      pen.textAlign='center';pen.font='bold 34px Segoe UI';
      for(let i=0;i<rows;i++){
        const q=ease(clamp(p*2-i*.19));
        if(!q)continue;
        const label=words.slice(2*i,2*i+2).join(' ');
        layer(0,(i-(rows-1)/2)*58,1,0,()=>{
          pen.globalAlpha=q;pen.fillStyle=i%2?green:ink;
          pen.fillText(label,0,12+(1-q)*36,365)
        })
      }
    }else{
      // Presenter demonstrates a path between two locations.
      path('M-182 80 Q-80 -140 8 4 T183 -71',null,4,green);
      const q=ease(p);
      layer(-168+336*q,60-134*Math.sin(q*5.2),.62,.12,()=>{
        path('M-52 -30 L64 0 L-53 34 L-28 1Z','#f57552',3);
        path('M-28 1 L64 0 L-38 12Z',gold)
      })
    }
  })
}
function seedling(p,beat){
  const root=ease(clamp((p-beat)*3)), grow=ease(clamp((p-beat-.18)*3.2));
  const dirt=pen.createLinearGradient(0,510,0,960);
  dirt.addColorStop(0,'#9b6647');dirt.addColorStop(1,'#482b32');
  pen.fillStyle=dirt;pen.fillRect(0,528,540,470);
  path('M0 530 Q115 489 270 525 T540 510 V550 H0Z','#784430');
  for(let i=0;i<60;i++)oval((i*113)%540,570+(i*37)%360,5+i%6,3,'#e5ad7040');
  layer(270,600,1,0,()=>{
    pen.save();
    pen.beginPath();pen.rect(-120,0,240,root*170);pen.clip();
    path('M0 0 Q30 44 2 89 Q-7 121 13 158 M8 64 Q34 82 44 105 M-1 103 Q-30 118 -36 140',null,7,milk);
    pen.restore();
    pen.save();
    pen.beginPath();pen.rect(-120,-270*grow,240,270*grow);pen.clip();
    path('M0 0 Q-34 -40 -8 -104 Q12 -168 5 -270',null,12,green);
    pen.restore();
    layer(-7,0,1,-.38*root,()=>path('M0 36 Q-86 -5 -33 -52 Q-3 -68 0 36','#e9b468',2));
    layer(7,0,1,.38*root,()=>path('M0 36 Q86 -5 33 -52 Q3 -68 0 36','#e9b468',2));
    layer(5,-270*grow,Math.max(.001,grow),0,()=>{
      path('M0 0 Q-107 11 -110 -66 Q-37 -85 0 0','#569e43');
      path('M0 0 Q96 11 109 -79 Q48 -93 0 0','#80c64b');
      path('M-80 -49 L0 0 78 -53',null,3,green)
    })
  })
}
function pollination(p,t,phase){
  const beat=design.beat==null ? .43 : clamp(design.beat/duration);
  const q=ease(clamp((p-beat)*3.8));
  if(action==='seed'){seedling(p,beat);return}
  const close=action==='nectar'||action==='collect';
  const first=action==='arrive'||close;
  const flight=action==='flight';
  const target=first?155:391;
  const move=ease(clamp(p/Math.max(.3,beat+.12)));
  const x=flight?155+236*move:close?270:action==='arrive'?97+58*move:391;
  const y=flight?390-143*Math.sin(Math.PI*move):close?350+40*q:action==='arrive'?390-140*(1-move):390;
  const bob=5*Math.sin(t*5+phase);
  const zoom=close?1.54:1;
  layer(270,436,zoom,0,()=>{
    pen.translate(-270,-436);
    const fy=close?492:490;
    if(!close)flower(155,490,1.14,.035*Math.sin(t*2),'#fb7879');
    flower(close?270:391,fy,close?1.38:1.04,-.035*Math.sin(t*2),close?'#fb7879':'#fff9ec');
    const cx=close?270:target;
    if(action==='collect'){
      for(let j=0;j<7;j++){
        const dx=(j-3)*13;
        path('M'+(cx+dx)+' '+(fy+5)+' q-5 -14 0 -29',null,3,'#a85e24');
        oval(cx+dx,fy-24,5,8,'#f5bb2a',1)
      }
    }
    if(action==='nectar'){
      layer(cx,fy-13,1,0,()=>{
        path('M0 -46 Q-43 4 -19 20 Q0 36 19 20 Q43 4 0 -46','#ffed90',3,'#c67a20');
        path('M-12 0 Q-16 9 -9 14',null,4,milk)
      });
      path('M'+(x+45)+' '+(y+12+bob)+' Q'+(x+68)+' '+(y+54)+' '+(cx+3)+' '+(fy-18),null,5,ink);
    }
    if(action==='collect'||action==='transfer'){
      const transfer=action==='transfer';
      for(let j=0;j<9;j++){
        const a=j*2.39, r=16+j%3*8;
        const u=ease(clamp((p-beat-j*.012)*4.5));
        const k=transfer?1-u:u;
        const px=cx+r*Math.cos(a),py=fy-24+r*Math.sin(a);
        oval(px+(x-28+6*j-px)*k,py+(y+34+bob-py)*k-26*Math.sin(u*Math.PI),4,4,'#ffb229',1)
      }
      if(transfer){
        path('M391 489 Q372 460 390 443',null,8,green);
        oval(391,443,15,8,'#75bf55',2)
      }
    }
    bee(x,y+bob,close?1.27:1.13,flight ? .26*Math.sin((move-.5)*Math.PI) : .09*Math.sin(t*3),t,
        flight||action==='collect'&&q>.75||action==='transfer'&&q<.75)
  })
}
function art(p){
  pen.setTransform(2,0,0,2,0,0);pen.lineJoin='round';pen.lineCap='round';
  const t=p*duration, travel=(deep?48:13)*Math.sin(p*Math.PI), phase=variation%13*.47;
  garden(t,travel);
  const demonstration=['explore','explain','compare'].includes(action)||style==='infographic'&&bars.length;
  if(demonstration){
    diagram(p);
    bee(110+24*Math.sin(t),616+15*Math.cos(t),.85,.1,t,false);
    return
  }
  if(design.anchor||['nectar','flight','seed'].includes(action)){
    pollination(p,t,phase);
    return
  }
  const close=action==='collect', second=action==='transfer';
  const target=close?270:second?391:155;
  const fy=close?478:second?454:491;
  const progress=ease(clamp(p*1.35));
  const sx=close?212:second?155:67;
  const x=sx+(target-sx)*progress+9*Math.sin(t*3+phase);
  const y=fy-85-(close?22:second?5:166)*(1-progress)-70*Math.sin(progress*Math.PI)+9*Math.cos(t*5);
  const zoom=close?1.46:1;
  layer(270,448,zoom,0,()=>{
    pen.translate(-270,-448);
    if(!close)flower(155,491,1.14,.045*Math.sin(t*2),'#fb7879');
    flower(close?270:391,close?478:454,close?1.38:1.04,-.04*Math.sin(t*2),close?'#fb7879':'#fff9ec');
    if(close||second){
      for(let i=0;i<13;i++){
        const q=ease(clamp((p-.46-i*.013)*3)), angle=i*2.3;
        const dx=16*Math.cos(angle),dy=10*Math.sin(angle);
        const u=second?1-q:q;
        oval(target+dx+(x-target-16)*u,fy+dy+(y-fy+32)*u-28*Math.sin(Math.PI*q),3,3,'#ffab25')
      }
    }
    const hover=pose==='hover'?18:pose==='land'?-18:0;
    bee(x,y-hover,comic?1.35:1.13,.14*Math.sin(t*3+phase),t,second&&p<.65||close&&p>.7)
  });
  for(let i=0;i<6;i++)layer(i*112-45-travel*1.4,770+22*Math.sin(i),1,.1*Math.sin(t*2+i),()=>{
    path('M-67 270 Q-69 27 64 -60 Q64 95 0 270Z','#0a514f');
    path('M-41 246 Q-14 40 41 -21',null,4,'#236c5d')
  });
}
"""
