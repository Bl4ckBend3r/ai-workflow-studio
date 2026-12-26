// Editorial Motion Graphics Reel: the 2D Animation Studio pipeline with a Creative Director plan,
// WhisperX word alignment, an audition gate, vector compositions, soundtrack and a quality gate.
export const editorialLines = [
  ['Pszczoła odwiedza nawet sto kwiatów podczas jednego lotu.','animated-collage','kwiatów','Sto kwiatów w locie'],
  ['W wolu niesie słodki nektar prosto do ula.','motion-graphics','nektar','Ładunek nektaru'],
  ['Robotnice odparowują z niego nadmiar wody.','animated-infographics','wody','Mniej wody'],
  ['Skrzydła pracują jak wentylatory, aż nektar gęstnieje.','parallax','skrzydła','Żywe wentylatory'],
  ['Tak powstaje miód, który pszczoły zamykają w plastrach.','three-d','plastrach','Złoty magazyn'],
  ['Jedna łyżeczka miodu to praca całego życia pszczoły.','kinetic-typography','życia','Praca całego życia']
]

export function editorialReel(edge){
  const board = editorialLines.map(([text,style,anchor,headline])=>({text,duration:5,
    illustration:{style:'editorial',anchor,design:{style,headline,highlight:[anchor]}}}))
  const blocks = [
    ['topic','brief','Temat rolki',{text:'Jak pszczoły robią miód? Rolka edukacyjna, 30 sekund.'}],
    ['script','storyboard','Creative Director · plan produkcji',{studio:{style:'editorial',duration:30,
      motion:'editorial-animation',director:{provider:'claude',consent:false,scenes:6}},board}],
    ['take','voice','Lektor PL · Word Alignment',{voice:{alignment:'whisperx',alignmentDevice:'auto',
      speech:{provider:'xtts',xttsVoice:'Claribel Dervla',style:'natural',speed:1,pause:.25,pronunciation:{}}}}],
    ['gate','approval','Akceptacja głosu',{}],
    ['compose','storyboard','Asset Resolver · Scene Composer',{illustrate:true}],
    ['montage','reel','Audio Mixer · montaż · Quality Gate',{reel:{animation2d:true,format:'9:16',resolution:1080,
      fps:24,editorial:true,smartCaptions:true,showTitles:false,voice:'none',subtitles:true,ducking:true,
      captionStyle:{font:'Arial',color:'#ffffff',activeColor:'#ffd23f',highlight:'color',size:4.6,position:'bottom',outline:.36}}}],
    ['mp4','output','Eksport MP4 · 1080×1920 · 30 s',{}]
  ]
  const nodes=blocks.map(([id,kind,label,data],i)=>({id,position:{x:50+i*290,y:90},data:{kind,label,...data}}))
  const edges=[
    edge('topic','script','text','text'),edge('script','take','json','json'),
    edge('take','gate','audio','any'),edge('take','gate','json','any'),
    edge('gate','compose','any','json'),edge('gate','montage','any','audio'),
    edge('compose','montage','timeline','timeline'),edge('montage','mp4','video','any')
  ]
  const name='Editorial Motion Reel 30 s'
  return {name,id:null,workflow:{name,nodes,edges}}
}
