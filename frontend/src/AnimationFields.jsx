import React,{useState} from 'react'
import VoiceFields from './VoiceFields.jsx'
import {styles} from './animationStudio.mjs'
import catalog from '../../backend/editorial.json'

const studioStyles={...styles,editorial:'Editorial Motion Graphics',code:'Code-Based Video'}
const pick=(label,value,items,set)=><label>{label}<select value={value} onChange={e=>set(e.target.value)}>
  {Object.entries(items).map(([id,name])=><option key={id} value={id}>{name.label||name}</option>)}</select></label>

function DesignFields({value={},change,motion}){
  const set=patch=>change({...value,...patch})
  return <>
    {pick('Styl animacji sceny',value.style||'',{'':`Jak w projekcie · ${catalog.styles[motion]}`,...catalog.styles},
      style=>set({style:style||undefined}))}
    <label>Nagłówek (górna strefa)<input maxLength={42} value={value.headline||''} onChange={e=>set({headline:e.target.value})}/></label>
    <label>Wyróżnione słowa (z narracji, przecinek)<input value={(value.highlight||[]).join(', ')}
      onChange={e=>set({highlight:e.target.value.split(',').map(w=>w.trim()).filter(Boolean).slice(0,3)})}/></label>
    {pick('Paleta',value.palette||'sunrise',catalog.palettes,palette=>set({palette}))}
    {pick('Kamera',value.camera||'push-in',catalog.cameras,camera=>set({camera}))}
    {pick('Przejście',value.transition||'crossfade',catalog.transitions,transition=>set({transition}))}
  </>
}

// Code Driven Reels: keep in step with backend/code_video.py (STYLES, Effect, ICONS, COMPONENTS).
export const codeStyles={custom:{label:'Własny (akcent i tło)'},
  'dark-red':{label:'Dark Red Creator',accent:'#ff2a2a'},minimal:{label:'Minimal Premium',accent:'#a8834a'},
  neon:{label:'Tech Neon',accent:'#00f0ff'},edu:{label:'Educational Motion',accent:'#ffd23f'},
  cinematic:{label:'Cinematic Storytelling',accent:'#ffb36b'}}
const codeKinds={auto:'Automatycznie',kinetic:'Typografia kinetyczna',reveal:'Odsłanianie tekstu',
  statistics:'Statystyki',counter:'Licznik',chart:'Wykres kolumnowy',diagram:'Diagram',motion:'Motion graphics',
  mockup:'Makieta aplikacji',svg:'Animowana ikona SVG',character:'Postać PNG z obrysem',image:'Opowieść obrazem',block:'Blok HyperFrames'}
const codeBlocks={'headline-slam':'Tytuł z uderzeniem','per-word-rise':'Słowa wznoszące się','marker-highlight':'Marker na słowie',
  'count-up':'Licznik HyperFrames','chart-story':'Wykres HyperFrames','constellation-hub':'Hub z węzłami'}
const codeEffects={spring:'Sprężyna',blur:'Rozmycie ruchu',underline:'Odręczne podkreślenie',zoom:'Dynamiczny zoom',
  parallax:'Paralaksa',shake:'Drganie kamery',glow:'Poświata',gradient:'Animowany gradient',particles:'Cząsteczki'}
const codeFonts={style:'Jak w stylu',bold:'Gruby bezszeryfowy',serif:'Szeryfowy',mono:'Monospace',hand:'Odręczny'}
const codeIcons={bolt:'Błyskawica',check:'Ptaszek',heart:'Serce',idea:'Żarówka',rocket:'Rakieta',clock:'Zegar',star:'Gwiazda',chart:'Wykres'}

const actions = {arrive:'Przylot',nectar:'Nektar',collect:'Zbieranie pyłku',flight:'Lot między kwiatami',
  transfer:'Przeniesienie pyłku',seed:'Kiełkowanie',
  explore:'Trasa',explain:'Objaśnienie',compare:'Porównanie'}

