import React,{useEffect,useState} from 'react'

export default function VoiceFields({language,value,change}) {
  const [available,setAvailable]=useState({})
  const [sample,setSample]=useState('')
  const [error,setError]=useState('')
  const [busy,setBusy]=useState(false)
  const [word,setWord]=useState('')
  const [spoken,setSpoken]=useState('')
  useEffect(()=>{
    fetch('/api/reel/voices').then(r=>r.json()).then(setAvailable).catch(()=>setError('Brak informacji o głosach.'))
  },[])
  useEffect(()=>()=>{if(sample)URL.revokeObjectURL(sample)},[sample])
  const update=(key,v)=>{setSample('');change({...value,[key]:v})}
  const neural=available.piper&&language==='pl-PL'
  async function preview(){
    setBusy(true);setError('')
    try{
      const text=language==='pl-PL'?'Dlaczego liście jesienią zmieniają kolor? Chlorofil zanika.':'Why do leaves change color in autumn?'
      const response=await fetch('/api/reel/voice-preview',{method:'POST',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({text,language,speech:value})})
      if(!response.ok)throw Error((await response.json()).detail)
      setSample(URL.createObjectURL(await response.blob()))
    }catch(e){setError(e.message)}finally{setBusy(false)}
  }
  return <details><summary>Lektor · {neural&&value.provider!=='windows'?'Gosia · Piper':'Windows'}</summary>
    <label>Głos<select value={value.provider} onChange={e=>update('provider',e.target.value)}>
      <option value="auto">Automatycznie</option>
      <option value="piper" disabled={!neural}>Gosia · polski głos neuronowy{neural?'':' · niedostępny'}</option>
      <option value="windows" disabled={!available.windows}>Głos Windows</option>
    </select></label>
    <label>Tempo · {value.speed.toFixed(2)}×<input type="range" min=".8" max="1.25" step=".05"
      value={value.speed} onChange={e=>update('speed',+e.target.value)}/></label>
    <label>Pauza między zdaniami · {value.pause.toFixed(2)} s<input type="range" min="0" max=".8" step=".05"
      value={value.pause} onChange={e=>update('pause',+e.target.value)}/></label>
    <div className="two"><label>Słowo<input maxLength={48} value={word} onChange={e=>setWord(e.target.value)}/></label>
      <label>Wymowa<input maxLength={80} value={spoken} onChange={e=>setSpoken(e.target.value)}/></label></div>
    <button type="button" className="secondary" disabled={!word.trim()||!spoken.trim()} onClick={()=>{
      update('pronunciation',{...value.pronunciation,[word.trim()]:spoken.trim()});setWord('');setSpoken('')
    }}>Dodaj wymowę</button>
    {Object.entries(value.pronunciation).map(([key,v])=><button type="button" className="secondary" key={key}
      onClick={()=>{const next={...value.pronunciation};delete next[key];update('pronunciation',next)}}>{key} → {v} · Usuń</button>)}
    <button type="button" className="secondary" disabled={busy} onClick={preview}>Próbka głosu</button>
    {sample&&<audio controls src={sample}/>}
    {error&&<p role="alert">{error}</p>}
  </details>
}
