import React from 'react'
import {Connection,useComfyStatus} from './ComfyStatus.jsx'

export default function ComfyFields({api, value = {}, change, disabled, sceneMode = false}) {
  const connection = useComfyStatus(api)
  const models = connection.status?.models ?? []
  const options = connection.status?.checkpointOptions ?? models.map(value => ({value}))
  const choice = options.find(option => option.value === value.model)
  const samplers = connection.status?.samplers ?? []
  const selectedSampler = value.sampler || 'euler'
  const edit = (name, next) => change({...value, [name]:next})
  const numbers = [
    ['seed',sceneMode?'Ziarno bazowe':'Ziarno',0,0,Number.MAX_SAFE_INTEGER,1],
    ['width','Szerokość',512,256,2048,8],
    ['height','Wysokość',512,256,2048,8],
    ['steps','Kroki',20,1,60,1],
    ['cfg','CFG',7,0,100,0.01],
  ]
  return <fieldset className="film" disabled={disabled}>
    <Connection {...connection}/>
    {!sceneMode && <label>Prompt
      <textarea rows={3} maxLength={4000} value={value.prompt || ''}
        placeholder="Puste pole użyje treści z portu Tekst" onChange={e => edit('prompt',e.target.value)}/>
    </label>}
    <label>Negatywny prompt
      <textarea rows={2} maxLength={4000} value={value.negative || ''} onChange={e => edit('negative',e.target.value)}/>
    </label>
    <label>Model
      <select value={value.model || ''} onChange={e => edit('model',e.target.value)}>
        <option value="">Wybierz lokalny checkpoint</option>
        {value.model && !models.includes(value.model) && <option value={value.model}>{value.model}</option>}
        {options.map(option => <option key={option.value} value={option.value}>
          {option.value}{option.recommended && ' · polecany'}{option.compatibility==='unverified' && ' · zgodność niezweryfikowana'}
          {option.compatibility==='incompatible' && ' · poza obsługą Text-to-Image'}
        </option>)}
      </select>
    </label>
    {choice?.profile && choice.compatibility==='compatible' &&
      <button type="button" className="secondary" onClick={()=>change({...value,...choice.profile})}>
        Użyj profilu modelu
      </button>}
    <label>Sampler
      <select value={selectedSampler} onChange={e => edit('sampler',e.target.value)}>
        {[...new Set([selectedSampler,'euler',...samplers])].map(sampler =>
          <option key={sampler} value={sampler}>{sampler}</option>)}
      </select>
    </label>
    {connection.status?.connected && !samplers.length &&
      <p className="subtle">Serwer nie udostępnia listy samplerów. Domyślny sampler to Euler.</p>}
    <div className="two">{numbers.map(([key,label,initial,min,max,step]) =>
      <label key={key}>{label}<input type="number" min={min} max={max} step={step} value={value[key] ?? initial}
        onChange={e => edit(key,e.target.value === '' ? undefined : e.target.valueAsNumber)}/></label>
    )}</div>
  </fieldset>
}