function CodeFields({value,change,text}){
  const [error,setError]=useState('')
  const [preview,setPreview]=useState(null)
  const params=value.code||{}
  const set=patch=>{setPreview(null);change({...value,style:'code',code:{...params,...patch}})}
  async function upload(file){
    if(!file)return
    try{
      const response=await fetch('/api/media',{method:'POST',headers:{'Content-Type':'application/octet-stream',
        'X-Filename':encodeURIComponent(file.name)},body:file})
      const item=await response.json()
      if(!response.ok||item.type!=='image')throw Error('Wybierz obraz PNG, JPEG lub WebP.')
      const cutout=params.kind==='character'
      if(cutout&&!['png','webp'].includes(item.format))throw Error('Postać musi być PNG lub WebP z przezroczystym tłem.')
      set({asset:item.asset,kind:cutout?'character':'image'});setError('')
    }catch(e){setError(e.message)}
  }
  async function show(){
    try{
      const response=await fetch('/api/reel/visual-preview',{method:'POST',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({text:text||params.title||'Podgląd',duration:5,illustration:{style:'code',code:params},
          visual:{renderer:'hyperframes-2',overlay:'none'}})})
      if(!response.ok)throw Error('Sprawdź parametry animacji.')
      setPreview({html:(await response.json()).html,text});setError('')
    }catch(e){setError(e.message)}
  }
  return <>
    {pick('Animacja',params.kind||'auto',codeKinds,kind=>set({kind}))}
    <label>Nagłówek<input maxLength={80} value={params.title||''} onChange={e=>set({title:e.target.value})}/></label>
    {pick('Styl',params.style||'custom',codeStyles,style=>set({style,...(codeStyles[style].accent?{accent:codeStyles[style].accent,effects:null}:{})}))}
    <label>Akcent<input type="color" value={params.accent||'#ffcb64'} onChange={e=>set({accent:e.target.value})}/></label>
    {(params.style||'custom')==='custom'&&pick('Tło',params.theme||'navy',{navy:'Granatowe',dark:'Ciemne z siatką'},theme=>set({theme}))}
    {pick('Font',params.font||'style',codeFonts,font=>set({font}))}
    <label>Intensywność animacji · {(params.intensity??1).toFixed(1)}<input type="range" min="0" max="2" step=".1"
      value={params.intensity??1} onChange={e=>set({intensity:+e.target.value})}/></label>
    <fieldset><legend>Efekty {params.effects==null&&'· jak w stylu'}</legend>
      {Object.entries(codeEffects).map(([id,name])=><label key={id}><input type="checkbox"
        checked={(params.effects||[]).includes(id)} onChange={e=>{const list=params.effects||[]
          set({effects:e.target.checked?[...list,id]:list.filter(x=>x!==id)})}}/> {name}</label>)}
      {params.effects!=null&&<button type="button" className="secondary" onClick={()=>set({effects:null})}>Efekty stylu</button>}
    </fieldset>
    {params.kind==='block'&&pick('Blok',params.block||'headline-slam',codeBlocks,block=>set({block}))}
    {(params.kind==='counter'||(params.kind==='block'&&['count-up','chart-story'].includes(params.block)))&&<>
      {params.block!=='chart-story'||params.kind!=='block'?<label>Liczba<input type="number" min="0" step="any" value={params.number||0}
      onChange={e=>set({number:+e.target.value})}/></label>:null}
      <label>Jednostka<input maxLength={6} value={params.unit||''} onChange={e=>set({unit:e.target.value})}/></label></>}
    {params.kind==='svg'&&pick('Ikona',params.icon||'bolt',codeIcons,icon=>set({icon}))}
    {['auto','image','character'].includes(params.kind||'auto')&&<label>{params.kind==='character'?'Postać · PNG z przezroczystym tłem':'Obraz'}
      <input type="file" accept={params.kind==='character'?'.png,.webp':'.png,.jpg,.jpeg,.webp'}
      onChange={e=>upload(e.target.files[0])}/></label>}
    {params.asset&&<button type="button" className="secondary" onClick={()=>set({asset:null,kind:'auto'})}>Usuń obraz</button>}
    {(['auto','diagram','mockup'].includes(params.kind||'auto')||(params.kind==='block'&&params.block==='constellation-hub'))&&<label>{params.kind==='mockup'?'Pozycje ekranu':'Etapy'} · po jednym w wierszu<textarea rows={3}
      defaultValue={(params.steps||[]).join('\n')} onBlur={e=>set({steps:e.target.value.split('\n').filter(Boolean)})}/></label>}
    {(['auto','statistics','chart'].includes(params.kind||'auto')||(params.kind==='block'&&params.block==='chart-story'))&&<label>Statystyki · etykieta i procent w wierszu
      <textarea rows={3} defaultValue={(params.bars||[]).map(b=>b.label+' '+b.value).join('\n')}
        onBlur={e=>set({bars:e.target.value.split('\n').filter(Boolean).map(row=>{
          const parts=row.trim().split(/\s+/)
          return {value:Number(parts.pop().replace('%','').replace(',','.')),label:parts.join(' ')}
        })})}/></label>}
    <button type="button" className="secondary" onClick={show}>Podgląd animacji</button>
    {preview&&preview.text===text&&<iframe sandbox="allow-scripts" title="Podgląd komponentu" width="216" height="384" srcDoc={preview.html}/>}
    {error&&<p role="alert">{error}</p>}
  </>
}

