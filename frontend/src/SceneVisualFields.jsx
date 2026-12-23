import React, {useState} from 'react'
import catalog from '../../backend/visual_catalog.json'

const controls = [
  ['easing','Tempo ruchu',catalog.options.easing],
  ['camera','Kamera',catalog.options.camera],
  ['overlay','Animowana nakładka',catalog.options.overlay],
  ['typography','Typografia',catalog.typography],
  ['palette','Paleta',catalog.palettes],
  ['transition','Przejście do sceny',catalog.options.transition],
]

export default function SceneVisualFields({scene, api, change}) {
  const [preview,setPreview] = useState(null)
  const [error,setError] = useState('')
  const [loading,setLoading] = useState(false)
  const visual = scene.visual
  const bars = visual?.bars || []
  const label = visual ? catalog.templates[visual.template]?.label || 'Automatycznie' : 'Z rolki'
  const version = JSON.stringify([visual,scene.text,scene.visualPrompt])
  const edit = (field,value) => change({...visual,[field]:value})
  const updateBar = (index,field,value) => edit('bars',bars.map((bar,i) => i===index ? {...bar,[field]:value} : bar))

  async function loadPreview() {
    setError(''); setLoading(true)
    try {
      const request = {text:scene.text?.trim() || 'Przykładowa scena',duration:3,
        visualPrompt:scene.visualPrompt || '',visual}
      const result = await api('/api/reel/visual-preview',{method:'POST',body:JSON.stringify(request)})
      setPreview({...result,version})
    } catch (error) {
      setError(error.message)
    } finally {
      setLoading(false)
    }
  }

  return <details>
    <summary>Animacja sceny · {label}</summary>
    <label>Szablon animacji<select value={visual?.template || ''} onChange={event =>
      change(event.target.value ? {...visual,template:event.target.value} : null)}>
      <option value="">Ustawienia rolki</option>
      <option value="auto">Automatycznie</option>
      {Object.entries(catalog.templates).map(([id,template])=><option key={id} value={id}>{template.label}</option>)}
    </select></label>
    {visual && <>
      <div className="two">{controls.map(([field,label,choices])=><label key={field}>{label}
        <select value={visual[field] || ''} onChange={event=>edit(field,event.target.value || null)}>
          <option value="">Z szablonu</option>
          {Object.entries(choices).map(([key,value])=><option key={key} value={key}>{value.label || value}</option>)}
        </select>
      </label>)}</div>
      <details>
        <summary>Dane do infografiki</summary>
        {bars.map((bar,i)=><div className="two" key={i}>
          <label>Etykieta<input maxLength={45} value={bar.label} onChange={event=>updateBar(i,'label',event.target.value)}/></label>
          <label>Procent<input type="number" min="0" max="100" step="any" value={bar.value}
            onChange={event=>updateBar(i,'value',Number(event.target.value))}/></label>
          <button type="button" className="quiet" onClick={()=>edit('bars',bars.filter((_,index)=>index!==i))}>Usuń słupek</button>
        </div>)}
        <button type="button" className="secondary" disabled={bars.length>=5}
          onClick={()=>edit('bars',[...bars,{label:'',value:0}])}>Dodaj słupek</button>
      </details>
      <button type="button" className="secondary" disabled={loading} onClick={loadPreview}>
        {loading?'Wczytywanie…':'Podgląd animacji'}
      </button>
      {error && <p role="alert" className="error-text">{error}</p>}
      {preview?.version===version && <>
        <p className="subtle">{catalog.templates[preview.template]?.label} · próbka bez mediów</p>
        <iframe title="Podgląd animacji sceny" className="scene-visual-preview" sandbox="allow-scripts"
          srcDoc={preview.html} width="216" height="384"/>
      </>}
    </>}
  </details>
}
