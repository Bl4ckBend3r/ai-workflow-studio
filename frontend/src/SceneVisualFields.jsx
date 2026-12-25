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

const renderers = {auto:'Automatycznie według sceny', 'hyperframes-2':'HyperFrames 2.0',
  classic:'HyperFrames klasyczny',remotion:'Remotion',blender:'Blender 3D',ffmpeg:'FFmpeg · uproszczona scena'}
const blenderOptions = [
  ['template','Szablon 3D',{auto:'Według sceny',typography:'Typografia',product:'Prezentacja produktu',
    chart:'Wykres',abstract:'Abstrakcja',leaf:'Liść',book:'Książka',planet:'Planeta',water:'Kropla',sun:'Słońce'}],
  ['device','Urządzenie',{auto:'Automatycznie',gpu:'GPU z rezerwą CPU',cpu:'CPU'}],
  ['camera','Kamera 3D',{orbit:'Orbita',push:'Zbliżenie',static:'Stała'}],
]
const treatments = [
  ['mask','Maska tła',{full:'Pełny kadr',rounded:'Zaokrąglona',diagonal:'Ukośna',oval:'Owalna'}],
  ['gradient','Gradient',{none:'Wyłączony',shade:'Przyciemnienie od dołu',spotlight:'Światło punktowe'}],
  ['shadow','Cień tekstu',{none:'Wyłączony',soft:'Miękki',strong:'Mocny'}],
]
const layers = {media:'Tło',title:'Tytuł',overlay:'Nakładka',chart:'Wykres',counter:'Licznik'}
const transforms = [
  ['at','Czas (%)',0,100,100,0],['x','Przesunięcie X (%)',-100,100,1,0],
  ['y','Przesunięcie Y (%)',-100,100,1,0],['scale','Skala (%)',25,300,100,1],
  ['rotation','Obrót (°)',-360,360,1,0],
  ['opacity','Krycie (%)',0,100,100,1],
]

export function LayerMotion({label, motion, update}) {
  const frames = motion?.keyframes || []
  const edit = (field,value) => update({...motion,[field]:value})
  const updateFrame = (index,field,value) => edit('keyframes',
    frames.map((frame,i)=>i===index ? {...frame,[field]:value} : frame))
  const nextAt = frames.length ? (frames.at(-1).at+1)/2 : 0

  return <details>
    <summary>{label}</summary>
    <div className="two">
      {[['start','Początek (%)',0],['end','Koniec (%)',1]].map(([key,title,initial])=>
        <label key={key}>{title}<input type="number" step="any" min="0" max="100"
          value={(motion?.[key] ?? initial)*100} onChange={event=>edit(key,Number(event.target.value)/100)}/></label>)}
      <label>Easing<select value={motion?.easing || ''} onChange={event=>edit('easing',event.target.value || null)}>
        <option value="">Z szablonu</option>
        {Object.entries(catalog.options.easing).map(([id,title])=><option key={id} value={id}>{title}</option>)}
      </select></label>
    </div>
    {frames.map((frame,i)=><fieldset key={i}>
      <legend>Klatka kluczowa {i+1}</legend>
      <div className="two">{transforms.map(([key,title,min,max,factor,initial])=>
        <label key={key}>{title}<input type="number" step="any" min={min} max={max}
          value={(frame[key] ?? initial)*factor}
          onChange={event=>updateFrame(i,key,Number(event.target.value)/factor)}/></label>)}</div>
      <button type="button" className="quiet" onClick={()=>edit('keyframes',frames.filter((_,index)=>index!==i))}>Usuń klatkę</button>
    </fieldset>)}
    <button type="button" className="secondary" disabled={frames.length>=8 || nextAt>=1}
      onClick={()=>edit('keyframes',[...frames,{at:nextAt}])}>Dodaj klatkę kluczową</button>
    {motion && <button type="button" className="quiet" onClick={()=>update(null)}>Przywróć ruch szablonu</button>}
  </details>
}

