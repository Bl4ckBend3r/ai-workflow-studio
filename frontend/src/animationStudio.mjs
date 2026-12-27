export const styles = {
  flat:'Flat Design 2D', parallax:'2.5D Parallax', cartoon:'Cartoon',
  motion:'Motion Graphics', paper:'Paper Cut', infographic:'Animated Infographics'
}

export function animationStudio(edge){
  const lines = [
    ['Co przyciąga pszczołę do kwiatu?','arrive','kwiatu'],
    ['W głębi kwiatu czeka słodki nektar.','nectar','nektar'],
    ['Pyłek z pręcików osiada na włoskach pszczoły.','collect','osiada'],
    ['Pszczoła przenosi go na kolejny kwiat.','flight','kolejny'],
    ['Pyłek trafia na znamię słupka. To zapylanie.','transfer','trafia'],
    ['Po zapłodnieniu powstaje nasiono. Z niego wyrośnie roślina.','seed','nasiono']
  ]
  const board = lines.map(([text,action,anchor])=>({text,duration:5,illustration:{action,anchor}}))
  const blocks = [
    ['topic','brief','Temat',{text:'Jak pszczoły zapylają kwiaty?'}],
    ['script','storyboard','Scenariusz i styl',{studio:{style:'flat',duration:30},board}],
    ['take','voice','Odsłuch lektora',{voice:{alignment:'whisperx',alignmentDevice:'auto',
      speech:{provider:'piper',piperVoice:'darkman',style:'natural',speed:1,pause:.25,pronunciation:{}}}}],
    ['gate','approval','Akceptacja głosu',{}],
    ['illustration','storyboard','Storyboard i warstwy 2D',{illustrate:true}],
    ['edit2d','reel','Animacja, montaż i napisy',{reel:{animation2d:true,format:'9:16',resolution:1080,
      fps:24,editorial:true,smartCaptions:true,showTitles:false,voice:'none',subtitles:true,
      captionStyle:{color:'#ffffff',activeColor:'#ffff00',highlight:'color'}}}],
    ['mp4','output','Podgląd i pobieranie MP4',{}]
  ]
  const nodes=blocks.map(([id,kind,label,data],i)=>({id,position:{x:50+i*290,y:90},data:{kind,label,...data}}))
  const edges=[
    edge('topic','script','text','text'),edge('script','take','json','json'),
    edge('take','gate','audio','any'),edge('take','gate','json','any'),
    edge('gate','illustration','any','json'),edge('gate','edit2d','any','audio'),
    edge('illustration','edit2d','timeline','timeline'),edge('edit2d','mp4','video','any')
  ]
  return {name:'2D Animation Studio',id:null,workflow:{name:'2D Animation Studio',nodes,edges}}
}
