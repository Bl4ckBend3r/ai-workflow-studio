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
  const refs = [scene?.visualAsset,scene?.motionAsset].filter(Boolean)
  if (refs.length) return refs.flatMap(ref=>{
    const file = sources.find(source=>source.id===ref.node)?.files?.find(item=>item.id===ref.id)
    return file ? [file] : []
  })
  return (sources.find(source=>source.id===scene?.mediaSource)?.files || [])
    .filter(file=>file.type==='image'||file.type==='video').slice(0,1)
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
