"""Layered illustrations painted by the existing HyperFrames/Remotion seek clock."""
import json


def compose(scene):
    visual = scene["visual"]
    config = dict(visual["composition"], bars=visual["bars"], board=scene["productionMode"]=="whiteboard")
    config["direction"] = scene.get("direction")
    if config["process"]=="data" and not config["bars"]:
        raise ValueError("Wykres wymaga danych sceny.")
    css = """
    .world{position:absolute;inset:0;width:100%;height:100%;z-index:2}
    .hf2-content,.subtitle{z-index:4}
    """
    # Data stays outside the executable template, including arbitrary chart captions.
    payload = json.dumps(config,ensure_ascii=True).replace("<","\\u003c")
    return css, '<canvas class="world"></canvas>', "const setting="+payload+";"+WORLD


WORLD = """
const surface=document.querySelector('.world'), g=surface.getContext('2d');
surface.width=+document.querySelector('main').dataset.width;
surface.height=+document.querySelector('main').dataset.height;
const W=surface.width,H=surface.height, phase=setting.process;
const sky={day:['#429abb','#afdedb','#fff1c8'],dawn:['#657eb5','#ffbd97','#ffeabd'],
           evening:['#373e6c','#aa7190','#ffd79c']}[setting.lighting];
function gradient(y0,y1,...colors){
 const ink=g.createLinearGradient(0,y0,0,y1);
 colors.forEach((v,i)=>ink.addColorStop(i/(colors.length-1),v));return ink;
}
function path(d,fill,stroke,width=2){
 const curve=new Path2D(d);
 if(fill){g.fillStyle=fill;g.fill(curve)}
 if(stroke){g.strokeStyle=stroke;g.lineWidth=width;g.stroke(curve)}
}
function oval(x,y,rx,ry,c){
 g.beginPath();g.ellipse(x,y,rx,ry,0,0,Math.PI*2);g.fillStyle=c;g.fill();
}
function tree(x,y,s,color){
 g.save();g.translate(x,y);g.scale(s,s);
 path('M-3 0L-1 -65H2L4 0Z','#343d3a');
 path('M0 -100L-17 -59L-9 -62L-24 -36L-14 -39L-30 -12Q-10 -4 0 -11Q14 -4 30 -12L14 -39L24 -36L9 -62L17 -59Z',color);
 path('M0 -98L-17 -59L-9 -62L-24 -36L-14 -39L-30 -12L0 -16Z','#ffffff19');
 g.restore();
}
function cloud(x,y,s,storm){
 g.save();g.translate(x,y);g.scale(s,s);
 const fill=storm?gradient(-95,32,'#ecf2ee','#a8bbc6','#566d89'):gradient(-90,30,'#fffff8','#f4f8e9','#b1d6dd');
 path('M-160 10 Q-179 -25 -132 -34 Q-106 -80 -53 -58 Q-15 -131 51 -76 Q86 -59 87 -32 Q148 -49 158 3 Q183 38 134 40 L-127 40 Q-173 40 -160 10Z',fill);
 path('M-138 16Q-57 -2 0 16T148 10Q173 35 128 40H-127Q-160 38 -138 16Z','#517d9526');
 g.restore();
}
function hills(t){
 path('M-60 421L77 299L101 319L206 202L276 308L349 247L476 383L590 275V610H-60Z','#83b4bf');
 path('M97 319L206 202L277 308L235 283L220 297L204 269L169 298L175 263Z','#edf1e8');
 path('M201 204L276 308L349 247L483 393L341 344L280 390Z','#498899');
 path('M-40 357Q87 326 171 418T355 366Q432 324 578 394V560H-40Z','#548d87');
 path('M-55 405Q87 327 252 437Q350 475 596 365V581H-55Z',gradient(366,545,'#407f70','#245461'));
 for(let i=0;i<42;i++){
   const x=i*15-42, y=429+27*Math.sin(i*.17);
   tree(x,y,.23+.08*Math.sin(i*4.3),'#256060');
 }
 path('M-45 485Q125 417 253 474T586 450V1040H-45Z',gradient(465,805,'#8eba82','#326961','#163b4b'));
 const stream='M277 442C404 480 181 495 230 542C286 590 417 551 322 650C229 746 125 752 210 865';
 g.lineCap='round';path(stream,null,'#183e4980',79);path(stream,null,'#7cc3ca',65);
 path(stream,null,'#3a9cb3',54);
 g.setLineDash([12,25]);g.lineDashOffset=-t*108;path(stream,null,'#c7ebdb',3);g.setLineDash([]);
}
function lake(t){
 path('M-55 489Q58 449 231 486T602 480V1080H-55Z',gradient(474,870,'#9bdbd8','#328fac','#12496a'));
 for(let i=0;i<34;i++){
   const y=504+i*10, x=255+140*Math.sin(i*1.6)+35*Math.sin(t*5+i);
   oval(x,y,12+18*(i%4),1.2,'#d7f0dc77');
   oval(90+17*Math.sin(i+t*2),y,6+i*.8,1.3,'#ffecad99');
 }
}
function observer(){
 g.save();g.translate(416,706);
 oval(0,0,39,7,'#102d3885');
 path('M-15 -54L-17 -4H-4L1 -40L9 -4H22L15 -54Z','#172f49');
 path('M-20 -71Q0 -88 18 -67L23 -42L-24 -40Z','#dd693b');
 oval(-1,-83,17,18,'#ffcc91');
 path('M-19 -81Q-14 -109 13 -98L20 -82L-29 -80Z','#e7b554');
 path('M-13 -65L-44 -87L-50 -80L-20 -49Z','#ed8545');
 path('M4 -71Q26 -77 23 -48H4Z','#173f59');
 g.restore();
}
function foreground(t){
 path('M-60 657Q25 607 118 702L180 786Q325 775 399 690Q468 617 589 654V1030H-60Z',gradient(660,970,'#235951','#102e3e'));
 for(let i=0;i<11;i++){
   const x=i*12-25;
   tree(x,686+i*5,1.2+.65*Math.sin(i*4),'#133e46');
   tree(580-x,698+i*3,1.35+.64*Math.cos(i*3),'#153d43');
 }
 for(let i=0;i<50;i++){
   const x=(i*89)%620-40,y=798+43*Math.sin(i*7)+i*3;
   path('M'+x+' '+y+'q-14 -29 -3 -46q7 13 3 46Z',i%3?'#36736a':'#93ad78');
 }
 if(setting.character)observer();
}
function water(t){
 const rain=phase==='rain', rising=phase==='evaporation', river=phase==='river';
 const x=275+18*t,y=190-14*t;
 if(!rain){
   const glow=g.createRadialGradient(93,143,12,93,143,138);
   glow.addColorStop(0,'#ffef9a');glow.addColorStop(1,'#ffec9600');
   oval(93,143,138,138,glow);oval(93,143,50,50,'#fff5b0');
 }
 cloud(490-38*t,105,.48,false);
 hills(t);
 if(!river)lake(t);
 else {
   // The river ends in the same lake that opened the sequence.
   path('M-50 790Q90 708 192 748T581 781V1090H-50Z',gradient(740,932,'#78cfd1','#2c7595'));
   for(let i=0;i<8;i++)oval(187+68*Math.sin(i+t*2),757+i*9,13+i*3,1.4,'#e1f3eb90');
 }
 if(rising){
   for(let i=0;i<6;i++){
     const q=(t+i/6)%1, a=125+i*47+Math.sin(q*7+i)*16,b=642-q*350;
     g.globalAlpha=Math.sin(q*Math.PI)*.82;
     path('M'+a+' '+b+'q-19 -25 4 -48t4 -45',null,'#fffefa',5);
     path('M'+(a-2)+' '+(b-84)+'l11 -14l11 15',null,'#fffefa',4);
     if(q<.18)oval(a,643,30*q+4,2,'#fffefa');
   }
   g.globalAlpha=1;
 }
 if(!river){
   cloud(x,y,rising?.65:1.04+Math.sin(t*3)*.06,rain);
   if(phase==='clouds'){
     for(let i=0;i<19;i++){
       const q=(t+i*.13)%1;
       oval(x-110+i*12,y+117-q*96,2+q*4,2+q*4,'#e5ffff');
     }
   }
   if(rain){
     for(let i=0;i<66;i++){
       const q=(t*1.45+i*.371)%1, a=x-143+(i*47)%288-q*47,b=y+38+q*329;
       path('M'+a+' '+b+'l-5 17',null,'#defaff',3);
       if(q>.88)oval(a,553,(q-.88)*100,2,'#ffffffaa');
     }
   }
 }
 if(setting.foreground)foreground(t);
}
function growth(t){
 path('M-45 484Q200 427 593 504V1040H-45Z',gradient(440,900,'#b67d50','#563e35'));
 for(let i=0;i<24;i++)oval((i*71)%550,555+i*9,8+i%6,4,'#d3a56f69');
 oval(270,540,27,19,'#d7aa69');
 const h=545-250*t;
 path('M270 541Q245 '+(h+95)+' 270 '+h,null,'#377641',11);
 path('M270 544Q212 632 249 706M270 544Q326 590 303 684',null,'#e4be87',5);
 g.save();g.translate(270,h);g.scale(t,t);
 path('M0 0Q-130 -10 -144 -105Q-28 -126 0 0M0 0Q10 -132 138 -115Q114 -14 0 0','#38865e');
 path('M0 0L-111 -82M0 0L107 -92',null,'#b4d793',4);g.restore();
 if(setting.foreground)foreground(t);
}
function chart(t){
 hills(t);lake(t);if(setting.foreground)foreground(t);
 g.fillStyle='#102d40e8';g.beginPath();g.roundRect(45,145,450,535,25);g.fill();
 const bars=setting.bars;
 bars.forEach((b,i)=>{
   let y=200+i*420/bars.length;
   g.fillStyle='#eff8f3';g.font='600 25px Segoe UI, sans-serif';g.fillText(b.label,72,y,270);
   g.fillStyle='#ffdc8a';g.fillText(b.value+'%',365,y,110);
   g.fillStyle='#72c7c4';g.fillRect(72,y+14,392*b.value/100*ease(clamp(t*1.8-i*.15),'ease-out'),20);
 });
}
function art(t){
 g.setTransform(1,0,0,1,0,0);g.fillStyle=gradient(0,H, ...sky);g.fillRect(0,0,W,H);
 const scale=Math.max(W/540,H/960);
 g.translate(W/2,H/2);g.scale(scale,scale);
 if(setting.direction){
   const d=setting.direction, [a,b]=d.keys, mix=k=>a[k]+(b[k]-a[k])*t;
   g.translate(mix('x')*5.4,mix('y')*9.6);
   g.rotate(mix('rotation')*Math.PI/180);
   g.scale(mix('scale'),mix('scale'));
   t=d.phase+d.span*t;
 }
 const shift=phase==='clouds'?45:phase==='rain'?30-56*t:phase==='river'?-38*t:phase==='evaporation'?42*t:0;
 g.translate(-270,-480+shift);
 if(phase==='growth')growth(t);else if(phase==='data')chart(t);else water(t);
 if(setting.board){
   g.globalCompositeOperation='screen';g.fillStyle='#f9f5e82e';g.fillRect(-60,-65,660,1100);
   g.globalCompositeOperation='source-over';
 }
}
"""
