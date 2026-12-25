import React, {useState} from 'react'
import SceneVisualFields from './SceneVisualFields'
import QualityReport from './QualityReport'
import {productionModes} from './smartReel.mjs'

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
      <label>Tekst narracji<textarea rows="2" maxLength="500" placeholder="Z tytułu sceny"
        value={scene.narration || ''} onChange={event=>edit('narration',event.target.value)}/></label>
      <div className="timeline-toolbar">
        <button type="button" className="secondary" onClick={()=>add('voice')}>Dodaj plik narracji</button>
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
