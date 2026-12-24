// Scene data stays editable in the normal storyboard and timeline editors.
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
      transition:['crossfade','fade','slide','cut'][i%4]}
    if (bars?.length >= 2 && !charts.has(JSON.stringify(bars))) {
      charts.add(JSON.stringify(bars))
      chart = bars
      visual.template = 'animated-infographics'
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
    return {...scene, id:`scene-${i+1}`, duration:Math.floor((end-start)*1000/data.fps)/1000, visual}
  })
  if (production !== 'fast' && !scenes.some(scene=>scene.motionPrompt)) {
    const shot = scenes.find((scene,i)=>i>0 && !scene.visual.bars && !scene.visual.counter)
    if (shot) shot.motionPrompt = 'Slow camera push, natural motion, preserve the subject and lighting'
  }
  return scenes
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
