import React, {useState} from 'react'
import SceneVisualFields from './SceneVisualFields'
import QualityReport from './QualityReport'
import {productionModes} from './smartReel.mjs'
import {IllustrationFields} from './AnimationFields.jsx'

const controls = {
  size:['Plan',{wide:'Szeroki',medium:'Średni',close:'Zbliżenie',macro:'Makro',aerial:'Z lotu ptaka'}],
  renderer:['Silnik',{auto:'Scena','hyperframes-2':'HyperFrames',remotion:'Remotion',blender:'Blender',ffmpeg:'FFmpeg'}],
  move:['Kamera',{auto:'Auto',hold:'Stała',pan:'Panorama',tilt:'Pion',track:'Jazda',orbit:'Orbita',follow:'Śledzenie'}],
  transition:['Wejście',{cut:'Cięcie',match:'Dopasowanie kadru',crossfade:'Przenikanie'}],
  action:['Ruch obiektu',{auto:'Auto',none:'Brak',drift:'Dryf',fall:'Opadanie',rise:'Wznoszenie',orbit:'Orbita'}]
}

function Shots({direction,edit,media}) {
  const shots=direction?.shots||[]
  const save=patch=>edit('direction',{profile:'natural',...direction,...patch})
  const update=(i,key,value)=>save({shots:shots.map((s,j)=>j===i?{...s,[key]:value}:s)})
  return <details><summary>Ujęcia · {shots.length}</summary>
    {shots.length>0&&<label>Profil<select value={direction.profile} onChange={e=>save({profile:e.target.value})}>
      <option value="natural">Naturalny</option><option value="warm">Ciepły</option>
      <option value="cool">Chłodny</option><option value="noir">Noir</option>
    </select></label>}
    {shots.map((s,i)=><details key={i}><summary>{i+1} · {controls.size[1][s.size||'medium']}</summary>
      {Object.entries(controls).map(([key,[label,values]])=><label key={key}>{label}
        <select value={s[key]||(key==='size'?'medium':Object.keys(values)[0])} onChange={e=>update(i,key,e.target.value)}>
          {Object.entries(values).map(([value,name])=><option key={value} value={value}>{name}</option>)}
        </select></label>)}
      {['reference','foreground'].map(key=><label key={key}>{key==='reference'?'Tło':'Pierwszy plan'}
        <select value={s[key]||''} onChange={e=>update(i,key,e.target.value||null)}>
          <option value="">{key==='reference'?'Media sceny':'Brak'}</option>
          {media.map(m=><option key={m.id} value={m.id}>{m.label}</option>)}
        </select></label>)}
      {Object.entries({weight:['Waga czasu',.1,10],offset:['Start źródła (s)',0,600],
        focusX:['Punkt X',0,1],focusY:['Punkt Y',0,1]}).map(([key,[label,min,max]])=><label key={key}>{label}
          <input type="number" step=".01" min={min} max={max} value={s[key]??({weight:1,offset:0}[key]??.5)}
            onChange={e=>{const n=e.target.valueAsNumber;if(n>=min&&n<=max)update(i,key,n)}}/>
        </label>)}
      <button type="button" className="secondary" onClick={()=>shots.length===1?edit('direction',null):
        save({shots:shots.filter((_,j)=>j!==i)})}>Usuń ujęcie</button>
    </details>)}
    <button type="button" className="secondary" disabled={shots.length>=8}
      onClick={()=>save({shots:[...shots,{size:shots.length?'close':'wide',transition:shots.length?'match':'cut'}]})}>Dodaj ujęcie</button>
  </details>
}

