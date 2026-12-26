import React,{useState} from 'react'
import VoiceFields from './VoiceFields.jsx'
import {styles} from './animationStudio.mjs'

const actions = {arrive:'Przylot',nectar:'Nektar',collect:'Zbieranie pyłku',flight:'Lot między kwiatami',
  transfer:'Przeniesienie pyłku',seed:'Kiełkowanie',
  explore:'Trasa',explain:'Objaśnienie',compare:'Porównanie'}

export function IllustrationFields({value,change,script=false}){
  const options = {action:['Akcja',actions],pose:['Poza',{fly:'Lot',hover:'Zawis',land:'Lądowanie'}],
    expression:['Mimika',{happy:'Radość',focused:'Skupienie',curious:'Ciekawość'}]}
  if(!script)options.style=['Styl',styles]
  return <>{Object.entries(options).map(([field,[label,items]])=><label key={field}>{label}
    <select value={value[field]||Object.keys(items)[0]} onChange={e=>change({...value,[field]:e.target.value})}>
      {Object.entries(items).map(([id,name])=><option key={id} value={id}>{name}</option>)}
    </select></label>)}
  <label>Słowo uruchamiające ruch<input maxLength={64} value={value.anchor||''}
    onChange={e=>change({...value,anchor:e.target.value||null})}/></label></>
}

export function StudioFields({data,change,disabled}){
  const {studio,board}=data
  const update=patch=>change('studio',{...studio,...patch})
  const scene=(i,patch)=>change('board',board.map((s,j)=>i===j?{...s,...patch}:s))
  return <fieldset disabled={disabled}>
    <label>Czas filmu (s)<input type="number" min="4" max="60" value={studio.duration}
      onChange={e=>update({duration:+e.target.value})}/></label>
    <label>Styl<select value={studio.style} onChange={e=>update({style:e.target.value})}>
      {Object.entries(styles).map(([id,name])=><option key={id} value={id}>{name}</option>)}
    </select></label>
    <label>Scenariusz<select value={studio.local?'local':'manual'} onChange={e=>update({local:e.target.value==='local'
      ?{model:'bielik',managed:true,contextLength:4096,maxTokens:1024}:null})}>
      <option value="manual">Własny tekst</option><option value="local">Lokalny planer · jedno zapytanie</option>
    </select></label>
    {studio.local?<><label>Model<input value={studio.local.model} onChange={e=>update({local:{...studio.local,model:e.target.value}})}/></label>
      <label>Serwer lokalny<input value={studio.local.endpoint||'http://127.0.0.1:1234/v1'}
        onChange={e=>update({local:{...studio.local,endpoint:e.target.value,managed:false}})}/></label></>:
      <>{board.map((s,i)=><details key={i} open><summary>Scena {i+1}</summary>
        <label>Narracja<textarea rows={3} maxLength={500} value={s.text} onChange={e=>scene(i,{text:e.target.value})}/></label>
        {studio.style==='infographic'?<label>Dane · etykieta i procent w każdym wierszu
          <textarea rows={3} defaultValue={(s.visual?.bars||[]).map(b=>b.label+' '+b.value).join('\n')}
            onBlur={e=>{
              const bars=e.target.value.split('\n').filter(Boolean).map(row=>{
                const parts=row.trim().split(/\s+/)
                return {value:Number(parts.pop()),label:parts.join(' ')}
              })
              scene(i,{visual:{...s.visual,bars}})
            }}/></label>:studio.style!=='motion'&&
          <IllustrationFields script value={s.illustration||{action:'explore'}} change={illustration=>scene(i,{illustration})}/>}
        {board.length>1&&<button className="secondary" onClick={()=>change('board',board.filter((_,j)=>i!==j))}>Usuń scenę</button>}
      </details>)}
      <button className="secondary" disabled={board.length>=12} onClick={()=>change('board',[...board,{text:'',duration:5,illustration:{action:'explore'}}])}>Dodaj scenę</button></>}
  </fieldset>
}

export function TakeFields({value,change,disabled,api}){
  const [error,setError]=useState('')
  const [cuts,setCuts]=useState((value.cuts||[]).join(', '))
  async function upload(file,reference=false){
    if(!file)return
    try{
      const item=await api('/api/media',{method:'POST',headers:{'Content-Type':'application/octet-stream',
        'X-Filename':encodeURIComponent(file.name)},body:file})
      if(item.type!=='audio')throw Error('Wybierz nagranie audio.')
      if(reference&&item.format!=='wav')throw Error('Wybierz nagranie WAV.')
      change({...value,asset:reference?null:item.asset,referenceAsset:reference?item.asset:null,referenceApproved:false})
      setError('')
    }catch(e){setError(e.message)}
  }
  return <fieldset disabled={disabled}>
    <label>Synchronizacja słów<select value={value.alignment||'whisper'}
      onChange={e=>change({...value,alignment:e.target.value})}>
      <option value="whisper">Whisper · rozpoznawanie</option>
      <option value="whisperx">WhisperX PL · dopasowanie scenariusza</option>
    </select></label>
    {value.alignment==='whisperx'&&<label>Urządzenie<select value={value.alignmentDevice||'auto'}
      onChange={e=>change({...value,alignmentDevice:e.target.value})}>
      <option value="auto">Automatycznie</option><option value="cuda">CUDA</option><option value="cpu">CPU</option>
    </select></label>}
    <label>Własne nagranie<input type="file" accept=".wav,.mp3,.ogg,.m4a,.flac" onChange={e=>upload(e.target.files[0])}/></label>
    {value.asset?<><audio controls src={'/api/media/'+value.asset}/>
      <label>Cięcia między scenami (s, oddziel przecinkiem)<input value={cuts} onChange={e=>{
        const text=e.target.value
        setCuts(text)
        change({...value,cuts:text.split(',').filter(x=>x.trim()).map(Number)})
      }}/></label>
      <button className="secondary" onClick={()=>change({...value,asset:null,cuts:[]})}>Wybierz syntezę mowy</button></>:
      <VoiceFields explicit language="pl-PL" value={value.speech} change={speech=>change({...value,speech,
        ...(speech.provider==='chatterbox'?{}:{referenceAsset:null,referenceApproved:false})})}/>}
    {!value.asset&&value.speech.provider==='chatterbox'&&<>
      <label>Głos referencyjny · WAV, 3–30 s<input type="file" accept=".wav" onChange={e=>upload(e.target.files[0],true)}/></label>
      {value.referenceAsset&&<>
        <audio controls src={'/api/media/'+value.referenceAsset}/>
        <label><input type="checkbox" checked={!!value.referenceApproved}
          onChange={e=>change({...value,referenceApproved:e.target.checked})}/> Mam zgodę na użycie tego głosu</label>
        <button className="secondary" onClick={()=>change({...value,referenceAsset:null,referenceApproved:false})}>Usuń wzorzec</button>
        <p>Odsłuch wzorca po uruchomieniu workflow.</p>
      </>}
    </>}
    {error&&<p role="alert">{error}</p>}
  </fieldset>
}
