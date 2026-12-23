import React, {useState} from 'react'

const phases = {
  pending:'Oczekuje', starting:'Sprawdzanie modelu', cache_wait:'Oczekiwanie na cache',
  gpu_wait:'Oczekiwanie na GPU', queued:'W kolejce', running:'Generowanie',
  download:'Pobieranie obrazu', cached:'Z cache', generated:'Wygenerowano',
  preserved:'Zachowano', failed:'Błąd', cancel_accepted:'Anulowano',
  cancel_legacy:'Zadanie może jeszcze działać w ComfyUI', cancel_unconfirmed:'Anulowanie niepotwierdzone',
  checking_vram:'Sprawdzanie VRAM', releasing_vram:'Zwalnianie wag modelu',
  motion_starting:'Przygotowanie klipu', motion_generated:'Klip gotowy',
  motion_cached:'Klip z cache', motion_fallback:'Użyto animacji proceduralnej',
}

export default function SceneProgress({step, regenerate, disabled, Files}) {
  const [selected, setSelected] = useState([])
  const scenes = Object.values(step?.scenes || {}).sort((a,b)=>a.index-b.index)
  if (!scenes.length) return null
  const selectable = step.state==='done' && !!regenerate
  const finished = scenes.filter(scene => scene.artifact).length
  return <section className="board">
    <p>{finished} / {scenes.length} scen z mediami</p>
    {scenes.map(scene => <fieldset key={scene.id}>
      <strong>{scene.index}. {scene.id}</strong>
      <p className="subtle">{step.state==='cancelled' && !scene.artifact && !scene.phase.startsWith('cancel_')
        ? 'Anulowano' : phases[scene.phase] || (scene.phase.startsWith('motion_')
          ? 'Klip · '+(phases[scene.phase.slice(7)] || 'Przetwarzanie') : scene.phase)}
        {scene.queue != null && ` · pozycja ${scene.queue}`}</p>
      {scene.error && <p className="error-text">{scene.error}</p>}
      {scene.artifact && <Files files={[scene.artifact]}/>}
      {scene.motion && <Files files={[scene.motion]}/>}
      {selectable && !scene.manual && <label><input type="checkbox" disabled={disabled}
        checked={selected.includes(scene.id)} onChange={event => setSelected(ids =>
          event.target.checked ? [...ids,scene.id] : ids.filter(id=>id!==scene.id))}/> Wygeneruj ponownie</label>}
    </fieldset>)}
    {selectable && scenes.some(scene=>!scene.manual) && <button type="button" className="secondary"
      disabled={disabled || !selected.length} onClick={()=>regenerate(selected)}>Generuj wybrane sceny</button>}
  </section>
}
