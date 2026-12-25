import React, {lazy,Suspense,useEffect,useState} from 'react'
import {LayerMotion} from './SceneVisualFields'
import VoiceFields from './VoiceFields'

const TimelineEditor = lazy(()=>import('./TimelineEditor'))

const presets = {
  cinematic: 'Cinematic',
  kinetic: 'Kinetic Typography',
  documentary: 'Documentary',
  data: 'Data Storytelling',
  product: 'Product Promo',
}
const roles = {
  image: ['Obraz', 'image'], video: ['Wideo', 'video'], text: ['Tekst', 'text'], graphic: ['Grafika', 'image'],
  voice: ['Lektor z pliku', 'audio'], music: ['Muzyka', 'audio'], effect: ['Efekt dźwiękowy', 'audio'],
  caption: ['Napis', 'text'], subtitles: ['Napisy SRT', 'subtitles'], words: ['Znaczniki słów JSON', 'json'],
}

function Select({label, value, options, onChange}) {
  return <label>{label}<select aria-label={label} value={value}
    onChange={event => onChange(event.target.value)}>
    {Object.entries(options).map(([key, text]) => <option value={key} key={key}>{text}</option>)}
  </select></label>
}

function NumberField({label, value, onChange, min = 0, max = 600, step = 0.1, optional = false}) {
  return <label>{label}<input type="number" aria-label={label} min={min} max={max} step={step}
    value={value ?? ''} placeholder={optional ? 'Do końca warstwy' : undefined}
    onChange={event => {
      if (event.target.value === '') {
        onChange(optional ? null : min)
      } else {
        onChange(event.target.valueAsNumber)
      }
    }}/></label>
}

