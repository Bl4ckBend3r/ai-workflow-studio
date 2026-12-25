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
  return <details><summary>Lektor · {value.provider==='local'?'Lokalne API':neural&&value.provider!=='windows'?'Gosia · Piper':'Windows'}</summary>
    <label>Głos<select value={value.provider} onChange={e=>update('provider',e.target.value)}>
      <option value="auto">Automatycznie</option>
      <option value="piper" disabled={!neural}>Gosia · polski głos neuronowy{neural?'':' · niedostępny'}</option>
      <option value="windows" disabled={!available.windows}>Głos Windows</option>
      <option value="local">Lokalny neuronowy TTS · API zgodne z OpenAI</option>
    </select></label>
    {value.provider==='local'&&<>
      <label>Port 127.0.0.1<input type="number" min="1" max="65535" value={value.port??8880}
        onChange={e=>update('port',+e.target.value)}/></label>
      <label>Model<input value={value.model??'tts-1'} onChange={e=>update('model',e.target.value)}/></label>
      <label>Głos<input value={value.speaker??'pl'} onChange={e=>update('speaker',e.target.value)}/></label>
    </>}
    {(value.provider==='local'||(neural&&value.provider!=='windows'))&&<label>Styl mowy
      <select value={value.style??'natural'} onChange={e=>update('style',e.target.value)}>
        <option value="natural">Naturalny</option><option value="calm">Spokojny</option>
        <option value="expressive">Ekspresyjny</option>
      </select></label>}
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