export default function SceneEditor({scene,sources,change,add,history,undo,redo,restore,actions,disabled,quality}) {
  const [version,setVersion] = useState('')
  const [error,setError] = useState('')
  const [progress,setProgress] = useState('')
  const [preview,setPreview] = useState(null)
  const [checked,setChecked] = useState(null)
  async function run(type) {
    setError(''); setProgress(type==='render'?'Renderowanie sceny…':'Regenerowanie mediów sceny…')
    try {
      const output = await actions[type](scene)
      if(type==='render') {
        setPreview(output)
        setChecked(output.metadata?.qualityReport || null)
      }
      else if(output.variation!==scene.variation) change({...scene,variation:output.variation})
    } catch (error) {
      setError(error.message)
      if(error.qualityReport) setChecked(error.qualityReport)
    } finally {setProgress('')}
  }
  const edit = (name,value)=>{
    setError('')
    try { change({...scene,[name]:value}) } catch(error) { setError(error.message) }
  }
  const locked = disabled||!!progress
  function fix(code) {
    const current = scene.qualityFixes || {}
    if(code==='fit_captions') edit('qualityFixes',{...current,captionFit:true})
    if(code==='lower_audio') edit('qualityFixes',{...current,
      audioGain:Math.max(.25,Math.round((current.audioGain??1)*.8*100)/100)})
    setChecked(null)
  }
  const media = sources.filter(source=>source.kind!=='scene_generator'&&
    (source.types.includes('image')||source.types.includes('video')))
  return <details className="scene-editor" open>
    <summary>Edytor sceny</summary>
    <fieldset disabled={locked}>
      <label>Tytuł sceny<textarea rows="2" maxLength="500" value={scene.text || ''}
        onChange={event=>edit('text',event.target.value)}/></label>
      <label>Czas sceny (s)<input type="number" min=".5" max="60" step="any"
        value={scene.duration} onChange={event=>{
          const value = event.target.valueAsNumber
          if(value>=.5&&value<=60) edit('duration',value)
        }}/></label>
      <label>Prompt wizualny<textarea rows="2" maxLength="3000" value={scene.visualPrompt || ''}
        onChange={event=>edit('visualPrompt',event.target.value)}/></label>
      <label>Tryb produkcji<select value={scene.productionMode||''} onChange={e=>edit('productionMode',e.target.value||null)}>
        <option value="">Dotychczasowy</option>{Object.entries(productionModes).map(([v,label])=><option key={v} value={v}>{label}</option>)}
      </select></label>
      <label>Media sceny<select value={scene.mediaSource || ''} onChange={event=>edit('mediaSource',event.target.value||null)}>
        <option value="">Zachowaj wygenerowane media</option>
        {scene.mediaSource&&!media.some(item=>item.id===scene.mediaSource)&&
          <option value={scene.mediaSource}>{scene.mediaSource}</option>}
        {media.map(item=><option key={item.id} value={item.id}>{item.label}</option>)}
      </select></label>
      {scene.illustration?<IllustrationFields value={scene.illustration} text={scene.narration||scene.text} change={v=>edit('illustration',v)}/>:
        <Shots direction={scene.direction} edit={edit} media={media}/>}
      <label>Tekst narracji<textarea rows="2" maxLength="500" placeholder="Z tytułu sceny" readOnly={!!scene.illustration}
        value={scene.narration || ''} onChange={event=>edit('narration',event.target.value)}/></label>
      <div className="timeline-toolbar">
        {!scene.illustration&&<button type="button" className="secondary" onClick={()=>add('voice')}>Dodaj plik narracji</button>}
        <button type="button" className="secondary" onClick={()=>add('caption')}>Dodaj napis</button>
      </div>
      <SceneVisualFields scene={scene} api={actions.api} change={visual=>edit('visual',visual)}/>
      <div className="timeline-toolbar">
        <button type="button" className="secondary" disabled={!history.past.length} onClick={undo}>Cofnij</button>
        <button type="button" className="secondary" disabled={!history.future.length} onClick={redo}>Ponów</button>
        <label>Wersja sceny<select value={version} onChange={event=>setVersion(event.target.value)}>
          <option value="">Wybierz wersję</option>
          {history.past.map((entry,i)=><option key={entry.time+':'+i} value={i}>
            {i+1} · {new Date(entry.time).toLocaleTimeString('pl-PL')} · {entry.scene.text?.slice(0,20)}
          </option>)}
        </select></label>
        <button type="button" className="secondary" disabled={version===''||!history.past[+version]}
          onClick={()=>{restore(+version);setVersion('')}}>Przywróć wersję</button>
      </div>
      <div className="timeline-toolbar">
        <button type="button" className="secondary" disabled={!actions.render} onClick={()=>run('render')}>Renderuj scenę</button>
        <button type="button" className="secondary" disabled={!actions.regenerate||!!scene.mediaSource}
          onClick={()=>run('regenerate')}>Regeneruj media sceny</button>
      </div>
    </fieldset>
    {progress&&<p role="status">{progress}</p>}
    {error&&<p className="error-text" role="alert">{error}</p>}
    <QualityReport report={checked || quality} fix={locked?null:fix}/>
    {preview&&<video className="scene-editor-render" controls src={preview.url} preload="metadata"/>}
  </details>
}