export default function SceneVisualFields({scene, api, change}) {
  const [preview,setPreview] = useState(null)
  const [error,setError] = useState('')
  const [loading,setLoading] = useState(false)
  const [format,setFormat] = useState('9:16')
  const visual = scene.visual
  const bars = visual?.bars || []
  const label = visual ? catalog.templates[visual.template]?.label || 'Automatycznie' : 'Z rolki'
  const version = JSON.stringify([visual,scene.text,scene.narration,scene.productionMode,scene.visualPrompt,scene.duration,format,scene.illustration,scene.variation])
  const edit = (field,value) => change({...visual,[field]:value})
  const updateBar = (index,field,value) => edit('bars',bars.map((bar,i) => i===index ? {...bar,[field]:value} : bar))
  const updateMotion = (layer,value) => {
    const motion = {...visual.motion}
    if(value) motion[layer] = value
    else delete motion[layer]
    edit('motion',motion)
  }
  const updateTreatment = (field,value) => edit('treatment',{...visual.treatment,[field]:value})

  async function loadPreview() {
    setError(''); setLoading(true)
    try {
      const request = {text:scene.text?.trim() || 'Przykładowa scena',duration:Number(scene.duration) || 3,
        visualPrompt:scene.visualPrompt || '',narration:scene.narration||'',productionMode:scene.productionMode,visual,
        illustration:scene.illustration,variation:scene.variation}
      const result = await api('/api/reel/visual-preview?format='+encodeURIComponent(format),
        {method:'POST',body:JSON.stringify(request)})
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
      {['2d','motion','whiteboard','3d'].includes(scene.productionMode)&&<>
        <label>Kompozycja<select value={visual.composition?.process||'auto'} onChange={e=>edit('composition',{...visual.composition,process:e.target.value})}>
          {Object.entries({auto:'Automatyczna',evaporation:'Parowanie',clouds:'Chmury',rain:'Deszcz',river:'Rzeka',growth:'Kiełkowanie',data:'Wykres'}).map(([v,label])=><option key={v} value={v}>{label}</option>)}
        </select></label>
        <label>Oświetlenie<select value={visual.composition?.lighting||'day'} onChange={e=>edit('composition',{...visual.composition,lighting:e.target.value})}>
          <option value="day">Dzień</option><option value="dawn">Świt</option><option value="evening">Wieczór</option>
        </select></label>
        {Object.entries({foreground:'Pierwszy plan',character:'Obserwator'}).map(([key,title])=><label key={key}>
          <input type="checkbox" checked={visual.composition?.[key]??key==='foreground'}
            onChange={e=>edit('composition',{...visual.composition,[key]:e.target.checked})}/> {title}</label>)}
      </>}
      <label>Renderer sceny<select value={visual.renderer || 'classic'} onChange={event=>edit('renderer',event.target.value)}>
        {Object.entries(renderers).filter(([key])=>!scene.illustration||['hyperframes-2','remotion'].includes(key))
          .map(([key,title])=><option key={key} value={key}>{title}</option>)}
      </select></label>
      {visual.renderer==='blender'&&<div className="two">
        {blenderOptions.map(([key,title,choices])=><label key={key}>{title}
          <select value={visual.blender?.[key] || Object.keys(choices)[0]}
            onChange={event=>edit('blender',{...visual.blender,[key]:event.target.value})}>
            {Object.entries(choices).map(([id,label])=><option key={id} value={id}>{label}</option>)}
          </select></label>)}
        {[['depth','Głębokość',.15,.02,.6,.01],['spin','Obroty',1,-3,3,.1],['samples','Próbki',4,1,32,1]]
          .map(([key,title,initial,min,max,step])=><label key={key}>{title}
            <input type="number" min={min} max={max} step={step} value={visual.blender?.[key] ?? initial}
              onChange={event=>edit('blender',{...visual.blender,[key]:event.target.valueAsNumber})}/>
          </label>)}
      </div>}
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
      {visual.renderer==='blender'&&<LayerMotion label="Klatki kluczowe tytułu 3D" motion={visual.motion?.title}
        update={value=>updateMotion('title',value)}/>}
      {['auto','hyperframes-2','remotion'].includes(visual.renderer) && <details>
        <summary>Warstwy i klatki kluczowe</summary>
        <div className="two">{treatments.map(([key,title,choices])=><label key={key}>{title}
          <select value={visual.treatment?.[key] || ''} onChange={event=>updateTreatment(key,event.target.value || null)}>
            <option value="">Z szablonu</option>
            {Object.entries(choices).map(([id,label])=><option key={id} value={id}>{label}</option>)}
          </select></label>)}
          <label>Siła paralaksy (%)<input type="number" min="0" max="100" step="any" placeholder="Z szablonu"
            value={visual.treatment?.parallax!=null?visual.treatment.parallax*100:''}
            onChange={event=>updateTreatment('parallax',event.target.value===''?null:Number(event.target.value)/100)}/></label>
        </div>
        <label><input type="checkbox" checked={visual.safeZones ?? true}
          onChange={event=>edit('safeZones',event.target.checked)}/> Bezpieczne strefy w pionie</label>
        <label><input type="checkbox" checked={!!visual.counter}
          onChange={event=>edit('counter',event.target.checked ? {value:100,label:'',suffix:''} : null)}/> Pokaż licznik</label>
        {visual.counter && <div className="two">
          {[['value','Wartość',7],['label','Etykieta',45],['suffix','Jednostka',8]].map(([key,title,max])=>
            <label key={key}>{title}<input type={key==='value'?'number':'text'} maxLength={max}
              min={key==='value'?-9999999:undefined} max={key==='value'?9999999:undefined}
              value={visual.counter[key]} onChange={event=>edit('counter',
                {...visual.counter,[key]:key==='value'?Number(event.target.value):event.target.value})}/></label>)}
        </div>}
        {Object.entries(layers).map(([id,title])=><LayerMotion key={id} label={title} motion={visual.motion?.[id]}
          update={value=>updateMotion(id,value)}/>)}
      </details>}
      {visual.renderer==='ffmpeg' ? <p className="subtle">Klip sceny pojawi się w Rezultatach po renderowaniu.</p> : <>
        <label>Proporcje podglądu<select value={format} onChange={event=>setFormat(event.target.value)}>
          {['9:16','16:9','1:1'].map(id=><option key={id}>{id}</option>)}
        </select></label>
        <button type="button" className="secondary" disabled={loading} onClick={loadPreview}>
          {loading?'Wczytywanie…':'Podgląd animacji'}
        </button>
      </>}
      {error && <p role="alert" className="error-text">{error}</p>}
      {preview?.version===version && <>
        <p className="subtle">{catalog.templates[preview.template]?.label} · {renderers[preview.renderer]} ·
          {['remotion','blender'].includes(preview.renderer)?' szkic Visual Engine bez mediów':' próbka bez mediów'}</p>
        <iframe title="Podgląd animacji sceny" className="scene-visual-preview" sandbox="allow-scripts"
          srcDoc={preview.html} width={preview.width} height={preview.height}/>
      </>}
    </>}
  </details>
}
