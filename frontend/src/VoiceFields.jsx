import React,{useEffect,useState} from 'react'

const presetKey='studio.voicePresets.v1'
const styles={calm:'Spokojny',natural:'Naturalny',expressive:'Ekspresyjny'}

function Presets({value,change}){
  const [saved,setSaved]=useState(()=>{
    try {return JSON.parse(localStorage.getItem(presetKey)||'[]')}catch{return []}
  })
  const [name,setName]=useState('')
  const [error,setError]=useState('')
  function persist(next){
    try{localStorage.setItem(presetKey,JSON.stringify(next));setSaved(next);setError('')}
    catch{setError('Nie można zapisać ustawień głosu w przeglądarce.')}
  }
  return <>
    <label>Presety głosu<select value="" onChange={e=>{
      const preset=saved.find(item=>item.name===e.target.value)
      if(preset){change({...value,...preset.settings});setName(preset.name)}
      else if(styles[e.target.value])change({...value,style:e.target.value,pause:.25})
    }}>
      <option value="">Wybierz preset</option>
      {Object.entries(styles).map(([id,label])=><option key={id} value={id}>{label}</option>)}
      {saved.map(item=><option key={item.name} value={item.name}>{item.name}</option>)}
    </select></label>
    <label>Nazwa presetu<input maxLength={40} value={name} onChange={e=>setName(e.target.value)}/></label>
    <button type="button" className="secondary" disabled={!name.trim()||!!styles[name.trim()]} onClick={()=>{
      const {style,pause,pronunciation}=value
      persist([...saved.filter(item=>item.name!==name.trim()),{name:name.trim(),settings:{style,pause,pronunciation}}])
    }}>Zapisz preset</button>
    {saved.some(item=>item.name===name.trim())&&<button type="button" className="quiet"
      onClick={()=>persist(saved.filter(item=>item.name!==name.trim()))}>Usuń preset</button>}
    {error&&<p role="alert">{error}</p>}
  </>
}

