import React, {useId} from 'react'
import {Connection,useComfyStatus} from './ComfyStatus.jsx'

const presence = {installed:'zainstalowany', missing:'brak pliku', unverified:'niezweryfikowany'}

export default function VideoFields({api, value = {}, change, disabled, textMode = false, storyboardInput = false, sceneIds = []}) {
  const connection = useComfyStatus(api,'/api/model-manager')
  const info = connection.status
  const sceneListId = useId()
  const task = textMode ? 'text_to_video' : 'image_to_video'
  const models = (info?.registry || []).filter(model => model.videoTasks?.includes(task))
  const model = models.find(row => row.videoTemplate===value.model)
  const preset = value.preset || 'low'
  const defaults = info?.videoPresets?.[preset] || {}
  const ltx = value.model==='ltxv-2b'
  const edit = (key,next) => change({...value,[key]:next})
  const numbers = [
    ['seed','Ziarno',0,Number.MAX_SAFE_INTEGER,1,0],
    ['duration','Czas (s)',1,5,0.1,storyboardInput?'Czas sceny':defaults.duration],
    ['fps','FPS',8,30,1,defaults.fps],
    ['width','Szerokość',256,1024,32,defaults.width],
    ['height','Wysokość',256,1024,32,defaults.height],
    ['steps','Kroki',1,40,1,ltx?30:20],
    ['cfg','CFG',1,12,0.1,ltx?3:5],
    ...(ltx&&!textMode?[['strength','Siła obrazu',0,1,0.05,0.15]]:[]),
  ]
  return <fieldset className="film" disabled={disabled}>
    <Connection {...connection}/>
    <p className="subtle">{textMode?'Wpisz prompt albo podłącz tekst lub storyboard JSON.':'Podłącz jeden obraz.'}
      {' '}Port Wideo przekazuje MP4 do Produkcji rolki.</p>
    <label>Model
      <select value={value.model || ''} onChange={event=>change({...value,model:event.target.value||null,cfg:null,steps:null,strength:null})}>
        <option value="">Wybierz szablon i lokalny model</option>
        {value.model && !model && <option value={value.model}>{value.model}</option>}
        {models.map(row => <option key={row.videoTemplate} value={row.videoTemplate}>
          {row.name} · {presence[row.presence]}
        </option>)}
      </select>
    </label>
    {model && <details>
      <summary>Wymagane pliki · profil oszczędny ok. {model.estimateGiB} GiB</summary>
      <ul>{[model,...model.dependencies].map(file => <li key={file.filename}>{file.filename} · {presence[file.presence]}</li>)}</ul>
      <a className="inline-link" href={model.workflowUrl} target="_blank" rel="noreferrer">Instrukcja ComfyUI</a>
    </details>}
    {info?.freeVramBytes!=null && <p className="subtle">Wolny VRAM ComfyUI · {(info.freeVramBytes/2**30).toFixed(1)} GiB</p>}
    <label>Preset
      <select value={preset} onChange={event=>change({...value,preset:event.target.value,width:null,height:null,fps:null,duration:null})}>
        <option value="low">Oszczędny VRAM</option>
        <option value="standard">Standardowy</option>
      </select>
    </label>
    {textMode && (storyboardInput || value.sceneId) && <label>ID sceny
      <input maxLength={80} list={sceneListId} value={value.sceneId || ''}
        placeholder="Opcjonalne dla jednej sceny" onChange={event=>edit('sceneId',event.target.value || null)}/>
      <datalist id={sceneListId}>{sceneIds.map(id=><option key={id} value={id}/>)}</datalist>
    </label>}
    <label>{textMode?'Prompt wideo':'Prompt ruchu'}<textarea rows={3} maxLength={4000} value={value.prompt || ''}
      placeholder={textMode?'Puste pole użyje promptu sceny lub tekstu wejściowego':undefined}
      onChange={event=>edit('prompt',event.target.value)}/></label>
    <label>Negatywny prompt<textarea rows={2} maxLength={4000} value={value.negative || ''}
      onChange={event=>edit('negative',event.target.value)}/></label>
    <div className="two">{numbers.map(([key,label,min,max,step,fallback])=>
      <label key={key}>{label}<input type="number" min={min} max={max} step={step} value={value[key] ?? ''}
        placeholder={fallback == null ? '' : String(fallback)}
        onChange={event=>edit(key,event.target.value===''?undefined:event.target.valueAsNumber)}/></label>
    )}</div>
    <p className="subtle">Czas jest zaokrąglany do liczby klatek obsługiwanej przez model. Puste pola używają ustawień domyślnych.</p>
  </fieldset>
}
