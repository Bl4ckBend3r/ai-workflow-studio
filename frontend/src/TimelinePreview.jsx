import React, {useEffect, useState, useRef} from 'react'
import {layerAsset,layerEnd,layerPose,readSrt,storyboardMedia} from './timeline.mjs'

function TimedMedia({file,layer,time,playing}) {
  const ref = useRef(null)
  const video = layer.role==='video'
  const target = Math.max(0,time-layer.start+(layer.offset || 0))
  const sync = () => {
    const element = ref.current
    if (!element || !element.readyState) return
    if (Math.abs(element.currentTime-target)>(playing ? .18 : .025)) element.currentTime = Math.min(target,element.duration)
    if (video) element.muted = true
    else {
      const fadeIn = layer.fadeIn ? Math.min(1,(time-layer.start)/layer.fadeIn) : 1
      const fadeOut = layer.fadeOut ? Math.min(1,(layer.end-time)/layer.fadeOut) : 1
      element.volume = Math.max(0,Math.min(1,(layer.gain ?? 1)*Math.min(fadeIn,fadeOut)))
    }
    if (playing && element.paused) element.play().catch(()=>{})
    if (!playing && !element.paused) element.pause()
  }
  useEffect(sync,[target,playing,file.url,layer.gain,layer.fadeIn,layer.fadeOut,layer.end])
  useEffect(()=>{
    const element = ref.current
    return ()=>element?.pause()
  },[file.url])
  return video ? <video ref={ref} src={file.url} style={layerPose(layer,time,layer.end)} playsInline muted onLoadedMetadata={sync}/> :
    <audio ref={ref} src={file.url} onLoadedMetadata={sync}/>
}

export default function TimelinePreview({scene,layers,sources,time,duration,playing,settings}) {
  const [captions,setCaptions] = useState({})
  const active = layers.flatMap((layer,i)=>{
    const file = layerAsset(layer,sources,scene)
    const end = layerEnd(layer,duration,file?.duration)
    const gain = (layer.gain ?? 1)*(scene?.qualityFixes?.audioGain ?? 1)
    return !layer.muted && time>=layer.start && time<end ? [{layer:{...layer,end,gain},file,i}] : []
  })
  const srtUrls = [...new Set(layers.filter(x=>x.role==='subtitles'&&!x.muted)
    .map(x=>layerAsset(x,sources,scene)?.url).filter(Boolean))].sort().join('\n')
  useEffect(()=>{
    const abort = new AbortController()
    if(srtUrls) Promise.all(srtUrls.split('\n').map(async url=>{
      try {
        const response = await fetch(url,{signal:abort.signal})
        return [url,response.ok ? readSrt(await response.text()) : []]
      } catch { return [url,[]] }
    })).then(results=>{ if(!abort.signal.aborted) setCaptions(Object.fromEntries(results)) })
    return ()=>abort.abort()
  },[srtUrls])
  const declared = new Set(layers.map(x=>x.role))
  const visuals = active.filter(x=>x.file&&['image','video','graphic'].includes(x.layer.role))
    .sort((a,b)=>Number(a.layer.role==='graphic')-Number(b.layer.role==='graphic'))
  if(!declared.has('video')&&!declared.has('image')) {
    const backdrops = storyboardMedia(scene,sources).filter(file=>!file.duration||time<file.duration)
    visuals.unshift(...backdrops.map(file=>({i:file.id,file,layer:{role:file.type,start:0,end:duration}})))
  }
  const titles = declared.has('text') ? active.filter(x=>x.layer.role==='text') :
    [{i:'default',layer:{text:scene?.text,start:0,end:duration}}]
  const cues = active.flatMap(({layer,file})=>{
    if(layer.role==='caption') return [layer.text]
    if(layer.role!=='subtitles' || !file) return []
    const timestamp = time-layer.start+(layer.offset || 0)
    return (captions[file.url] || []).filter(cue=>cue.start<=timestamp&&timestamp<cue.end).map(cue=>cue.text)
  })
  if(!declared.has('caption')&&!declared.has('subtitles')&&active.some(x=>x.layer.role==='voice'))
    cues.push(scene?.narration || scene?.text)
  return <div className="timeline-monitor" style={{aspectRatio:(settings.format || '9:16').replace(':',' / ')}}>
    {visuals.map(({file,layer,i})=>file.type==='video'?
      <TimedMedia key={i+file.url} file={file} layer={layer} time={time} playing={playing}/>:
      <img key={i+file.url} src={file.url} alt="" className={layer.role==='graphic'?'graphic':''}
        style={layerPose(layer,time,layer.end)}/>)}
    {titles.filter(({layer,i})=>!(i==='default'&&settings.smartCaptions&&settings.subtitles!==false&&
      (cues.includes(layer.text)||(settings.voice&&settings.voice!=='none'&&!scene?.narration&&!declared.has('voice')
        &&!declared.has('caption')&&!declared.has('subtitles'))))).map(({layer,i})=><div key={i} className="timeline-title"
      style={layerPose(layer,time,layer.end)}>{layer.text}</div>)}
    {settings.subtitles!==false&&cues.filter(Boolean).length>0&&<div className="timeline-captions"
      data-position={scene?.qualityFixes?.captionFit || settings.smartCaptions ? 'safe' : settings.captionStyle?.position || 'bottom'}
      style={{color:settings.captionStyle?.color,fontFamily:settings.captionStyle?.font}}>
      {cues.filter(Boolean).join('\n')}</div>}
    {active.filter(x=>x.file?.type==='audio').map(({file,layer,i})=>
      <TimedMedia key={i+file.url} file={file} layer={layer} time={time} playing={playing}/>)}
  </div>
}