export function IllustrationFields({value,change,script=false,text}){
  if(value.style==='code')return <CodeFields value={value} change={change} text={text}/>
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

const transitions={cut:'Cięcie',crossfade:'Przenikanie',fade:'Wygaszenie',slide:'Przesunięcie',zoom:'Zbliżenie'}

// One control for the whole reel: writes the same engine, style and motion settings into every scene.
function CodeReelFields({board,change}){
  const first=board[0]||{}, code=first.illustration?.code||{}, [error,setError]=useState('')
  const all=(code,visual)=>change('board',board.map(s=>({...s,
    illustration:{...s.illustration,style:'code',code:{...(s.illustration?.code||{}),...code}},
    visual:{...s.visual,...visual}})))
  async function load(file){
    try{
      const data=JSON.parse(await file.text()), scenes=Array.isArray(data)?data:data.scenes
      if(!Array.isArray(scenes)||!scenes.length||scenes.length>12||scenes.some(s=>typeof s.text!=='string'))
        throw Error('JSON musi zawierać od 1 do 12 scen z polem text.')
      change('board',scenes.map(s=>({text:s.text,duration:5,illustration:{style:'code',code:s.illustration?.code||s.code||{}},
        visual:{renderer:s.visual?.renderer==='remotion'?'remotion':'hyperframes-2',overlay:'none',transition:s.visual?.transition||'cut'}})))
      setError('')
    }catch(e){setError(e.message)}
  }
  return <fieldset><legend>Code Driven Reels · cała rolka</legend>
    {pick('Silnik',first.visual?.renderer==='remotion'?'remotion':'hyperframes-2',
      {'hyperframes-2':'HyperFrames','remotion':'Remotion (opcjonalny)'},renderer=>all({},{renderer}))}
    {pick('Styl wszystkich scen',code.style||'custom',codeStyles,style=>all({style,effects:null,
      ...(codeStyles[style].accent?{accent:codeStyles[style].accent}:{})}))}
    {pick('Font wszystkich scen',code.font||'style',codeFonts,font=>all({font}))}
    <label>Intensywność wszystkich scen · {(code.intensity??1).toFixed(1)}<input type="range" min="0" max="2" step=".1"
      value={code.intensity??1} onChange={e=>all({intensity:+e.target.value})}/></label>
    {pick('Przejścia',first.visual?.transition||'cut',transitions,transition=>all({},{transition}))}
    <label>Import gotowego scenariusza JSON<input type="file" accept=".json" onChange={e=>e.target.files[0]&&load(e.target.files[0])}/></label>
    <p>Zmień scenę i uruchom ponownie: cache odtworzy niezmienione sceny i nagrania, a wyrenderuje tylko zmienione.</p>
    {error&&<p role="alert">{error}</p>}
  </fieldset>
}

export function StudioFields({data,change,disabled}){
  const {studio,board}=data
  const update=patch=>change('studio',{...studio,...patch})
  const editorial=studio.style==='editorial'
  const source=studio.director?'claude':studio.local?'local':'manual'
  const scene=(i,patch)=>change('board',board.map((s,j)=>i===j?{...s,...patch}:s))
  return <fieldset disabled={disabled}>
    <label>Czas filmu (s)<input type="number" min="4" max="60" value={studio.duration} disabled={editorial}
      onChange={e=>update({duration:+e.target.value})}/></label>
    <label>Styl<select value={studio.style} onChange={e=>update(e.target.value==='editorial'
      ?{style:'editorial',duration:30,motion:studio.motion||'editorial-animation',local:null}
      :{style:e.target.value,director:null})}>
      {Object.entries(studioStyles).map(([id,name])=><option key={id} value={id}>{name}</option>)}
    </select></label>
    {editorial&&pick('Styl animacji',studio.motion||'editorial-animation',catalog.styles,motion=>update({motion}))}
    {studio.style==='code'&&!studio.local&&<CodeReelFields board={board} change={change}/>}
    <label>Scenariusz<select value={source} onChange={e=>update({
      local:e.target.value==='local'?{model:'bielik',managed:true,contextLength:4096,maxTokens:1024}:null,
      director:e.target.value==='claude'?{provider:'claude',consent:false,scenes:6}:null})}>
      <option value="manual">Własny tekst</option>
      {editorial?<option value="claude">Creative Director · Claude, jedno zapytanie</option>
        :<option value="local">Lokalny planer · jedno zapytanie</option>}
    </select></label>
    {studio.director?<>
      <label>Liczba scen<input type="number" min="6" max="12" value={studio.director.scenes}
        onChange={e=>update({director:{...studio.director,scenes:+e.target.value}})}/></label>
      <label><input type="checkbox" checked={!!studio.director.consent}
        onChange={e=>update({director:{...studio.director,consent:e.target.checked}})}/> Zgadzam się na jedno
        zapytanie do Claude (zużywa limit planu; wynik trafia do cache)</label>
      <p>Plan zawiera narrację, kompozycje, warstwy, animacje, przejścia i wyróżnione słowa.</p></>:
    studio.local?<><label>Model<input value={studio.local.model} onChange={e=>update({local:{...studio.local,model:e.target.value}})}/></label>
      <label>Serwer lokalny<input value={studio.local.endpoint||'http://127.0.0.1:1234/v1'}
        onChange={e=>update({local:{...studio.local,endpoint:e.target.value,managed:false}})}/></label></>:
      <>{board.map((s,i)=><details key={i} open><summary>Scena {i+1}</summary>
        <label>Narracja<textarea rows={3} maxLength={500} value={s.text} onChange={e=>scene(i,{text:e.target.value})}/></label>
        {studio.style==='code'&&<label>Przejście do sceny<select value={s.visual?.transition||'cut'}
          onChange={e=>scene(i,{visual:{...s.visual,transition:e.target.value}})}>
          {Object.entries(transitions).map(([id,name])=><option key={id} value={id}>{name}</option>)}</select></label>}
        {studio.style==='code'?<CodeFields text={s.text} value={s.illustration||{}} change={illustration=>scene(i,{illustration})}/>:
         editorial?<DesignFields motion={studio.motion||'editorial-animation'} value={s.illustration?.design}
          change={design=>scene(i,{illustration:{...s.illustration,style:'editorial',design}})}/>:
          studio.style==='infographic'?<label>Dane · etykieta i procent w każdym wierszu
          <textarea rows={3} defaultValue={(s.visual?.bars||[]).map(b=>b.label+' '+b.value).join('\n')}
            onBlur={e=>{
              const bars=e.target.value.split('\n').filter(Boolean).map(row=>{
                const parts=row.trim().split(/\s+/)
                return {value:Number(parts.pop().replace('%','').replace(',','.')),label:parts.join(' ')}
              })
              scene(i,{visual:{...s.visual,bars}})
            }}/></label>:studio.style!=='motion'&&
          <IllustrationFields script value={s.illustration||{action:'explore'}} change={illustration=>scene(i,{illustration})}/>}
        {board.length>1&&<button className="secondary" onClick={()=>change('board',board.filter((_,j)=>i!==j))}>Usuń scenę</button>}
      </details>)}
      <button className="secondary" disabled={board.length>=12} onClick={()=>change('board',[...board,{text:'',duration:5,
        illustration:editorial?{style:'editorial',design:{}}:{action:'explore'}}])}>Dodaj scenę</button></>}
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
    <label><input type="checkbox" checked={!!value.fit} onChange={e=>change({...value,fit:e.target.checked})}/> Stała
      długość rolki (szybsze tempo, bez ucinania mowy)</label>
    <label>Siatka czasu<select value={value.fps||24} onChange={e=>change({...value,fps:+e.target.value})}>
      <option value={24}>24 FPS</option><option value={30}>30 FPS</option></select></label>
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
