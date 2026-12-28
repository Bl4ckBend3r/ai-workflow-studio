import {animationStudio} from './animationStudio.mjs'

export function codeReel(edge){
  const project=animationStudio(edge)
  const {workflow}=project
  const script=workflow.nodes.find(node=>node.id==='script').data
  const components=[
    {kind:'kinetic',title:'Sekret zapylania'},
    {kind:'motion',title:'Nektar'},
    {kind:'diagram',title:'Droga pyłku',steps:['Pręciki','Włoski pszczoły','Drugi kwiat']},
    {kind:'motion',title:'Następny przystanek'},
    {kind:'statistics',title:'Dwa etapy przenoszenia',bars:[{label:'Pobranie pyłku',value:50},{label:'Przeniesienie',value:100}]},
    {kind:'diagram',title:'Nowa roślina',steps:['Zapłodnienie','Nasiono','Kiełkowanie']}
  ]
  script.studio={style:'code',duration:30}
  script.board=script.board.map((scene,i)=>({...scene,illustration:{style:'code',code:components[i]},
    visual:{renderer:'hyperframes-2',overlay:'none'}}))
  project.name=workflow.name='Code-Based Video · 30 s'
  workflow.budget={maxRequests:1,maxTokens:2048}
  return project
}

// Code Driven Reels: every pipeline stage is its own block; only the optional planner may call an LLM.
export function codeDrivenReel(edge){
  const project=codeReel(edge)
  const {workflow}=project
  const node=id=>workflow.nodes.find(n=>n.id===id)
  const labels={topic:'Topic',script:'Script JSON · Scene Planner',take:'Lokalny TTS · Word Alignment',
    gate:'Akceptacja głosu',illustration:'Template Engine',edit2d:'Animation Engine · Render',mp4:'Export MP4'}
  Object.entries(labels).forEach(([id,label])=>{node(id).data.label=label})
  node('topic').data.text='Dlaczego bez pszczół zniknie część jedzenia?'
  const scenes=[
    ['Bez pszczół z talerza zniknęłaby duża część jedzenia.',{kind:'block',block:'headline-slam',title:'Bez pszczół mniej jedzenia'}],
    ['Pszczoła przenosi pyłek z kwiatu na kwiat. Tak powstają owoce.',{kind:'character',title:'Poznaj zapylacza'}],
    ['Aż trzy czwarte głównych upraw żywności częściowo zależy od zapylaczy.',{kind:'block',block:'count-up',title:'Uprawy i zapylacze',number:75,unit:'%'}],
    ['Pyłek trafia na słupek, roślina zawiązuje owoc, a w nim nasiona.',{kind:'diagram',title:'Jak to działa',steps:['Pyłek','Słupek','Owoc','Nasiona']}],
    ['Posadź kwiaty na balkonie i nie pryskaj kwitnących roślin.',{kind:'block',block:'marker-highlight',title:'Posadź kwiaty dla pszczół'}],
    ['Pomóż pszczołom, a one dalej będą karmić nas wszystkich.',{kind:'svg',title:'Zapamiętaj',icon:'heart'}]
  ]
  // The character scene needs your own PNG cutout: pick it in scene 2 before the first run.
  const script=node('script').data
  script.studio={style:'code',duration:30}
  script.board=scenes.map(([text,code],i)=>({text,duration:5,
    illustration:{style:'code',code:{style:'dark-red',accent:'#ff2a2a',intensity:1,...code}},
    visual:{renderer:'hyperframes-2',overlay:'none',transition:i?'crossfade':'cut'}}))
  node('take').data.voice={alignment:'whisperx',alignmentDevice:'auto',fit:true,fps:30,
    speech:{provider:'canora',canoraVoice:'jakub',style:'natural',speed:1.1,pause:.1,pronunciation:{}}}
  Object.assign(node('edit2d').data.reel,{fps:30,captionStyle:{color:'#ffffff',activeColor:'#ff2a2a',highlight:'color'}})
  project.name=workflow.name='Code Driven Reel · Dark Red Creator · 30 s'
  workflow.budget={maxRequests:1,maxTokens:2048}
  return project
}
