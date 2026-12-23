export const filesWithTime = new Set(['video','voice','music','effect','subtitles','words'])

export function layerEnd(layer, duration, mediaLength) {
  const natural = Number.isFinite(mediaLength) && filesWithTime.has(layer.role)
    ? layer.start + mediaLength - (layer.offset || 0) : duration
  return layer.end ?? Math.min(duration,natural)
}

function boundedFades(layer, length) {
  const fadeIn = Math.min(layer.fadeIn || 0,length)
  return {fadeIn,fadeOut:Math.min(layer.fadeOut || 0,Math.max(0,length-fadeIn))}
}

export function moveLayer(layer, mode, delta, duration, end, frame, mediaLength) {
  const {start} = layer
  const length = end-start
  const offset = layer.offset || 0
  const timed = filesWithTime.has(layer.role)
  const bound = (n,min,max) => Math.max(min,Math.min(max,n))
  const snap = n => Math.round(n/frame)*frame
  if (length < frame || length > duration) return layer
  if (mode==='move') {
    const next = bound(snap(start+delta),0,duration-length)
    return {...layer,start:next,end:next+length}
  }
  if (mode==='start') {
    const next = bound(snap(start+delta),timed?Math.max(0,start-offset):0,end-frame)
    return {...layer,start:next,end,offset:timed?Math.max(0,offset+next-start):offset,
      ...boundedFades(layer,end-next)}
  }
  const available = timed && Number.isFinite(mediaLength) ? start+mediaLength-offset : duration
  const next = bound(snap(end+delta),start+frame,Math.min(duration,available))
  return {...layer,end:next,...boundedFades(layer,next-start)}
}

export function splitLayer(layer, cursor, end, frame) {
  if (cursor-layer.start < frame-1e-8 || end-cursor < frame-1e-8) return
  const elapsed = cursor-layer.start
  const offset = filesWithTime.has(layer.role) ? (layer.offset || 0)+elapsed : layer.offset
  return [
    {...layer,end:cursor,fadeIn:Math.min(layer.fadeIn || 0,elapsed),fadeOut:0},
    {...layer,start:cursor,end,offset,fadeIn:0,fadeOut:Math.min(layer.fadeOut || 0,end-cursor)},
  ]
}

export function layerAsset(layer, sources, scene) {
  const types = {graphic:'image',voice:'audio',music:'audio',effect:'audio',words:'json'}
  const source = sources.find(item=>item.id===layer.source)
  const files = (source?.files || []).filter(file=>file.type===(types[layer.role] || layer.role))
  if (layer.filename) return files.find(file=>file.filename===layer.filename)
  return files.length===1 ? files[0] : files.find(file=>file.metadata?.sceneId===scene?.id)
}

export function storyboardMedia(scene,sources) {
  const manual = (sources.find(source=>source.id===scene?.mediaSource)?.files || [])
    .filter(file=>file.type==='image'||file.type==='video').slice(0,1)
  if(manual.length) return manual
  const refs = [scene?.visualAsset,scene?.motionAsset].filter(Boolean)
  if (refs.length) return refs.flatMap(ref=>{
    const file = sources.find(source=>source.id===ref.node)?.files?.find(item=>item.id===ref.id)
    return file ? [file] : []
  })
  return []
}

export function restoreSceneLayers(placements, sceneNumber, saved) {
  let index = 0
  const result = placements.flatMap(layer=>layer.scene!==sceneNumber ? [layer] :
    index<saved.length ? [{...saved[index++],scene:sceneNumber}] : [])
  return [...result,...saved.slice(index).map(layer=>({...layer,scene:sceneNumber}))]
}

export function layerPose(layer,time,end) {
  const {transform = {},motion = {}} = layer
  const base = transform || {}, track = motion || {}
  const clamp = value=>Math.max(0,Math.min(1,value))
  const phase = end>layer.start ? clamp((time-layer.start)/(end-layer.start)) : 0
  const begin = track.start ?? 0, finish = track.end ?? 1
  const timeInTrack = finish>begin ? clamp((phase-begin)/(finish-begin)) : 0
  const keys = track.keyframes || []
  const index = keys.findIndex(key=>key.at>=timeInTrack)
  const right = keys[index<0?keys.length-1:index]
  const left = keys[index<0?keys.length-1:Math.max(0,index-1)]
  let t = left&&right.at>left.at ? (timeInTrack-left.at)/(right.at-left.at) : 0
  if(track.easing==='ease-in')t *= t
  if(track.easing==='ease-out')t = 1-(1-t)**3
  if(track.easing==='ease-in-out')t = t*t*(3-2*t)
  if(track.easing==='back-out')t = 1+2.7*(t-1)**3+1.7*(t-1)**2
  const value = (key,initial) => {
    const a=left?.[key] ?? initial, b=right?.[key] ?? initial
    return a+(b-a)*t
  }
  return {
    translate: `${(base.x??0)+value('x',0)}% ${(base.y??0)+value('y',0)}%`,
    scale: (base.scale??1)*value('scale',1),
    rotate: `${(base.rotation??0)+value('rotation',0)}deg`,
    opacity: clamp((base.opacity??1)*value('opacity',1)),
  }
}

export function readSrt(text) {
  const seconds = stamp => stamp.replace(',','.').split(':').reduce((total,part)=>total*60+Number(part),0)
  return text.replace(/\r/g,'').split(/\n\s*\n/).flatMap(block=>{
    const rows = block.trim().split('\n')
    const index = rows.findIndex(line=>line.includes('-->'))
    if(index<0) return []
    const [start,end] = rows[index].split('-->').map(part=>seconds(part.trim().split(/\s/)[0]))
    return Number.isFinite(start)&&Number.isFinite(end) ? [{start,end,text:rows.slice(index+1).join('\n')}] : []
  })
}