export default function ReelFields({value = {}, change, disabled, sources = [], board = [], boardUrl,
                                    sceneActions, mediaVersions = [], historyStore, quality}) {
  const [discovered,setDiscovered] = useState(null)
  const update = (key, next) => change({...value, [key]: next})
  const layers = value.placements || []
  const style = value.captionStyle || {}
  const editStyle = (key, next) => update('captionStyle', {...style, [key]: next})
  useEffect(()=>{
    if(!boardUrl) return
    const abort = new AbortController()
    fetch(boardUrl,{signal:abort.signal}).then(response=>response.ok?response.json():null).then(result=>{
      if(Array.isArray(result?.scenes)) setDiscovered({url:boardUrl,scenes:result.scenes})
    }).catch(()=>{})
    return ()=>abort.abort()
  },[boardUrl])
  const received = boardUrl===discovered?.url ? discovered?.scenes || [] : []
  const scenes = (board.length ? board.map((scene,i)=>{
    const runtime = scene.id ? received.find(item=>item.id===scene.id) : received[i]
    return {...runtime,...scene}
  }) : received).map(scene=>{
    const version = mediaVersions.findLast(item=>item.scene.id===scene.id &&
      item.scene.variation===(scene.variation || 0))
    return version ? {...scene,visualAsset:version.scene.visualAsset,motionAsset:version.scene.motionAsset} : scene
  })
  function layerInspector(index, layer, removed, apply=next=>update('placements',next)) {
    const edit = (_,fields)=>apply(layers.map((current,i)=>i===index?{...current,...fields}:current))
    const type = roles[layer.role][1]
    const candidates = sources.filter(source => source.types.includes(type))
    const assets = candidates.find(source=>source.id===layer.source)?.files?.filter(file=>file.type===type) || []
    return <>
      <div className="two">
        {!removed&&<NumberField label="Scena" value={layer.scene} min={1} max={60} step={1} onChange={scene => edit(index, {scene})}/>}
        <Select label="Warstwa" options={Object.fromEntries(Object.entries(roles).map(([k, [title]]) => [k, title]))}
          value={layer.role} onChange={role => edit(index, {role, source:'', filename:'', text:'', offset:0, fadeIn:0, fadeOut:0})}/>
      </div>
      {type === 'text' ? <label>Treść<textarea rows={2} maxLength={500}
        value={layer.text || ''} onChange={e => edit(index, {text:e.target.value})}/></label> :
        <Select label="Blok źródłowy" options={{'':'Wybierz połączony blok',
          ...(layer.source && !candidates.some(c => c.id === layer.source) ? {[layer.source]:layer.source} : {}),
          ...Object.fromEntries(candidates.map(c => [c.id,c.label]))}}
          value={layer.source || ''} onChange={source => edit(index, {source,filename:''})}/>}
      {type !== 'text' && (assets.length>1 || layer.filename) && <Select label="Artefakt"
        options={{'':'Domyślny plik',...(layer.filename?{[layer.filename]:layer.filename}:{}),
          ...Object.fromEntries(assets.map(file=>[file.filename,file.filename]))}}
        value={layer.filename || ''} onChange={filename=>edit(index,{filename})}/>}
      <div className="two">
        <NumberField label="Początek w scenie (s)" value={layer.start ?? 0} step="any" onChange={start => edit(index, {start})}/>
        <NumberField label="Koniec w scenie (s)" value={layer.end} step="any" optional onChange={end => edit(index, {end})}/>
        {type !== 'text' && type !== 'image' &&
          <NumberField label="Przesunięcie w źródle (s)" value={layer.offset ?? 0} step="any" onChange={offset => edit(index, {offset})}/>}
        {type === 'audio' && <>
          <NumberField label="Głośność (×)" value={layer.gain ?? 1} max={3} onChange={gain => edit(index, {gain})}/>
          <NumberField label="Narastanie (s)" value={layer.fadeIn ?? 0} onChange={fadeIn => edit(index, {fadeIn})}/>
          <NumberField label="Zanikanie (s)" value={layer.fadeOut ?? 0} onChange={fadeOut => edit(index, {fadeOut})}/>
        </>}
      </div>
      <label className="reel-check"><input type="checkbox" checked={!!layer.muted}
        onChange={event=>edit(index,{muted:event.target.checked})}/> Wycisz warstwę</label>
      {['image','video','graphic','text'].includes(layer.role)&&<details>
        <summary>Położenie i animacja klipu</summary>
        <div className="two">{[['x','X (%)',0,-100,100,1],['y','Y (%)',0,-100,100,1],
          ['scale','Skala (%)',1,25,300,100],['rotation','Obrót (°)',0,-360,360,1],
          ['opacity','Krycie (%)',1,0,100,100]].map(([key,title,initial,min,max,factor])=>
          <NumberField key={key} label={title} min={min} max={max} step="any"
            value={(layer.transform?.[key] ?? initial)*factor}
            onChange={number=>edit(index,{transform:{...layer.transform,[key]:number/factor}})}/>)}</div>
        {layer.transform&&<button type="button" className="quiet" onClick={()=>edit(index,{transform:null})}>Przywróć położenie</button>}
        <LayerMotion label="Klatki kluczowe klipu" motion={layer.motion} update={motion=>edit(index,{motion})}/>
      </details>}
      <button type="button" className="quiet danger" onClick={()=>{
        apply(layers.filter((_,i)=>i!==index))
        removed?.()
      }}>Usuń warstwę</button>
    </>
  }
  return <fieldset className="film reel-fields" disabled={disabled}>
    {!value.animation2d&&<Select label="Szablon rolki" options={presets} value={value.preset || 'cinematic'} onChange={v => update('preset', v)}/>}
    <div className="two">
      <Select label="Proporcje" options={{'9:16':'9:16','16:9':'16:9','1:1':'1:1'}}
        value={value.format || '9:16'} onChange={v => update('format', v)}/>
      <Select label="Jakość MP4" options={{360:'Szybki podgląd 360p',720:'Finalny 720p',1080:'Finalny 1080p'}}
        value={value.resolution || 720} onChange={v => update('resolution', +v)}/>
      <Select label="Enkoder MP4" options={{cpu:'CPU',nvenc:'GPU · NVIDIA NVENC z rezerwą CPU'}}
        value={value.encoder || 'cpu'} onChange={v => update('encoder', v)}/>
      <Select label="Przejście" options={{preset:'Z szablonu',cut:'Cięcie',fade:'Wygaszenie do czerni',slide:'Przesunięcie',zoom:'Zoom',crossfade:'Przenikanie'}}
        value={value.transition || 'preset'} onChange={v => update('transition', v)}/>
      <Select label="Ruch kamery" options={{preset:'Z szablonu',static:'Statyczny',pan:'Panoramowanie',zoom:'Zoom','ken-burns':'Ken Burns'}}
        value={value.camera || 'preset'} onChange={v => update('camera', v)}/>
      {!value.animation2d&&<><Select label="Klatki/s" options={{24:'24',25:'25',30:'30',60:'60'}} value={value.fps || 30}
        onChange={v => update('fps', +v)}/>
      <Select label="Lektor" options={{none:'Bez lektora','pl-PL':'Polski','en-US':'Angielski'}}
        value={value.voice || 'none'} onChange={v => change({...value,voice:v,
          speech:{...value.speech,provider:'auto'}})}/></>}
      <NumberField label="Głośność lektora (×)" value={value.voiceGain ?? 1} max={3} onChange={v => update('voiceGain', v)}/>
    </div>
    {value.voice&&value.voice!=='none'&&<VoiceFields language={value.voice}
      value={{provider:value.editorial?'auto':'windows',speed:1,pause:.25,pronunciation:{},...value.speech}}
      change={speech=>change({...value,speech,editorial:true,naturalSpeech:true})}/>}
    {Object.entries({syncNarration:'Wydłuż sceny do czasu narracji',ducking:'Ścisz muzykę pod głosem',subtitles:'Wyświetl napisy'}).map(([key, name]) =>
      <label className="reel-check" key={key}><input type="checkbox" checked={value[key] !== false}
        onChange={e => update(key, e.target.checked)}/> {name}</label>)}
    <details>
      <summary>Wygląd napisów</summary>
      <div className="two">
        <Select label="Font" options={{Arial:'Arial',Georgia:'Georgia',Consolas:'Consolas',Verdana:'Verdana'}}
          value={style.font || 'Arial'} onChange={v => editStyle('font', v)}/>
        <Select label="Pozycja napisów" options={{bottom:'Dół',center:'Środek',top:'Góra'}}
          value={style.position || 'bottom'} onChange={v => editStyle('position', v)}/>
        <label>Kolor<input type="color" value={style.color || '#ffffff'} onChange={e => editStyle('color', e.target.value)}/></label>
        {value.animation2d&&<>
          <label>Aktywne słowo<input type="color" value={style.activeColor||'#ffff00'}
            onChange={e=>editStyle('activeColor',e.target.value)}/></label>
          <Select label="Podświetlenie" options={{color:'Kolor',underline:'Podkreślenie',outline:'Obrys'}}
            value={style.highlight||'color'} onChange={v=>editStyle('highlight',v)}/>
        </>}
        <NumberField label="Rozmiar (%)" value={style.size ?? 5} min={2} max={12} onChange={v => editStyle('size', v)}/>
        <NumberField label="Obrys (%)" value={style.outline ?? 0.36} max={1} step={0.01} onChange={v => editStyle('outline', v)}/>
      </div>
    </details>
    <p className="subtle">Podłącz oś czasu Storyboardu i porty mediów. Przypisz każdy plik do sceny.</p>
    <Suspense fallback={<p className="subtle">Wczytywanie osi czasu…</p>}>
      <TimelineEditor settings={value} board={scenes} sources={sources} disabled={disabled}
        onChange={next=>update('placements',next)} renderInspector={layerInspector}
        sceneActions={sceneActions&&{...sceneActions,
          change:(index,scene,placements)=>sceneActions.change(index,scene,placements,scenes)}}
        historyStore={historyStore} quality={quality}/>
    </Suspense>
    <details>
      <summary>Parametry warstw</summary>
      {layers.map((layer,index)=><details key={index} className="reel-layer">
        <summary>Scena {layer.scene} · {roles[layer.role][0]}</summary>
        {layerInspector(index,layer)}
      </details>)}
      <button type="button" className="secondary" disabled={disabled || layers.length >= 120}
        onClick={() => update('placements', [...layers, {scene:1, role:'image', source:'', start:0}])}>Dodaj warstwę</button>
    </details>
  </fieldset>
}
