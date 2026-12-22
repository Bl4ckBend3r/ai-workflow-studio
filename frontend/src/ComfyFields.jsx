import React, {useEffect, useState} from 'react'

function useComfyStatus(api) {
  const [status, setStatus] = useState(null)
  const [busy, setBusy] = useState(false)
  const refresh = async () => {
    setBusy(true)
    try {
      setStatus(await api('/api/comfyui'))
    } catch (error) {
      setStatus({connected:false, models:[], devices:[], error:error.message})
    } finally {
      setBusy(false)
    }
  }
  useEffect(() => { refresh() }, [api])
  return {status, busy, refresh}
}

function Connection({status, busy, refresh}) {
  return <div>
    {status?.endpoint && <p><code>{status.endpoint}</code></p>}
    {status?.connected && <p>Połączono · {status.models.length} lokalnych checkpointów</p>}
    {status?.error && <p className="error-text">{status.error}</p>}
    <button type="button" className="secondary" disabled={busy} onClick={refresh}>
      {busy ? 'Sprawdzam połączenie…' : 'Sprawdź połączenie i modele'}
    </button>
  </div>
}

export function ComfyStatus({api}) {
  const connection = useComfyStatus(api)
  const gib = bytes => bytes == null ? '?' : (bytes / 2**30).toFixed(1)
  return <div className="tool-card">
    <h3>ComfyUI</h3>
    <Connection {...connection}/>
    {connection.status?.devices.map((device, i) => <p key={i}>
      {device.name} · {device.type}
      {device.totalBytes > 0 && ' · wolne '+gib(device.freeBytes)+' z '+gib(device.totalBytes)+' GiB'}
    </p>)}
    {connection.status?.models.length > 0 && <details>
      <summary>Lokalne checkpointy</summary>
      <ul>{connection.status.models.map(model => <li key={model}>{model}</li>)}</ul>
    </details>}
  </div>
}

export default function ComfyFields({api, value = {}, change, disabled}) {
  const connection = useComfyStatus(api)
  const models = connection.status?.models ?? []
  const edit = (name, next) => change({...value, [name]:next})
  const numbers = [
    ['seed','Ziarno',0,0,Number.MAX_SAFE_INTEGER,1],
    ['width','Szerokość',512,256,2048,8],
    ['height','Wysokość',512,256,2048,8],
    ['steps','Kroki',20,1,60,1],
  ]
  return <fieldset className="film" disabled={disabled}>
    <Connection {...connection}/>
    <label>Prompt
      <textarea rows={3} maxLength={4000} value={value.prompt || ''}
        placeholder="Puste pole użyje treści z portu Tekst" onChange={e => edit('prompt',e.target.value)}/>
    </label>
    <label>Negatywny prompt
      <textarea rows={2} maxLength={4000} value={value.negative || ''} onChange={e => edit('negative',e.target.value)}/>
    </label>
    <label>Model
      <select value={value.model || ''} onChange={e => edit('model',e.target.value)}>
        <option value="">Wybierz lokalny checkpoint</option>
        {value.model && !models.includes(value.model) && <option value={value.model}>{value.model}</option>}
        {models.map(model => <option key={model} value={model}>{model}</option>)}
      </select>
    </label>
    <div className="two">{numbers.map(([key,label,initial,min,max,step]) =>
      <label key={key}>{label}<input type="number" min={min} max={max} step={step} value={value[key] ?? initial}
        onChange={e => edit(key,e.target.value === '' ? undefined : e.target.valueAsNumber)}/></label>
    )}</div>
  </fieldset>
}
