// Scene data stays editable in the normal storyboard and timeline editors.
export const productionModes = {
  hybrid:'Produkcja hybrydowa', '2d':'Animacja 2D', '3d':'Animacja 3D',
  documentary:'Dokument · nagrania', generative:'Wideo generatywne AI',
  whiteboard:'Biała tablica', motion:'Motion Design', comic:'Animowany komiks'
}

export function productionScenes(plan, data, renderer, production) {
  const shots = ['cinematic-storytelling', 'parallax', 'modern-motion-graphics',
    'educational-explainer', 'parallax', 'cinematic-storytelling']
  const frames = data.duration * data.fps
  const charts = new Set()
  let chart = null
  const scenes = plan.scenes.map(({visualTemplate, bars, ...scene}, i) => {
    const start = Math.floor(frames * i / plan.scenes.length)
    const end = Math.floor(frames * (i+1) / plan.scenes.length)
    const suggested = shots.includes(visualTemplate) ? visualTemplate : shots[i % shots.length]
    const template = i === plan.scenes.length-1 ? shots.at(-1) : suggested
    const visual = {template, renderer, camera:['ken-burns','pan','zoom','pan'][i%4],
      overlay:'none',palette:'cinema',typography:'sans',
      transition:i===plan.scenes.length-1?'crossfade':'cut'}
    if (bars?.length >= 2 && !charts.has(JSON.stringify(bars))) {
      charts.add(JSON.stringify(bars))
      chart = bars
      visual.template = 'animated-infographics'
      visual.overlay = 'bars'
      visual.bars = bars
      if (renderer === 'auto' && charts.size === 1) {
        visual.renderer = 'blender'
        visual.blender = {template:'chart', samples:4, camera:'orbit'}
      }
    } else if (i === plan.scenes.length-2 && chart) {
      const {label,value} = chart.reduce((a,b) => a.value < b.value ? a : b)
      visual.template = 'educational-explainer'
      if (Number.isInteger(value)) visual.counter = {label,value,suffix:'%'}
    }
    const choice = data.shots?.[i]
    const productionMode = choice?.mode || data.productionMode || 'hybrid'
    if (productionMode==='hybrid' && i===2) visual.transition='match'
    const sizes = [['wide','medium'],['medium','close'],['close','macro'],['aerial','medium']]
    const detail = /macro|zbliżeni|close.up|detail/i.test(scene.visualPrompt||'')
    const framing = detail ? ['medium','macro'] : sizes[i%sizes.length]
    const direction = {profile:data.profile||'natural', shots:framing.map((size,j)=>({
      size,weight:j?1:1.35,transition:j?'match':i?'crossfade':'cut'
    }))}
    if (choice?.file?.type==='video'||productionMode==='generative'||visual.bars)
      direction.shots = [{size:'medium',move:choice?.file?.type==='video'?'hold':'orbit'}]
    if (choice?.detail) direction.shots[1] = {size:'close',reference:'detail-'+i,transition:'match'}
    return {...scene, id:`scene-${i+1}`, duration:Math.floor((end-start)*1000/data.fps)/1000, visual,
      productionMode, ...(data.director===false?{}:{direction}),
      ...(choice?.file?{mediaSource:'shot-'+i,stockLicense:choice.license||''}:{})}
  })
  if (production !== 'fast' && !scenes.some(scene=>scene.motionPrompt)) {
    const shot = scenes.find((scene,i)=>i>0 && !scene.visual.bars && !scene.visual.counter)
    if (shot) shot.motionPrompt = 'Slow camera push, natural motion, preserve the subject and lighting'
  }
  return scenes
}

export function reelWorkflow({name, scenes, data, style, production, automatic, audio, budget, resourceId}, edge) {
  const blocks = [
    {kind:'storyboard',label:'Scenariusz i czasy scen',board:scenes},
    {kind:'approval',label:'Akceptacja storyboardu'},
    {kind:'scene_generator',label:'Sceny Smart Reel',sceneGenerator:{style,production,autoCheck:automatic},
      comfy:{model:'sd_xl_base_1.0.safetensors',width:data.format==='9:16'?768:1024,
        height:data.format==='16:9'?768:1024,steps:25,cfg:7,sampler:'euler',
        negative:automatic?'text, watermark, logo, low quality, blurry, collage, split screen':''}},
    {kind:'reel',label:'Produkcja rolki',reel:{format:data.format,resolution:data.resolution,fps:data.fps,
      voice:data.voice||'none',syncNarration:false,smartCaptions:true,camera:'ken-burns',
      fitSpeech:automatic,showTitles:!automatic,editorial:automatic,naturalSpeech:automatic,speech:data.speech,placements:[]}},
    {kind:'output',label:'Plik MP4'}
  ]
  const nodes=blocks.map((data,i)=>({id:'reel'+i,position:{x:i*270,y:80},data}))
  const edges=automatic ? [edge('reel0','reel2','json','json')] :
    [edge('reel0','reel1','json','any'),edge('reel1','reel2','any','json')]
  edges.push(edge('reel2','reel3','timeline','timeline'),edge('reel2','reel3','image','image'))
  if (production!=='fast'||scenes.some(s=>s.mediaSource||s.productionMode==='generative'||s.direction?.shots.some(x=>x.reference)))
    edges.push(edge('reel2','reel3','video','video'))
  edges.push(edge('reel3','reel4','video','any'))
  attachAudio(nodes,edges,audio,edge)
  scenes.forEach((scene,i)=>{
    const detail = data.shots?.[i]?.detail
    if(detail && scene.direction?.shots.some(s=>s.reference==='detail-'+i)){
      const id='detail-'+i
      nodes.push({id,position:{x:540,y:310+i*190},data:{kind:'media',label:detail.name,
        asset:detail.asset,assetName:detail.name,assetType:detail.type}})
      edges.push(edge(id,'reel2',detail.type,detail.type))
    }
    const file = data.shots?.[i]?.file
    if(!file||!scene.mediaSource)return
    const id=scene.mediaSource
    nodes.push({id,position:{x:270,y:310+i*190},data:{kind:'media',label:file.name,
      asset:file.asset,assetName:file.name,assetType:file.type}})
    edges.push(edge(id,'reel2',file.type,file.type))
  })
  return {name, nodes:automatic?nodes.filter(n=>n.id!=='reel1'):nodes, edges, budget, resourceId}
}

export function attachAudio(nodes, edges, files, edge) {
  const reel = nodes[3].data.reel
  const scenes = nodes[0].data.board
  for (const [role, file] of Object.entries(files)) {
    if (!file) continue
    const length = Number(file.metadata.format.duration)
    const id = 'reel-' + role
    nodes.push({id, position:{x:540,y:role==='music'?310:520},
      data:{kind:'media',label:role==='music'?'Muzyka':'Efekt dźwiękowy',
        asset:file.asset,assetName:file.name,assetType:'audio'}})
    edges.push(edge(id,'reel3','audio','audio'))
    let offset = 0
    for (const [i,scene] of scenes.entries()) {
      const end = Math.min(scene.duration,length-offset)
      if (end <= 0) break
      const layer = {scene:i+1,source:id,role,offset,end,gain:role==='music' ? .18 : .3}
      if (i===0) layer.fadeIn = Math.min(.25,end/3)
      if (role==='effect' || end>=length-offset || i===scenes.length-1) layer.fadeOut = Math.min(.4,end/3)
      reel.placements.push(layer)
      if (role==='effect') break
      offset += end
    }
  }
}