export default function VoiceFields({language,value,change,explicit=false}) {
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
  const piperVoice=value.piperVoice==='darkman'?'Darkman':'Gosia'
  const label={local:'Lokalne API',mms:'MMS · polski',windows:'Windows',chatterbox:'Chatterbox V3 · CUDA',xtts:'XTTS v2 · CUDA',canora:'Canora Polish · CPU'}[value.provider]||
    (neural?piperVoice+' · Piper':'Windows')
  async function preview(){
    setBusy(true);setError('')
    try{
      const text=language==='pl-PL'?'Czy słyszysz, jak szumią drzewa? Jesienią liście zmieniają kolor. Gdy ubywa chlorofilu, pojawiają się żółte i pomarańczowe odcienie.':'Can you hear the trees rustling? Leaves change color in autumn. As chlorophyll fades, shades of yellow and orange appear.'
      const response=await fetch('/api/reel/voice-preview',{method:'POST',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({text,language,speech:value,audition:true})})
      if(!response.ok)throw Error((await response.json()).detail)
      setSample(URL.createObjectURL(await response.blob()))
    }catch(e){setError(e.message)}finally{setBusy(false)}
  }
  return <details><summary>Lektor · {label}</summary>
    <label>Głos<select value={value.provider} onChange={e=>update('provider',e.target.value)}>
      {!explicit&&<option value="auto">Automatycznie</option>}
      {explicit&&<option value="canora" disabled={!available.canora}>Canora Polish · CPU{available.canora?'':' · niedostępny'}</option>}
      {explicit&&<option value="xtts" disabled={!available.xtts}>XTTS v2 · polski · CUDA · niekomercyjny{available.xtts?'':' · niedostępny'}</option>}
      {explicit&&<option value="chatterbox" disabled={!available.chatterbox}>Chatterbox V3 · CUDA{available.chatterbox?'':' · niedostępny'}</option>}
      <option value="piper" disabled={!neural}>Piper · CPU{neural?'':' · niedostępny'}</option>
      <option value="mms" disabled={!available.mms||language!=='pl-PL'}>MMS Polish · CUDA / CPU · niekomercyjny{available.mms?'':' · niedostępny'}</option>
      <option value="windows" disabled={!available.windows}>Głos Windows</option>
      <option value="local">Lokalny neuronowy TTS · API zgodne z OpenAI</option>
    </select></label>
    {neural&&['auto','piper'].includes(value.provider)&&<label>Głos Piper
      <select value={value.piperVoice??'gosia'} onChange={e=>update('piperVoice',e.target.value)}>
        {(available.piperVoices??['gosia']).map(name=><option key={name} value={name}>{name==='gosia'?'Gosia':'Darkman'}</option>)}
      </select></label>}
    {value.provider==='chatterbox'&&<Presets value={value} change={next=>{setSample('');change(next)}}/>}
    {value.provider==='canora'&&<label>Głos Canora
      <select value={value.canoraVoice??'jakub'} onChange={e=>update('canoraVoice',e.target.value)}>
        <option value="jakub">Jakub</option><option value="zofia">Zofia</option></select></label>}
    {value.provider==='xtts'&&<label>Głos XTTS
      <select value={value.xttsVoice??'Claribel Dervla'} onChange={e=>update('xttsVoice',e.target.value)}>
        {(available.xttsVoices??['Claribel Dervla']).map(name=><option key={name}>{name}</option>)}
      </select></label>}
    {value.provider==='chatterbox'&&<label>Akcent
      <select value={value.accent??'default'} onChange={e=>update('accent',e.target.value)}>
        <option value="polish">Polski wzorzec · bez angielskiego akcentu</option>
        <option value="default">Domyślny wzorzec Chatterbox</option>
      </select></label>}
    {value.provider==='mms'&&<label>Urządzenie<select value={value.device??'auto'} onChange={e=>update('device',e.target.value)}>
      <option value="auto">Automatycznie · GPU lub CPU</option><option value="gpu">CUDA</option><option value="cpu">CPU</option>
    </select></label>}
    {value.provider==='local'&&<>
      <label>Port 127.0.0.1<input type="number" min="1" max="65535" value={value.port??8880}
        onChange={e=>update('port',+e.target.value)}/></label>
      <label>Model<input value={value.model??'tts-1'} onChange={e=>update('model',e.target.value)}/></label>
      <label>Głos<input value={value.speaker??'pl'} onChange={e=>update('speaker',e.target.value)}/></label>
    </>}
    {(['local','mms','chatterbox','xtts'].includes(value.provider)||(neural&&!['windows','canora'].includes(value.provider)))&&<label>Styl mowy
      <select value={value.style??'natural'} onChange={e=>update('style',e.target.value)}>
        <option value="natural">Naturalny</option><option value="calm">Spokojny</option>
        <option value="expressive">Ekspresyjny</option>
      </select></label>}
    {value.provider!=='chatterbox'&&<label>Tempo · {value.speed.toFixed(2)}×<input type="range" min=".8" max="1.25" step=".05"
      value={value.speed} onChange={e=>update('speed',+e.target.value)}/></label>}
    <label>Pauza między zdaniami · {value.pause.toFixed(2)} s<input type="range" min="0" max=".8" step=".05"
      value={value.pause} onChange={e=>update('pause',+e.target.value)}/></label>
    <div className="two"><label>Słowo<input maxLength={48} value={word} onChange={e=>setWord(e.target.value)}/></label>
      <label>Wymowa<input maxLength={80} value={spoken} onChange={e=>setSpoken(e.target.value)}/></label></div>
    <button type="button" className="secondary" disabled={!word.trim()||!spoken.trim()} onClick={()=>{
      update('pronunciation',{...value.pronunciation,[word.trim()]:spoken.trim()});setWord('');setSpoken('')
    }}>Dodaj wymowę</button>
    {Object.entries(value.pronunciation).map(([key,v])=><button type="button" className="secondary" key={key}
      onClick={()=>{const next={...value.pronunciation};delete next[key];update('pronunciation',next)}}>{key} → {v} · Usuń</button>)}
    <button type="button" className="secondary" disabled={busy} onClick={preview}>Próbka głosu · 10 s</button>
    {sample&&<audio controls src={sample}/>}
    {error&&<p role="alert">{error}</p>}
  </details>
}
