import React, {useEffect, useState} from 'react'

export function useComfyStatus(api, route = '/api/comfyui') {
  const [status, setStatus] = useState(null)
  const [busy, setBusy] = useState(false)
  const refresh = async () => {
    setBusy(true)
    try {
      setStatus(await api(route))
    } catch (error) {
      setStatus({connected:false, models:[], devices:[], error:error.message})
    } finally {
      setBusy(false)
    }
  }
  useEffect(() => { refresh() }, [api, route])
  return {status, busy, refresh}
}

export function Connection({status, busy, refresh}) {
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
