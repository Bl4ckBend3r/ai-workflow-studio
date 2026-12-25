import React, {useEffect,useRef,useState} from 'react'
import TimelinePreview from './TimelinePreview'
import SceneEditor from './SceneEditor'
import QualityReport from './QualityReport'
import {layerAsset,layerEnd,moveLayer,restoreSceneLayers,splitLayer,storyboardMedia} from './timeline.mjs'

const tracks = [
  ['Obraz i wideo',['image','video']],
  ['Nakładki i grafiki',['text','graphic']],
  ['Napisy',['caption','subtitles','words']],
  ['Narracja',['voice']], ['Muzyka',['music']], ['Efekty',['effect']],
]
const timecode = time => {
  const ms = Math.round(time*1000)
  return String(Math.floor(ms/60000)).padStart(2,'0')+':'+
    (ms%60000/1000).toFixed(3).padStart(6,'0')
}

export default function TimelineEditor({settings,board,sources,onChange,renderInspector,disabled,sceneActions,historyStore,quality}) {
  const dialog = useRef(null)
  const drag = useRef(null)
  const clock = useRef(0)
  const fallbackHistory = useRef(new Map())
  const [,refreshHistory] = useState(0)
  const [open,setOpen] = useState(false)
  const [sceneNumber,setScene] = useState(1)
  const [selected,setSelected] = useState(null)
  const [draft,setDraft] = useState(null)
  const [time,setTime] = useState(0)
  const [playing,setPlaying] = useState(false)
  const [zoom,setZoom] = useState(1)
  const placements = settings.placements || []
  const scene = board[sceneNumber-1]
  const store = historyStore || fallbackHistory.current
  const historyKey = (sceneActions?.id || '')+':'+(scene?.id || sceneNumber)
  const history = store.get(historyKey) || {past:[],future:[]}
  const snapshot = ()=>({scene,time:Date.now(),layers:placements.filter(layer=>layer.scene===sceneNumber)})
  const updateHistory = (past,future)=>{
    store.set(historyKey,{past:past.slice(-30),future})
    refreshHistory(value=>value+1)
  }
  const remember = ()=>updateHistory([...history.past,snapshot()],[])
  const updateLayers = next=>{remember();onChange(next)}
  function updateScene(next) {
    const limit = sceneTime(next)
    if(placements.some(layer=>layer.scene===sceneNumber && (layer.start>=limit || layer.end>limit+1e-8)))
      throw new Error('Najpierw przytnij klipy wykraczające poza nowy czas sceny.')
    remember()
    sceneActions.change(sceneNumber,next)
  }
  function versionFrom(entry,past,future) {
    setSelected(null); setPlaying(false); seek(0)
    updateHistory(past,future)
    sceneActions.change(sceneNumber,entry.scene,restoreSceneLayers(placements,sceneNumber,entry.layers))
  }
  const fps = settings.fps || 30
  const frame = 1/fps
  const sceneTime = item=>item.illustration ? Math.round(item.duration*fps)/fps :
    Math.ceil((Number(item.duration)||.5)*fps-1e-8)/fps
  const duration = scene ? sceneTime(scene) : 0
  const sceneStart = board.slice(0,sceneNumber-1).reduce((sum,item)=>sum+sceneTime(item),0)
  const width = Math.min(16000,Math.max(580,duration*100)*zoom)
  const entries = placements.flatMap((layer,index)=>layer.scene===sceneNumber?
    [{index,layer:{start:0,...(draft?.index===index?draft.layer:layer)}}]:[])
  const endOf = layer=>layerEnd(layer,duration,layerAsset(layer,sources,scene)?.duration)
  const selectedLayer = entries.find(item=>item.index===selected)?.layer
  const split = selectedLayer && splitLayer(selectedLayer,time,endOf(selectedLayer),frame)
  const track = tracks.find(([,roles])=>roles.includes(selectedLayer?.role))
  const group = entries.filter(({layer})=>{
    if(['text','graphic'].includes(selectedLayer?.role)) return layer.role===selectedLayer.role
    return track?.[1].includes(layer.role)
  })
  const order = group.findIndex(item=>item.index===selected)
  const inherited = entries.some(({layer})=>layer.role==='image'||layer.role==='video') ? [] : storyboardMedia(scene,sources)
  const seek = t=>{ clock.current = t; setTime(t) }
  const row = quality?.scenes.find(item=>item.scene===scene?.id ||
    (!scene?.id&&item.scene===`scene-${String(sceneNumber).padStart(2,'0')}`))
  const sceneQuality = row&&{scenes:[row],counts:Object.fromEntries(['error','warning','info'].map(level=>
    [level,row.findings.filter(note=>note.severity===level).length]))}

  useEffect(()=>{
    if(!playing) return
    let ref, previous = performance.now()
    const tick = now=>{
      const next = Math.min(duration,clock.current+(now-previous)/1000)
      seek(next)
      previous = now
      if(next<duration) ref = requestAnimationFrame(tick)
      else setPlaying(false)
    }
    ref = requestAnimationFrame(tick)
    return ()=>cancelAnimationFrame(ref)
  },[playing,duration])

  function chooseScene(number) {
    setScene(number); setSelected(null); setPlaying(false); seek(0)
  }
  function jumpToScene(row, timestamp) {
    const position = board.findIndex(item=>item.id===row.scene)
    const number = position>=0 ? position+1 : row.index
    if(!board[number-1]) return
    chooseScene(number)
    seek(Math.min(timestamp,sceneTime(board[number-1])))
    setOpen(true)
    dialog.current.showModal()
  }
  function add(role) {
    setSelected(placements.length)
    if(placements.length>=120) return
    updateLayers([...placements,{role,scene:sceneNumber,start:Math.max(0,Math.min(Math.floor(time*fps)/fps,duration-frame))}])
  }
  function orderBy(step) {
    const other = group[order+step].index
    const next = [...placements]
    next[other] = placements[selected]
    next[selected] = placements[other]
    updateLayers(next)
    setSelected(other)
  }
  function begin(event,index,layer,mode) {
    if(disabled || event.button!==0) return
    event.stopPropagation()
    event.currentTarget.setPointerCapture(event.pointerId)
    setPlaying(false); setSelected(index)
    drag.current = {index,layer,mode,x:event.clientX,end:endOf(layer),next:null}
  }
  function move(event) {
    const action = drag.current
    if(!action) return
    const dx = event.clientX-action.x
    if(Math.abs(dx)<2 && !action.next) return
    const mediaLength = layerAsset(action.layer,sources,scene)?.duration
    action.next = moveLayer(action.layer,action.mode,dx*duration/width,duration,action.end,frame,mediaLength)
    setDraft({index:action.index,layer:action.next})
  }
  function finish(commit) {
    const action = drag.current
    if(commit && action?.next&&!disabled) updateLayers(placements.map((layer,i)=>i===action.index?action.next:layer))
    drag.current = null
    setDraft(null)
  }
  const tickStep = Math.max(frame,Math.ceil(duration/12*2)/2)
  const fromPointer = event=> {
    const rect = event.currentTarget.getBoundingClientRect()
    const fraction = Math.max(0,Math.min(1,(event.clientX-rect.left)/rect.width))
    setPlaying(false)
    seek(Math.min(duration,Math.round(fraction*duration*fps)/fps))
  }

  return <>
    <button type="button" className="secondary" disabled={disabled||!board.length}
      onClick={()=>{chooseScene(1); setOpen(true); dialog.current.showModal()}}>Otwórz oś czasu</button>
    {!board.length&&<p className="subtle">Podłącz Storyboard z wpisanymi scenami lub wykonaj workflow, aby wczytać wygenerowaną oś.</p>}
    <QualityReport report={quality} navigate={board.length?jumpToScene:null}/>
    <dialog ref={dialog} className="timeline-dialog" aria-label="Edytor osi czasu"
      onClose={()=>{setOpen(false);setPlaying(false);finish(false)}}>
      {open&&<>
        <header className="timeline-toolbar">
          <h2>Oś czasu</h2>
          <label>Scena<select value={sceneNumber} onChange={event=>chooseScene(+event.target.value)}>
            {board.map((item,i)=><option key={i} value={i+1}>{i+1} · {item.text?.slice(0,48) || timecode(sceneTime(item))}</option>)}
          </select></label>
          <button type="button" className="secondary" onClick={()=>dialog.current.close()}>Zamknij</button>
        </header>
        <div className="timeline-workspace">
          <div className="timeline-preview">
            <TimelinePreview key={sceneNumber} scene={scene} layers={entries.map(x=>x.layer)} sources={sources}
              time={Math.min(time,Math.max(0,duration-.001))} duration={duration} playing={playing} settings={settings}/>
            <p className="subtle">Podgląd źródeł i napisów. Efekty renderera są widoczne w gotowym klipie.</p>
          </div>
          <section aria-label="Ustawienia klipu" className="timeline-inspector">
            {scene&&sceneActions&&<SceneEditor key={historyKey} scene={scene} sources={sources} change={updateScene}
              add={add} history={history} disabled={disabled} quality={sceneQuality}
              actions={{...sceneActions,render:sceneActions.render&&(()=>sceneActions.render(sceneNumber,scene)),
                regenerate:sceneActions.regenerate?.(scene)}}
              undo={()=>versionFrom(history.past.at(-1),history.past.slice(0,-1),[snapshot(),...history.future])}
              redo={()=>versionFrom(history.future[0],[...history.past,snapshot()],history.future.slice(1))}
              restore={index=>versionFrom(history.past[index],[...history.past,snapshot()],[])}/>}
            {selectedLayer ? renderInspector(selected,selectedLayer,()=>setSelected(null),updateLayers) : <p className="subtle">Wybierz klip, aby edytować jego źródło i czasy.</p>}
          </section>
        </div>
        <div className="timeline-toolbar">
          <button type="button" className="secondary" onClick={()=>{
            if(!playing&&time>=duration) seek(0)
            setPlaying(!playing)
          }}>{playing?'Pauza':'Odtwórz'}</button>
          <output aria-label="Czas głowicy">{timecode(sceneStart+time)} · {timecode(time)} w scenie</output>
          <label>Powiększenie<select value={zoom} onChange={event=>setZoom(+event.target.value)}>
            {[.5,1,2,4,8].map(n=><option value={n} key={n}>{n}×</option>)}
          </select></label>
          <button type="button" className="secondary" disabled={!split||placements.length>=120||disabled}
            onClick={()=>updateLayers([...placements.slice(0,selected),...split,...placements.slice(selected+1)])}>Podziel przy głowicy</button>
          <button type="button" className="secondary" disabled={!selectedLayer||order<1||disabled} onClick={()=>orderBy(-1)}>Wcześniejsza warstwa</button>
          <button type="button" className="secondary" disabled={!selectedLayer||order>=group.length-1||disabled} onClick={()=>orderBy(1)}>Późniejsza warstwa</button>
          {!!inherited.length&&<button type="button" className="secondary"
            disabled={placements.length+inherited.length>120||disabled} onClick={()=>{
              setSelected(placements.length)
              updateLayers([...placements,...inherited.map(file=>({role:file.type,scene:sceneNumber,start:0,source:file.node,
                filename:file.filename}))])
            }}>Udostępnij tło do edycji</button>}
        </div>
        <input aria-label="Głowica odtwarzania" type="range" min="0" max={duration} step={frame}
          value={time} onChange={event=>{setPlaying(false);seek(+event.target.value)}}/>
        <div className="timeline-scroll">
          <div className="timeline-grid" style={{gridTemplateColumns:`145px ${width}px`}}>
            <div className="timeline-track-name">Ścieżka</div>
            <div className="timeline-ruler" onPointerDown={fromPointer}>
              {Array.from({length:Math.floor(duration/tickStep)+1},(_,i)=>
                <small key={i} style={{left:`${i*tickStep/duration*100}%`}}>{timecode(sceneStart+i*tickStep)}</small>)}
            </div>
            {tracks.map(([name,roles])=>{
              const clips = entries.filter(({layer})=>roles.includes(layer.role))
              return <React.Fragment key={name}>
                <div className="timeline-track-name">{name}<button type="button" aria-label={'Dodaj klip · '+name}
                  className="quiet" disabled={placements.length>=120||disabled} onClick={()=>add(roles[0])}>+</button></div>
                <div className="timeline-lane" style={{minHeight:Math.max(1,clips.length)*32}}>
                  <i className="timeline-playhead" style={{left:`${time/duration*100}%`}}/>
                  {clips.map(({index,layer},row)=>{
                    const end = Math.min(duration,endOf(layer))
                    return <div key={index} className={'timeline-clip'+(index===selected?' selected':'')+(layer.muted?' muted':'')}
                      style={{left:`${Math.min(layer.start/duration,1)*100}%`,width:`${Math.max(0,end-layer.start)/duration*100}%`,top:row*32+2}}
                      onPointerMove={move} onPointerUp={()=>finish(true)} onPointerCancel={()=>finish(false)}>
                      <button type="button" className="timeline-grip" aria-label="Przytnij początek"
                        onPointerDown={e=>begin(e,index,layer,'start')}/>
                      <button type="button" className="timeline-body" onClick={()=>setSelected(index)}
                        onPointerDown={e=>begin(e,index,layer,'move')}
                        title={`${timecode(layer.start)} – ${timecode(end)}`}>
                        {layer.text || layer.filename || sources.find(source=>source.id===layer.source)?.label || name}
                      </button>
                      <button type="button" className="timeline-grip" aria-label="Przytnij koniec"
                        onPointerDown={e=>begin(e,index,layer,'end')}/>
                    </div>
                  })}
                </div>
              </React.Fragment>
            })}
          </div>
        </div>
      </>}
    </dialog>
  </>
}
