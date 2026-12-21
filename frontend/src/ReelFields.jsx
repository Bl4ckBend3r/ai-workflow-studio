import React from 'react'

const presets = {
  cinematic: 'Cinematic',
  kinetic: 'Kinetic Typography',
  documentary: 'Documentary',
  data: 'Data Storytelling',
  product: 'Product Promo',
}
const roles = {
  image: ['Obraz', 'image'], video: ['Wideo', 'video'], text: ['Tekst', 'text'],
  voice: ['Lektor z pliku', 'audio'], music: ['Muzyka', 'audio'], effect: ['Efekt dźwiękowy', 'audio'],
  subtitles: ['Napisy SRT', 'subtitles'], words: ['Znaczniki słów JSON', 'json'],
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

export default function ReelFields({value = {}, change, disabled, sources = []}) {
  const update = (key, next) => change({...value, [key]: next})
  const layers = value.placements || []
  const style = value.captionStyle || {}
  const edit = (index, fields) => update('placements', layers.map((layer, i) => i === index ? {...layer, ...fields} : layer))
  const editStyle = (key, next) => update('captionStyle', {...style, [key]: next})
  return <fieldset className="film reel-fields" disabled={disabled}>
    <Select label="Szablon rolki" options={presets} value={value.preset || 'cinematic'} onChange={v => update('preset', v)}/>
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
      <Select label="Klatki/s" options={{24:'24',25:'25',30:'30',60:'60'}} value={value.fps || 30}
        onChange={v => update('fps', +v)}/>
      <Select label="Lektor Windows" options={{none:'Bez głosu systemowego','pl-PL':'Polski','en-US':'Angielski'}}
        value={value.voice || 'none'} onChange={v => update('voice', v)}/>
      <NumberField label="Głośność lektora (×)" value={value.voiceGain ?? 1} max={3} onChange={v => update('voiceGain', v)}/>
    </div>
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
        <NumberField label="Rozmiar (%)" value={style.size ?? 5} min={2} max={12} onChange={v => editStyle('size', v)}/>
        <NumberField label="Obrys (%)" value={style.outline ?? 0.36} max={1} step={0.01} onChange={v => editStyle('outline', v)}/>
      </div>
    </details>
    <p className="subtle">Podłącz oś czasu Storyboardu i porty mediów. Przypisz każdy plik do sceny.</p>
    {layers.map((layer, index) => {
      const type = roles[layer.role][1]
      const candidates = sources.filter(source => source.types.includes(type))
      return <details key={index} className="reel-layer">
        <summary>Scena {layer.scene} · {roles[layer.role][0]}</summary>
        <div className="two">
          <NumberField label="Scena" value={layer.scene} min={1} max={60} step={1} onChange={scene => edit(index, {scene})}/>
          <Select label="Warstwa" options={Object.fromEntries(Object.entries(roles).map(([k, [title]]) => [k, title]))}
            value={layer.role} onChange={role => edit(index, {role, source:'', text:''})}/>
        </div>
        {layer.role === 'text' ? <label>Treść<textarea rows={2} maxLength={500}
          value={layer.text || ''} onChange={e => edit(index, {text:e.target.value})}/></label> :
          <Select label="Blok źródłowy" options={{'':'Wybierz połączony blok',
            ...(layer.source && !candidates.some(c => c.id === layer.source) ? {[layer.source]:layer.source} : {}),
            ...Object.fromEntries(candidates.map(c => [c.id,c.label]))}}
            value={layer.source || ''} onChange={source => edit(index, {source})}/>}
        <div className="two">
          <NumberField label="Początek w scenie (s)" value={layer.start ?? 0} onChange={start => edit(index, {start})}/>
          <NumberField label="Koniec w scenie (s)" value={layer.end} optional onChange={end => edit(index, {end})}/>
          {layer.role !== 'text' && layer.role !== 'image' &&
            <NumberField label="Przesunięcie w źródle (s)" value={layer.offset ?? 0} onChange={offset => edit(index, {offset})}/>}
          {type === 'audio' && <>
            <NumberField label="Głośność (×)" value={layer.gain ?? 1} max={3} onChange={gain => edit(index, {gain})}/>
            <NumberField label="Narastanie (s)" value={layer.fadeIn ?? 0} onChange={fadeIn => edit(index, {fadeIn})}/>
            <NumberField label="Zanikanie (s)" value={layer.fadeOut ?? 0} onChange={fadeOut => edit(index, {fadeOut})}/>
          </>}
        </div>
        <button type="button" className="quiet danger" onClick={() => update('placements', layers.filter((_, i) => i !== index))}>Usuń warstwę</button>
      </details>
    })}
    <button type="button" className="secondary" disabled={disabled || layers.length >= 120}
      onClick={() => update('placements', [...layers, {scene:1, role:'image', source:'', start:0}])}>Dodaj warstwę</button>
  </fieldset>
}
