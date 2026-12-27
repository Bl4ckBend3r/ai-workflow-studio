import IntegrationCard from './IntegrationCard.jsx';
import {productionScenes,reelWorkflow,productionModes} from './smartReel.mjs';
import {animationStudio} from './animationStudio.mjs'
import {editorialReel} from './editorialReel.mjs'
import {codeReel,codeDrivenReel} from './codeReel.mjs'
import {StudioFields,TakeFields} from './AnimationFields.jsx'
import VoiceFields from './VoiceFields.jsx';
import {integrationStatus} from './integrationStatus.mjs';
import React,{useEffect,useMemo,useRef,useState,useCallback} from 'react';
import {createRoot} from 'react-dom/client';
import {ReactFlow,ReactFlowProvider,Background,Controls,MiniMap,Handle,Position,useNodesState,useEdgesState,useUpdateNodeInternals,addEdge,MarkerType} from '@xyflow/react';
import {Workflow,Plus,FileText,Sparkles,ShieldCheck,Film,Flag,Save,Play,Eye,Settings2,Download,Upload,FolderOpen,CheckCircle2,AlertCircle,LoaderCircle,ChevronDown,Trash2,ArrowRight,Monitor,Link2,PanelRightClose,ExternalLink,Image,ListVideo} from 'lucide-react';
import '@xyflow/react/dist/style.css';
import './styles.css';
import portSpec from '../../backend/ports.json';
import {portRules} from './ports.js';

import {ComfyStatus} from './ComfyStatus.jsx';
import Resources, {BudgetFields,Usage} from './Resources.jsx'
import ComfyFields from './ComfyFields.jsx';
import ModelsPanel from './ModelsPanel.jsx';
import SceneProgress from './SceneProgress.jsx';
import VideoFields from './ImageVideoFields.jsx';
import {suggestTimes} from './speechHints.mjs'


const SceneVisualFields=React.lazy(()=>import('./SceneVisualFields.jsx'));
const ReelFields=React.lazy(()=>import('./ReelFields.jsx'));
const ports=portRules(portSpec);
const portInfo=t=>portSpec.types[t]||{label:'Dowolny',color:'#8793aa'};

const kinds={
 voice:{title:'Lektor',description:'Odsłuch i akceptacja narracji',icon:Play,color:'#75dfc7'},
 text_to_image:{title:'Text-to-Image',description:'Lokalny obraz · ComfyUI',icon:Image,color:'#f9a965'},
 image_to_video:{title:'Image-to-Video',description:'Lokalny klip · ComfyUI',icon:Film,color:'#77efbc'},
 text_to_video:{title:'Text-to-Video',description:'Klip z promptu · ComfyUI',icon:Film,color:'#77efbc'},
 scene_generator:{title:'Generator scen',description:'Obrazy storyboardu · ComfyUI',icon:Sparkles,color:'#f9a965'},
 reel:{title:'Produkcja rolki',description:'Oś czasu · HyperFrames 0.3',icon:Film,color:'#ecb8ff'},
 movie:{title:'Generowanie wideo',description:'Szablony HyperFrames',icon:Film,color:'#77efbc'},
 file:{title:'Plik wejściowy',description:'Tekst UTF-8',icon:Upload,color:'#67c6eb'},
 media:{title:'Import mediów',description:'Obraz, nagranie, audio lub napisy',icon:Image,color:'#ff8f4d'},
 storyboard:{title:'Storyboard',description:'Lista scen z czasem trwania',icon:ListVideo,color:'#35d0e6'},
 image:{title:'Generowanie obrazów',description:'Plansza PNG · FFmpeg',icon:Film,color:'#f9a965'},
 audio:{title:'Generowanie dźwięku',description:'Melodia WAV · 4 s',icon:Play,color:'#75dfc7'},
 edit:{title:'Montaż',description:'Teksty lub 2–8 klipów',icon:Link2,color:'#addd87'},
 condition:{title:'Warunek',description:'Tekst zawiera frazę',icon:ChevronDown,color:'#eec26b'},
 transcribe:{title:'Transkrypcja',description:'Whisper · PL',icon:FileText,color:'#76bbee'},
 export:{title:'Eksport',description:'Dokument HTML lub TXT',icon:Download,color:'#a391ff'},
 brief:{title:'Dane wejściowe',description:'Brief i kontekst',icon:FileText,color:'#63a3ff'},agent:{title:'Generowanie tekstu',description:'Plan i scenariusz',icon:Sparkles,color:'#b58aff'},approval:{title:'Akceptacja',description:'Decyzja użytkownika',icon:ShieldCheck,color:'#eec26b'},video:{title:'Renderowanie',description:'Lokalny render FFmpeg',icon:Film,color:'#64d2c3'},output:{title:'Zapis rezultatu',description:'Wyniki workflow',icon:Flag,color:'#9bbfef'}};
const initial=[{id:'brief',position:{x:50,y:80},data:{kind:'brief',label:'Brief projektu',text:'15-sekundowa rolka edukacyjna o sztucznej inteligencji'}},{id:'agent',position:{x:355,y:80},data:{kind:'agent',label:'Scenariusz i storyboard',provider:'manual',text:'Przygotuj krótki storyboard i plan animacji.'}},{id:'approval',position:{x:660,y:80},data:{kind:'approval',label:'Akceptacja storyboardu'}},{id:'video',position:{x:355,y:300},data:{kind:'video',label:'Animacja tytułu',text:'Sztuczna inteligencja',animation:'slide',format:'9:16',duration:5}},{id:'output',position:{x:660,y:300},data:{kind:'output',label:'Eksport i kontrola'}}].map(n=>({...n,type:'studio'}));
const edge=(a,b,sourceHandle=null,targetHandle=null)=>({id:[a,b,sourceHandle,targetHandle].filter(Boolean).join('-'),source:a,target:b,sourceHandle,targetHandle,type:'smoothstep',markerEnd:{type:MarkerType.ArrowClosed,color:'#60718e'},style:{stroke:'#60718e',strokeWidth:1.6}});
const initialEdges=[edge('brief','agent'),edge('agent','approval'),edge('approval','video'),edge('video','output')];
const statusLabels={cancelled:'Anulowano',queued:'W kolejce',running:'Uruchomiony',waiting:'Czeka na akceptację',done:'Zakończony',failed:'Błąd',rejected:'Odrzucony'};
const stepLabels={rejected:'Odrzucono',cancelled:'Anulowano',skipped:'Pominięto',running:'W trakcie',waiting:'Oczekuje',done:'Gotowe',failed:'Błąd'};
async function api(url,options={}){const r=await fetch(url,{...options,headers:{'Content-Type':'application/json',...options.headers}});if(!r.ok){const j=await r.json().catch(()=>({detail:r.statusText}));throw Error(typeof j.detail==='string'?j.detail:JSON.stringify(j.detail));}return r.json();}
function Ports({data}){
 const ins=ports.inputs(data),outs=ports.outputs(data)
 const port=(t,side)=>{
  const info=portInfo(t==='any'?data.flow:t),title=(side==='in'?'Wejście · ':'Wyjście · ')+(t==='any'?'dowolny typ':info.label)
  return <><Handle id={t} type={side==='in'?'target':'source'} position={side==='in'?Position.Left:Position.Right} className={'port port-'+side} style={{background:info.color}} title={title} aria-label={title}/><span style={{color:info.color}}>{t==='any'?'Dowolny':info.label}</span></>
 }
 return <div className="ports">{Array.from({length:Math.max(ins.length,outs.length)},(_,i)=><div className="port-row" key={i}><div>{ins[i]&&port(ins[i],'in')}</div><div>{outs[i]&&port(outs[i],'out')}</div></div>)}</div>
}
function NodeView({id,data,selected}){const refreshPorts=useUpdateNodeInternals(),shown=useRef(data.assetType);useEffect(()=>{if(shown.current!==data.assetType){shown.current=data.assetType;refreshPorts(id)}},[id,data.assetType]);const info=kinds[data.kind]||kinds.brief;const Icon=info.icon;return <div className={`node-card ${selected?'selected':''}`} style={{'--node-color':info.color}}><div className="node-top"><div className="node-icon"><Icon size={18}/></div><div><div className="node-kind">{info.title}</div><strong>{data.label||info.title}</strong></div><span className={`status-dot ${data.status||''}`}/></div><div className="node-desc">{data.kind==='agent'?`Provider: ${data.provider||'manual'}`:data.kind==='video'?`${data.format||'9:16'} · ${data.duration||5}s · ${data.animation||'slide'}`:data.kind==='media'?data.assetName||'Wybierz plik w ustawieniach':data.kind==='storyboard'&&data.board?.length?`${data.board.length} scen · ${boardTime(data.board)} s`:info.description}</div><Ports data={data}/>{data.status&&<div className="node-result">{stepLabels[data.status]||data.status}</div>}</div>}
const nodeTypes={studio:NodeView};
const normalize=(wf)=>({nodes:wf.nodes.map(n=>({...n,type:'studio',data:{...n.data}})),edges:wf.edges.map(e=>{const [s,t]=ports.resolve(wf.nodes,e)||[e.sourceHandle,e.targetHandle];return {...edge(e.source,e.target,s,t),...(e.id?{id:e.id}:{})}})});
const boardTime=board=>Math.round(board.reduce((sum,x)=>sum+(+x.duration||0),0)*10)/10
function Board({board,disabled,change,sources}){
 const set=(i,key,value)=>change(board.map((x,j)=>j===i?{...x,[key]:value}:x))
 return <div className="board"><p className="subtle">{board.length?`${board.length} scen · ${boardTime(board)} s łącznie`:'Bez własnych scen blok podzieli tekst wejściowy: jedna linia to jedna scena. Czas podasz po znaku |, np. „Wstęp | 3”. Bez niego czas wynika z długości tekstu.'}</p>
 {board.map((x,i)=><fieldset key={i} disabled={disabled}><label>Scena {i+1}<textarea rows={2} maxLength={500} value={x.text} onChange={e=>set(i,'text',e.target.value)}/></label>
 <details><summary>Obraz lub klip sceny</summary>
 <label>Tryb produkcji<select value={x.productionMode||''} onChange={e=>set(i,'productionMode',e.target.value||null)}>
  <option value="">Dotychczasowy</option>{Object.entries(productionModes).map(([v,label])=><option key={v} value={v}>{label}</option>)}
 </select></label>
 <label>ID sceny<input maxLength={80} placeholder={`scene-${String(i+1).padStart(2,'0')}`}
  value={x.id||''} onChange={e=>set(i,'id',e.target.value||null)}/></label>
 <label>Przypisane media<select value={x.mediaSource||''} onChange={e=>set(i,'mediaSource',e.target.value||null)}>
  <option value="">Generuj z promptu</option>
  {x.mediaSource && !sources.some(n=>n.id===x.mediaSource)&&<option value={x.mediaSource}>{x.mediaSource}</option>}
  {sources.map(n=><option key={n.id} value={n.id}>{n.data.label||n.id}</option>)}
 </select></label>
 {!x.mediaSource&&<label>Prompt wizualny<textarea rows={2} maxLength={3000} value={x.visualPrompt||''}
  onChange={e=>set(i,'visualPrompt',e.target.value)}/></label>}
 {!x.mediaSource&&<label>Prompt ruchu · Smart Reel<textarea rows={2} maxLength={1500} value={x.motionPrompt||''}
  onChange={e=>set(i,'motionPrompt',e.target.value)}/></label>}
 </details>
 <React.Suspense fallback={null}><SceneVisualFields scene={x} api={api} change={visual=>set(i,'visual',visual)}/></React.Suspense>
 <div className="board-row"><label>Sekundy<input type="number" min="0.5" max="60" step="0.1" value={x.duration} onChange={e=>set(i,'duration',e.target.value===''?'':+e.target.value)}/></label>
 <button type="button" className="quiet danger" title={'Usuń scenę '+(i+1)} onClick={()=>change(board.filter((_,j)=>j!==i))}><Trash2 size={15}/></button></div></fieldset>)}
 <button type="button" className="secondary" disabled={disabled||board.length>=60} onClick={()=>change([...board,{text:'',duration:3}])}><Plus size={15}/> Dodaj scenę</button></div>
}
function Preview({file,text}){
 return file.type==='video'?<video controls preload="metadata" src={file.url}/>:file.type==='image'?<img alt={file.filename} src={file.url}/>:file.type==='audio'?<audio controls preload="metadata" src={file.url}/>:file.format==='txt'?(text!==undefined&&<pre>{text}</pre>):<iframe title={'Podgląd '+file.filename} sandbox="" src={file.url}/>
}
// Runs stored by earlier versions have one file and no artifact list.
const ownFiles=(id,f)=>!f?.url?[]:f.artifacts?f.artifacts.filter(a=>a.node===id):[{id:'main',url:f.url,filename:f.filename,format:f.filename.split('.').pop(),size:f.size,created:f.created,metadata:f.metadata,type:{mp4:'video',png:'image',wav:'audio'}[f.filename.split('.').pop()]||'text'}]
function Files({files}){
 return files.map(a=><div key={a.id+a.url} className="artifact"><span className="type-chip" style={{color:portInfo(a.type).color}}>{portInfo(a.type).label}</span>{['video','image','audio'].includes(a.type)&&<Preview file={a}/>}<a className="inline-link" href={a.url} download={a.filename}>Pobierz {a.format.toUpperCase()} <Download size={14}/></a></div>)
}
const preset={engine:'hyperframes',animation:'Typografia',style:'Noc',scenes:3,duration:9,format:'16:9',resolution:720,fps:24,transition:'Cięcie',subtitles:true,music:false,effects:false,text:'Pierwsze światło\nWschód słońca\nPoczątek dnia'}
function FilmFields({data,change,disabled}){
 const options={animation:['Animacja','Typografia','Motion Graphics','2D','Infografika','Parallax 2.5D','Izometria'],style:['Styl','Noc','Świt'],format:['Proporcje','16:9','9:16','1:1'],resolution:['Rozdzielczość',720,1080],fps:['FPS',24,30,60],transition:['Przejście','Cięcie','Przenikanie']}
 return <fieldset disabled={disabled} className="film">
 <div className="two">{Object.entries(options).map(([k,[label,...values]])=><label key={k}>{label}<select value={data[k]} onChange={e=>change(k,typeof values[0]==='number'?+e.target.value:e.target.value)}>{values.map(v=><option key={v}>{v}</option>)}</select></label>)}
 {['scenes','duration'].map((k,i)=><label key={k}>{i?'Sekundy':'Liczba scen'}<input type="number" min="1" max={i?60:12} value={data[k]} onChange={e=>change(k,+e.target.value)}/></label>)}</div>
 <label>Sceny · jedna linia na scenę, do 90 znaków<textarea rows={5} value={data.text} onChange={e=>change('text',e.target.value)}/></label>
 {Object.entries({subtitles:'Tekst na ekranie (w typografii zawsze)',music:'Muzyka syntetyczna',effects:'Sygnał zmiany sceny'}).map(([k,v])=><label key={k}><input type="checkbox" checked={data[k]} onChange={e=>change(k,e.target.checked)}/> {v}</label>)}
 <label>Lektor systemowy Windows<select value={data.voice||'none'} onChange={e=>change('voice',e.target.value)}>
 <option value="none">Bez lektora</option><option value="pl-PL">Polski · zainstalowany głos</option>
 <option value="en-US">Angielski · zainstalowany głos</option></select></label>
 </fieldset>
}
function Wizard({load,tools,active}){
 const [budget,setBudget]=useState({maxRequests:1,maxTokens:4096})
 const resourceId=useRef(crypto.randomUUID())
 const [data,set]=useState({...preset,format:'9:16',duration:30,scenes:6,voice:'pl-PL',productionMode:'hybrid',shots:{},
   speech:{provider:'auto',speed:1,pause:.25,pronunciation:{}}}),[topic,title]=useState('')
 const [production,setProduction]=useState('fast'),[provider,pick]=useState('local')
 const [audio,setAudio]=useState({})
 const [style,setStyle]=useState('Filmowy, naturalne światło')
 const [draft,setDraft]=useState(null)
 const [renderer,setRenderer]=useState('auto')
 const [local,setLocal]=useState({endpoint:'http://127.0.0.1:8080/v1',model:'bielik',contextLength:4096,maxTokens:1500,releaseComfy:true,managed:true})
 const [models,setModels]=useState(['bielik'])
 const shot=(index,changes)=>set(old=>({...old,shots:{...old.shots,[index]:{...old.shots[index],...changes}}}))
 async function importShot(index,file,key='file'){
  if(!file)return
  setPlanning(true);setError('')
  try{
   const item=await api('/api/media',{method:'POST',headers:{'Content-Type':'application/octet-stream','X-Filename':encodeURIComponent(file.name)},body:file})
   if(!['image','video'].includes(item.type))throw Error('Wybierz obraz lub nagranie.')
   shot(index,{[key]:item})
  }catch(error){setError(error.message)}finally{setPlanning(false)}
 }
 const missingFootage=Array.from({length:Math.min(12,data.scenes)},(_,i)=>i).some(i=>
  (data.shots[i]?.mode||data.productionMode)==='documentary'&&data.shots[i]?.file?.type!=='video')
 async function addAudio(role,file){
  if(!file)return
  setPlanning(true);setError('')
  try{
   const item=await api('/api/media',{method:'POST',headers:{'Content-Type':'application/octet-stream','X-Filename':encodeURIComponent(file.name)},body:file})
   if(item.type!=='audio')throw new Error('Wybierz plik audio.')
   setAudio(old=>({...old,[role]:item}))
  }catch(error){setError(error.message)}finally{setPlanning(false)}
 }
 const configure=(key,value)=>setLocal(old=>({...old,[key]:value}))
 async function discover(){
  setPlanning(true);setError('');setModels([]);configure('model','')
  try{
   const result=await api('/api/reel/local-models',{method:'POST',body:JSON.stringify({endpoint:local.endpoint})})
   setModels(result.models)
   if(!result.models.length)setError('Serwer nie udostępnia modeli.')
  }catch(error){setError(error.message)}finally{setPlanning(false)}
 }
 const [planning,setPlanning]=useState(false),[error,setError]=useState('')
 const missing=['hyperframes','node','ffmpeg','ffprobe'].filter(k=>!tools.some(t=>t.name===k&&t.installed))
 const validSetup=topic.trim()&&Number.isInteger(data.scenes)&&data.scenes>=1&&data.scenes<=12&&Number.isInteger(data.duration)&&data.duration>=data.scenes&&data.duration<=60
 const valid=validSetup&&data.text.trim().split('\n').length===data.scenes&&data.text.trim().split('\n').every(l=>l.trim()&&l.length<=90)
 function open(e){
  e.preventDefault()
  const nodes=[{kind:'brief',label:'Temat filmu',text:topic},{kind:'approval',label:'Akceptacja scen'},{kind:'video',label:'Render HyperFrames',...data},{kind:'output',label:'Wynik'}].map((data,i)=>({id:'s'+i,position:{x:i*270,y:80},data}))
  load({name:topic,id:null,workflow:{nodes,edges:nodes.slice(1).map((n,i)=>edge('s'+i,n.id))}})
 }
 function openReel(plan,automatic=false){
  const frames=data.duration*data.fps, base=Math.floor(frames/data.scenes)
  const scenes=automatic?productionScenes(plan,data,renderer,production):plan.scenes.map(({visualTemplate,...scene},i)=>({...scene,id:`scene-${i+1}`,
   visual:{template:'auto',suggestion:visualTemplate||null,renderer},
   duration:Math.floor((base+(i<frames%data.scenes?1:0))*1000/data.fps)/1000}))
  if(!automatic&&production!=='fast'&&!scenes.some(scene=>scene.motionPrompt)){
   scenes[Math.floor(scenes.length/2)].motionPrompt='Slow camera push, subtle movement, keep the same subject and lighting'
  }
  const workflow=reelWorkflow({name:topic.trim(),scenes,data,style:plan.style,production,automatic,
   audio,budget,resourceId:resourceId.current},edge)
  return load({name:topic,id:null,workflow},automatic)
 }
 async function planReel(){
  if(provider!=='local'&&!window.confirm('Przesłać temat do '+provider+' w jednym żądaniu? CLI użyje Twojej konfiguracji i może naliczyć opłatę.'))return
  setPlanning(true);setError('')
  try{
   const plan=await api('/api/reel/plan',{method:'POST',body:JSON.stringify({provider,
    brief:topic.trim(),style,duration:data.duration,language:data.voice==='en-US'?'en-US':'pl-PL',scenes:data.scenes,consent:provider!=='local',automatic:provider==='local',
    budget,resourceId:resourceId.current,workflowName:topic.trim(),
    ...(provider==='local'?{local}:{})})})
   if(provider==='local')await openReel(plan,true)
   else setDraft(plan)
  }catch(error){setError(error.message)}finally{setPlanning(false)}
 }
 function manualReel(){
  const style=data.style==='Noc'?'Consistent cinematic night lighting and muted blue palette':'Consistent soft sunrise lighting and warm golden palette'
  openReel({style,scenes:data.text.trim().split('\n').map(text=>({text:text.trim(),visualPrompt:`${topic.trim()}. ${text.trim()}`}))})
 }
 return <section className="page"><h1>Kreator filmów</h1><form className="wizard" onSubmit={open}>
 <div className="tool-card"><label>Temat filmu<input required maxLength={100} value={topic} placeholder="Np. Dlaczego niebo jest niebieskie?" onChange={e=>{title(e.target.value);setDraft(null)}}/></label>
 <fieldset className="film" disabled={planning||!!active}>
 <div className="two">
 <label>Docelowy czas (s)<input type="number" min="4" max="60" value={data.duration} onChange={e=>{
  const duration=+e.target.value
  set({...data,duration,scenes:Math.min(12,Math.max(4,Math.round(duration/5)))})
  setDraft(null)
 }}/></label>
  <label>Język narracji<select value={data.voice} onChange={e=>{set({...data,voice:e.target.value,speech:{...data.speech,provider:'auto',piperVoice:'gosia'}});setDraft(null)}}>
 <option value="pl-PL">Polski</option><option value="en-US">Angielski</option><option value="none">Bez lektora</option>
 </select></label></div>
 {data.voice!=='none'&&<VoiceFields language={data.voice} value={data.speech} change={speech=>set({...data,speech})}/>}
 <label>Styl wizualny<input maxLength={100} value={style} onChange={e=>{setStyle(e.target.value);setDraft(null)}}/></label>
 {['music','effect'].map(role=><label key={role}>{role==='music'?'Muzyka w tle':'Efekt na początku'} · opcjonalnie
  <input type="file" accept=".wav,.mp3,.ogg,.flac,.m4a" onChange={e=>addAudio(role,e.target.files[0])}/>
  {audio[role]&&<button type="button" className="secondary" onClick={()=>setAudio({...audio,[role]:null})}>Usuń · {audio[role].name}</button>}</label>)}
 <details><summary>Ręczny montaż i ustawienia obrazu</summary>
 <FilmFields data={data} change={(k,v)=>{set({...data,[k]:v});setDraft(null)}}/>
 {!valid&&<p className="subtle">Przy ręcznym montażu wpisz jedną linię na scenę.</p>}
 <button type="button" className="secondary reel-start" disabled={!valid||planning||active} onClick={manualReel}>Użyj wpisanych scen</button>
 <button disabled={!valid||planning||active} className="secondary">Otwórz podstawowy workflow <ArrowRight size={16}/></button>
 </details></fieldset></div>
 <div><fieldset className="film" disabled={planning||!!active}><legend>Smart Reel · {data.scenes} scen · {data.format}</legend>
 {missing.length>0&&<p className="subtle">Brakuje · {missing.join(', ')}</p>}
 <label>Tryb produkcji<select value={data.productionMode} onChange={e=>set({...data,productionMode:e.target.value})}>
  {Object.entries(productionModes).map(([v,label])=><option key={v} value={v}>{label}</option>)}
 </select></label>
 <label>Reżyseria<select value={data.director===false?'legacy':data.profile||'natural'} onChange={e=>set({...data,director:e.target.value!=='legacy',profile:e.target.value})}>
  <option value="natural">Naturalna</option><option value="warm">Ciepła</option><option value="cool">Chłodna</option>
  <option value="noir">Noir</option><option value="legacy">Dotychczasowe sceny</option>
 </select></label>
 <details open={missingFootage}><summary>Tryby scen i własne materiały</summary>
  {Array.from({length:Math.min(12,data.scenes)},(_,i)=><div key={i}>
   <label>Scena {i+1}<select value={data.shots[i]?.mode||''} onChange={e=>shot(i,{mode:e.target.value})}>
    <option value="">Tryb filmu</option>{Object.entries(productionModes).map(([v,label])=><option key={v} value={v}>{label}</option>)}
   </select></label>
   <label>Własny lub licencjonowany plik<input type="file" accept=".mp4,.mov,.webm,.png,.jpg,.jpeg,.webp"
    onChange={e=>importShot(i,e.target.files[0])}/></label>
   {data.director!==false&&<label>Drugie ujęcie · obraz lub film<input type="file" accept=".mp4,.mov,.webm,.png,.jpg,.jpeg,.webp"
    onChange={e=>importShot(i,e.target.files[0],'detail')}/></label>}
   {data.shots[i]?.detail&&<button type="button" className="secondary" onClick={()=>shot(i,{detail:null})}>Usuń · {data.shots[i].detail.name}</button>}
   {data.shots[i]?.file&&<><label>Źródło i licencja<input maxLength={300} value={data.shots[i].license||''}
    onChange={e=>shot(i,{license:e.target.value})}/></label>
    <button type="button" className="secondary" onClick={()=>shot(i,{file:null,license:''})}>Usuń · {data.shots[i].file.name}</button></>}
  </div>)}
 </details>
 {missingFootage&&<p>Przypisz film do każdej sceny dokumentalnej.</p>}
 <label>Jakość<select value={production} onChange={e=>setProduction(e.target.value)}>
 <option value="fast">Fast · SDXL i animacja proceduralna</option>
 <option value="quality">Quality · SDXL i wybrane klipy LTX</option>
 <option value="premium">Premium · SDXL i wybrane klipy Wan</option></select></label>
 <label>Renderer scen Smart Reel<select value={renderer} onChange={e=>setRenderer(e.target.value)}>
 <option value="auto">Automatycznie według sceny</option><option value="hyperframes-2">HyperFrames 2.0</option>
 <option value="remotion">Remotion</option><option value="blender">Blender 3D</option><option value="ffmpeg">FFmpeg</option></select></label>
 {['remotion','blender'].includes(renderer)&&!tools.some(t=>t.name===renderer&&integrationStatus(t).ready)&&
  <p className="subtle">Wybrany renderer jest niedostępny. Szczegóły w Integracjach.</p>}
 <details><summary>Model i budżet</summary>
 <BudgetFields budget={budget} change={setBudget}/>
 <label>Agent planowania<select value={provider} onChange={e=>pick(e.target.value)}><option value="codex">Codex</option><option value="claude">Claude Code</option><option value="local">Lokalny LLM</option></select></label>
 {provider==='local'&&<>
  <label>Adres OpenAI API<input disabled={local.managed} value={local.endpoint} onChange={e=>{
   setModels([]);setLocal({...local,endpoint:e.target.value,model:'',managed:false})
  }} placeholder="http://127.0.0.1:1234/v1"/></label>
  <label className="reel-check"><input type="checkbox" checked={local.managed} onChange={e=>{
   if(e.target.checked){setModels(['bielik']);setLocal({...local,endpoint:'http://127.0.0.1:8080/v1',model:'bielik',contextLength:4096,managed:true})}
   else configure('managed',false)
  }}/> Uruchom lokalnego Bielika na czas planowania</label>
  <button type="button" className="secondary" disabled={local.managed} onClick={discover}>Wykryj modele</button>
  <label>Model lokalny<select value={local.model} onChange={e=>configure('model',e.target.value)}>
   <option value="">Wybierz model</option>{models.map(id=><option key={id}>{id}</option>)}
  </select></label>
  <div className="two">{[['contextLength','Budżet kontekstu',1024,131072],['maxTokens','Limit odpowiedzi',128,16384]]
   .map(([key,title,min,max])=><label key={key}>{title}<input type="number" min={min} max={max}
    disabled={local.managed&&key==='contextLength'} value={local[key]} onChange={e=>configure(key,+e.target.value)}/></label>)}</div>
  <label className="reel-check"><input type="checkbox" checked={local.release}
   onChange={e=>configure('release',e.target.checked)}/> Zezwól na zwolnienie modelu przed następnym zadaniem ComfyUI</label>
  <label className="reel-check"><input type="checkbox" checked={!!local.releaseComfy}
   onChange={e=>configure('releaseComfy',e.target.checked)}/> Zwolnij wagi bezczynnego ComfyUI przed planowaniem</label>
 </>}</details>
 <button type="button" disabled={!validSetup||!style.trim()||missingFootage||data.scenes<4||planning||active||(provider==='local'&&!local.model)} className="primary" onClick={planReel}>{planning?'Planowanie…':provider==='local'?'Utwórz rolkę MP4':'Zaplanuj Smart Reel'}</button>
 {draft&&<><label>Styl ujęć<input value={draft.style} onChange={e=>setDraft({...draft,style:e.target.value})}/></label>
 <p>Przed montażem sprawdź tekst lektora. Na scenę przypada około {Math.round(data.duration/data.scenes*2)} słów.</p>
 {draft.scenes.map((scene,i)=><div key={i}><label>{i+1}. {scene.text} · lektor
  <textarea rows={2} maxLength={500} value={scene.narration} onChange={e=>setDraft({...draft,scenes:draft.scenes.map((s,j)=>j===i?{...s,narration:e.target.value}:s)})}/>
  </label><label>Opis ujęcia<textarea rows={2} maxLength={3000} value={scene.visualPrompt}
   onChange={e=>setDraft({...draft,scenes:draft.scenes.map((s,j)=>j===i?{...s,visualPrompt:e.target.value}:s)})}/></label>
  {scene.bars?.length>=2&&<button type="button" className="secondary" onClick={()=>setDraft({...draft,scenes:draft.scenes.map((s,j)=>j===i?{...s,bars:[]}:s)})}>
   Usuń wykres · {scene.bars.map(b=>b.label+' '+b.value+'%').join(', ')}</button>}</div>)}
 <button type="button" className="primary" disabled={!draft.style.trim()||draft.scenes.some(s=>!s.narration.trim()||!s.visualPrompt.trim())} onClick={()=>openReel(draft)}>Otwórz workflow Smart Reel</button></>}
 {error&&<p role="alert" className="error-text">{error}</p>}</fieldset></div></form></section>
}
function Results({runs}){
 const items=runs.filter(r=>r.mode==='execute'&&Object.values(r.steps).some(s=>s.result?.url))
 return <section className="page"><div className="page-head"><h1>Rezultaty</h1>{items.length>0&&<a className="secondary" href="/api/archive">Wszystkie wyniki ZIP</a>}</div>
 {!items.length&&<div className="empty">Brak plików. Uruchom workflow w trybie rzeczywistym.</div>}
 {items.map(r=><article key={r.id}><h2>{r.name} · {statusLabels[r.status]}</h2>
 <a href={'/api/archive?project=true&run_id='+r.id}>Pobierz projekt ZIP</a>
 <div className="project-grid files">{Object.entries(r.steps).map(([id,{result:f}])=>ownFiles(id,f).map(a=>{
 const v=a.metadata?.streams?.[0]
 return <div key={id+a.id} className="tool-card"><strong>{id} · {a.format.toUpperCase()}</strong> <span className="type-chip" style={{color:portInfo(a.type).color}}>{portInfo(a.type).label}</span>
 <p>{a.size.toLocaleString('pl-PL')} B {v?.width&&v.width+' × '+v.height} · {new Date(a.created*1000).toLocaleString('pl-PL')}</p>
 {a.metadata?.quality&&<p>{a.metadata.quality==='preview'?'Podgląd 360p':'Render końcowy'} · {a.metadata.cacheHits}/{a.metadata.scenes} scen z cache</p>}
 {a.metadata?.cacheHit&&<p>ComfyUI · użyto wyniku z cache</p>}
 {a.metadata?.encoder&&<p>Enkoder · {a.metadata.encoder==='copy'?'Kopiowanie ścieżki':a.metadata.encoder}{a.metadata.encoderFallback?' · użyto CPU':''}</p>}
 <Preview file={a} text={f.text}/>
 <a download={a.filename} href={a.url}>Pobierz {a.filename}</a></div>
 }))}</div></article>)}</section>
}
const pages={dashboard:'Dashboard',library:'Projekty',editor:'Edytor workflow',wizard:'Kreator filmów',results:'Rezultaty',tools:'Integracje',system:'Narzędzia i modele',history:'Historia',settings:'Ustawienia'}
function Progress({r,total}){
 const count=Object.values(r.steps).filter(x=>['done','skipped'].includes(x.state)).length
 const phases={queued:'W kolejce',running:'Generowanie',download:'Pobieranie wyniku',cache_wait:'Oczekuje na identyczne żądanie',gpu_wait:'Oczekuje na GPU',
  procedural:'Animacja lokalna',replacing:'Ponowne generowanie obrazu',checking:'Sprawdzanie modeli i VRAM',checking_vram:'Sprawdzanie VRAM',releasing_vram:'Zwalnianie wag modelu',
  upload:'Przesyłanie obrazu do lokalnego ComfyUI',encoding:'Kodowanie MP4',
  cancel_accepted:'Wysłano anulowanie',cancel_legacy:'Zadanie w toku może pracować na starszym serwerze',
  cancel_unconfirmed:'Serwer nie potwierdził anulowania'}
 const stage=Object.values(r.steps).find(x=>(x.state==='running'||x.state==='cancelled')&&x.progress)?.progress
 return <div><progress value={count} max={total}/> <small>{count} / {total} etapów</small>
 {stage&&<p role="status">ComfyUI · {phases[stage.phase]}{stage.queuePosition?' · pozycja '+stage.queuePosition:''}</p>}</div>
}
function Review({run}){
 const step=run.steps[run.waiting_node]
 return <div className="review"><strong>Do akceptacji</strong><pre>{step?.result?.text}</pre><Files files={step?.result?.artifacts||[]}/>
 {step?.review?.map((d,i)=><div key={i}><strong>{d.label} {d.engine}</strong><pre>{d.text}</pre></div>)}</div>
}
function Approval({run,decision}){
 const step=run.steps[run.waiting_node]
 const takes=(step?.result?.artifacts||[]).filter(file=>file.type==='audio'&&file.metadata?.sceneId)
 const [heard,setHeard]=useState([])
 const [edits,setEdits]=useState({})
 const corrections=Object.fromEntries(takes.map(file=>[file.id,Object.values(edits[file.id]||{})]))
 function hint(){
  setEdits(old=>Object.fromEntries(takes.map(file=>[file.id,{...suggestTimes(file.metadata.speechCheck,file.metadata.duration),...old[file.id]}])))
 }
 function edit(file,index,key,value){
  setEdits(old=>({...old,[file.id]:{...old[file.id],[index]:{...old[file.id]?.[index],index,[key]:value}}}))
 }
 const ready=takes.every(file=>{
  const c=file.metadata.speechCheck
  const complete=c?.coverage===1||c?.unresolved?.every(w=>{
   const row=edits[file.id]?.[w.index]
   return w.reason!=='silence'&&Number.isFinite(row?.start)&&row.start>=0&&row.end>row.start&&row.end<=file.metadata.duration
  })
  return heard.includes(file.id)&&c?.language==='pl'&&c.confidence>=.5&&complete&&c.timingValid&&
    !c.extra.length&&!c.untimed?.length&&!c.substitutions.length
 })
 return <div className="approval-actions">
  {takes.length?<><strong>Odsłuchaj każdą scenę przed akceptacją</strong><pre>{step.result.text}</pre>
    {takes.map((file,i)=><label key={file.id}>Scena {i+1} {heard.includes(file.id)&&'· odsłuchano'}
      <audio controls src={file.url} onEnded={()=>setHeard(old=>[...old,file.id])}/>
      {file.metadata.speechCheck&&<SpeechCheck report={file.metadata.speechCheck}/>}
      {file.metadata.speechCheck?.unresolved?.map(w=><span key={w.index}>
       <strong>{w.text}</strong> {w.reason==='silence'?'Brak mowy':<>
        {['start','end'].map(key=><span key={key}>{key==='start'?'Od':'Do'} (s)
         <input type="number" min="0" max={file.metadata.duration} step=".01"
          value={edits[file.id]?.[w.index]?.[key]??''}
          onChange={e=>edit(file,w.index,key,e.target.valueAsNumber)}/></span>)}</>}
      </span>)}</label>)}</>:<Review run={run}/>}
  {takes.length>0&&<p>Do renderu wymagane są polska narracja, pełne dopasowanie i odsłuch.</p>}
  {takes.length>0&&!ready&&<p role="status">{[
    takes.some(f=>!heard.includes(f.id))&&'Odsłuchaj do końca: '+takes.map((f,i)=>heard.includes(f.id)?'':'scena '+(i+1)).filter(Boolean).join(', '),
    ...takes.flatMap((f,i)=>(f.metadata.speechCheck?.coverage===1?[]:f.metadata.speechCheck?.unresolved||[]).filter(w=>{
      const row=edits[f.id]?.[w.index]
      return w.reason==='silence'||!(Number.isFinite(row?.start)&&row.end>row.start&&row.end<=f.metadata.duration)
    }).map(w=>w.reason==='silence'?`Scena ${i+1}: „${w.text}” bez mowy, nagraj ponownie`:`Scena ${i+1}: wpisz Od i Do dla „${w.text}”`))
  ].filter(Boolean).join(' · ')}</p>}
  {takes.some(f=>f.metadata.speechCheck?.unresolved?.some(w=>w.reason!=='silence'))&&
   <button className="secondary" title="Czasy z przerw między sąsiednimi słowami. Sprawdź je odsłuchem." onClick={hint}>Podpowiedz czasy słów</button>}
  <button className="primary" disabled={!ready} onClick={()=>decision(true,heard,corrections)}>Zatwierdź</button>
  <button className="secondary" onClick={()=>decision(false)}>Odrzuć</button>
 </div>
}
function SpeechCheck({report}){
 const note={recovered:'Odzyskano z końcówki',silentTail:'Brak wykrytej mowy na końcu',language:'Nie potwierdzono polskiego',
   unverified:'Sprawdź odsłuchem',complete:'Pełne pokrycie czasowe'}[report.status]
 return <span className="subtle">{report.language?.toUpperCase()} · {Math.round(report.coverage*100)}% · {note}
   {report.missing.length>0&&' · '+report.missing.join(', ')}
   {report.extra.length>0&&' · Dodatkowe słowa '+report.extra.join(' ')}
   {report.untimed?.length>0&&' · Niepewne '+report.untimed.join(' ')}
   {report.substitutions?.map((row,i)=><span key={i}><br/>{row.expected} → {row.observed}</span>)}
   <br/>{report.adapter==='whisperx'?'WhisperX · '+report.device:'Whisper · '+report.transcript}</span>
}
function History({runs,action,regenerate,busy}){
 return <section className="page"><h1>Historia</h1><Resources runs={runs} api={api}/>{!runs.length&&<p>Brak uruchomień</p>}
 {runs.map(r=><article className="info-panel" key={r.id}>
 <div className="tool-title"><strong>{r.name} · {r.mode==='execute'?'Wykonanie':'Symulacja'}</strong>{statusLabels[r.status]}</div>
 <small>{new Date(r.started*1000).toLocaleString('pl-PL')}</small><Progress r={r} total={r.total}/>
 <Usage records={[r]}/>
 {r.error&&<p className="error-text">{r.error}</p>}
 <details><summary>Dziennik i dane etapów</summary>{r.events?.map(([t,status,pos],i)=><p key={i}>{new Date(t*1000).toLocaleTimeString()} · {statusLabels[status]} · {pos}/{r.total}</p>)}
 {Object.entries(r.steps).map(([id,s])=><div key={id}><pre>{id} · {stepLabels[s.state]}<br/>{s.result?.text}</pre>
 <SceneProgress step={s} Files={Files} regenerate={scenes=>regenerate(r.id,id,scenes)}
  disabled={busy||['waiting','running','queued'].includes(r.status)}/></div>)}</details>
 {r.status==='waiting'&&<><Review run={r}/>{(r.steps[r.waiting_node]?.result?.artifacts||[]).some(f=>f.type==='audio'&&f.metadata?.sceneId)
  ?<Approval key={r.id+r.waiting_node} run={r} decision={(approve,auditioned,corrections)=>action(r.id,'decision',{approve,auditioned,corrections})}/>
  :<><button className="primary" onClick={()=>action(r.id,'decision',{approve:true})}>Zatwierdź {r.waiting_node}</button><button className="secondary" onClick={()=>action(r.id,'decision',{approve:false})}>Odrzuć</button></>}</>}
 {r.status==='failed'&&<button className="secondary" onClick={()=>action(r.id,'retry')}>Wznów od błędu</button>}
 {['waiting','running','queued'].includes(r.status)&&<button className="secondary" onClick={()=>action(r.id,'cancel')}>Anuluj wykonanie</button>}
 </article>)}</section>
}
function Planner({load,active}){
 const [budget,setBudget]=useState({})
 const [brief,set]=useState(''),[provider,pick]=useState('codex'),[plan,show]=useState(null),[error,fail]=useState(''),[busy,wait]=useState(false)
 async function propose(){
  if(!window.confirm('Przesłać opis do '+provider+'? CLI użyje Twojej konfiguracji i może naliczyć opłatę.'))return
  fail('');show(null);wait(true)
  const resourceId=crypto.randomUUID()
  try{
   const result=await api('/api/propose',{method:'POST',body:JSON.stringify({provider,brief,consent:true,budget,resourceId})})
   show({...result,workflow:{...result.workflow,budget,resourceId}})
  }catch(e){fail(e.message)}finally{wait(false)}
 }
 return <div className="info-panel"><h2>Zaproponuj workflow z opisu</h2>
 <BudgetFields budget={budget} change={setBudget}/>
 <textarea disabled={busy} maxLength={4000} placeholder="Opisz film, planszę lub tekst…" value={brief} onChange={e=>{set(e.target.value);show(null)}}/>
 <select disabled={busy} aria-label="Agent" value={provider} onChange={e=>{pick(e.target.value);show(null)}}><option value="codex">Codex</option><option value="claude">Claude Code</option></select>
 <button className="primary" disabled={busy||active||!brief.trim()} onClick={propose}>{busy?'Planowanie…':'Zaproponuj graf'}</button>
 {error&&<p className="error-text">{error}</p>}
 {plan&&<><h3>{plan.name}</h3><p>Narzędzia · {plan.tools.join(', ')||'Studio'}</p>
 <p>Modele wykonania · {plan.models.join(', ')||'Bez dodatkowych modeli'}</p>
 <ol>{plan.order.map(id=>{
   const node=plan.workflow.nodes.find(n=>n.id===id)
   const requirements=plan.workflow.edges.filter(e=>e.target===id).map(e=>plan.order.indexOf(e.source)+1)
   const output=plan.results.find(r=>r.node===id)
   return <li key={id}><details>
     <summary>{node.data.label}{output&&' · '+output.format}{requirements.length>0&&' · po '+requirements.join(', ')}</summary>
     <pre>{JSON.stringify(node.data,null,2)}</pre>
   </details></li>
 })}</ol>
 <button className="secondary" onClick={()=>load(plan)}>Edytuj propozycję</button></>}
 </div>
}
function SystemPage({tools}){
 const [info,set]=useState(null),[error,fail]=useState(''),[versions,report]=useState({}),[job,update]=useState({})
 const [acceleration,setAcceleration]=useState(null),[testingGPU,setTestingGPU]=useState(false)
 const refresh=()=>api('/api/package').then(update).catch(e=>fail(e.message))
 useEffect(()=>{api('/api/system').then(set).catch(e=>fail(e.message));refresh()},[])
 useEffect(()=>{if(job.status==='running'){const id=setInterval(refresh,500);return()=>clearInterval(id)}},[job.status])
 async function approve(name,question,callback){
  if(!confirm(question))return
  fail('')
  try{callback(await api('/api/'+name,{method:'POST',body:'{"approve":true}'}))}catch(e){fail(e.message)}
 }
 async function testGPU(){
  if(!confirm('Sprawdzić CUDA w lokalnym PyTorch i zakodować dwie klatki testowe w NVENC?'))return
  setTestingGPU(true);fail('')
  try{setAcceleration(await api('/api/acceleration',{method:'POST',body:'{"approve":true}'}))}
  catch(e){fail(e.message)}finally{setTestingGPU(false)}
 }
 const stateLabel={ready:'Test zaliczony',missing:'Brak FFmpeg',not_supported:'Brak enkodera w FFmpeg',
  failed:'Test nieudany',not_installed:'Brak PyTorch',unavailable:'CUDA niedostępna'}
 const pkg=info?.package
 return <section className="page"><h1>Narzędzia i modele</h1>{error&&<p className="error-text">{error}</p>}
 {info&&<><div className="tools-grid"><div className="tool-card"><h3>{info.os}</h3><p>{info.cpu} · {info.threads} wątków</p>RAM · {info.ram??'?'} GiB · Python {info.python}
 {info.gpus.map((g,i)=><p key={i}>{g.name} · VRAM {g.vram??'?'} GiB</p>)}
 <button className="secondary" disabled={testingGPU} onClick={testGPU}>{testingGPU?'Test w toku…':'Sprawdź akcelerację GPU'}</button>
 {acceleration&&<>
 <p>NVENC H.264 · {stateLabel[acceleration.nvenc.state]}</p>
 <p>CUDA · {stateLabel[acceleration.cuda.state]} · {acceleration.cudaRuntime==='whisper'?'Python Whisper':'Python Studio'}</p>
 {acceleration.cudaRuntime==='studio'&&<small>Środowisko Whisper {acceleration.whisperDetected?'nierozpoznane':'niewykryte'}</small>}
 {acceleration.cuda.devices.map(g=><p key={g.index}>{g.name} · {(g.freeBytes/2**30).toFixed(1)} z {(g.totalBytes/2**30).toFixed(1)} GiB wolne · {g.fp16?'FP16':'FP32'}</p>)}
 </>}</div>
 <div className="tool-card"><h3>Wykryte lokalnie</h3>{Object.entries({skills:'Umiejętności',plugins:'Wtyczki',mcp:'MCP',models:'Modele Whisper'}).map(([k,v])=><details key={k}><summary>{v} · {info[k].length}</summary><p>{info[k].join(', ')||'Nie wykryto'}</p></details>)}</div></div>
 <div className="info-panel"><h2>Plan dla kreatora filmów</h2>
 <p>Python ≥3.12 · Node ≥22.19 · FFmpeg z FFprobe · HyperFrames · Chrome</p>
 <p>Braki · {tools.find(t=>t.name==='hyperframes')?.missing.join(', ')||'brak wykrytych braków'}</p>
 <button className="secondary" onClick={()=>approve('versions','Uruchomić odczyt wersji lokalnych Node, FFmpeg, FFprobe i Blender?',report)}>Sprawdź wersje</button>
 {Object.entries(versions).map(([k,v])=><p key={k}>{k} · {v}</p>)}
 <h3>HyperFrames {pkg.version} · {pkg.license} · {pkg.size.toLocaleString('pl-PL')} B</h3>
 <p>{pkg.source}</p><p>SHA-512 · {pkg.integrity}</p>
 <p>Sam pakiet npm bez zależności. Po weryfikacji trafi do studio-data. Instalacja ręczna.</p>
 <button disabled={job.status==='running'} className="primary" onClick={()=>approve('package','Pobrać wskazany pakiet z npm i zweryfikować go?',update)}>Pobierz i sprawdź</button>
 {job.status==='running'&&<progress value={job.bytes} max={pkg.size}/>}
 {job.status==='verified'&&<p>Zweryfikowano pakiet. Nie zainstalowano.</p>}{job.error&&<p className="error-text">{job.error}</p>}</div></>}
 <ModelsPanel api={api}/>
 </section>
}
// Colour of an untyped port: the media type currently passing through it.
function flowOf(nodes,edges,n){
 if(ports.outputs(n.data)[0]!=='any'||!edges.some(e=>e.target===n.id))return null
 const types=[...ports.available(nodes,edges,n.id)],media=types.filter(t=>t!=='text')
 return media.length===1?media[0]:media.length?null:types[0]
}
function App(){
 const [nodes,setNodes,onNodesChange]=useNodesState(initial),[edges,setEdges,onEdgesChange]=useEdgesState(()=>normalize({nodes:initial,edges:initialEdges}).edges);
 const [name,setName]=useState('Moja pierwsza rolka'),[savedId,setSavedId]=useState(null),[selected,setSelected]=useState('brief'),[saved,setSaved]=useState([]),[tools,setTools]=useState([]),[view,setView]=useState(localStorage.startPage||'editor'),[run,setRun]=useState(null),[runId,setRunId]=useState(null),[notice,setNotice]=useState(''),[error,setError]=useState(''),[busy,setBusy]=useState(false),[allowAI,setAllowAI]=useState(false),[drawer,setDrawer]=useState(true),[showExecute,setShowExecute]=useState(false);
 const [runs,setRuns]=useState([])
 const [toolVersions,setToolVersions]=useState({})
 async function checkVersions(){
  if(!window.confirm('Sprawdzić wersje lokalnych narzędzi?'))return
  try{setToolVersions(await api('/api/versions',{method:'POST',body:JSON.stringify({approve:true})}))}
  catch(error){setError(error.message)}
 }
 const [budget,setBudget]=useState({})
 const resourceId=useRef(crypto.randomUUID())
 const [mediaVersions,setMediaVersions]=useState([])
 const sceneHistory=useRef(new Map())
 const fileRef=useRef(null);const selectedNode=nodes.find(x=>x.id===selected);const active=runId&&(!run||['queued','running','waiting'].includes(run.status));
 const workflow=useCallback(()=>({budget,resourceId:resourceId.current,name:name.trim()||'Bez nazwy',nodes:nodes.map(({id,type,position,data})=>({id,type,position,data:{...data,status:undefined}})),edges:edges.map(({id,source,target,sourceHandle,targetHandle})=>({id,source,target,...(sourceHandle&&{sourceHandle}),...(targetHandle&&{targetHandle})}))}),[name,nodes,edges,budget]);
 const refresh=async()=>{try{const [w,t]=await Promise.all([api('/api/workflows'),api('/api/tools')]);setRuns(await api("/api/runs"));setSaved(w);setTools(t);}catch(e){setError('Backend niedostępny: '+e.message);}};
 const action=async(id,what,body={})=>{try{await api('/api/runs/'+id+'/'+what,{method:'POST',body:JSON.stringify(body)});await refresh()}catch(e){setError(e.message)}}
 useEffect(()=>{refresh();if(!['history','results','dashboard'].includes(view))return;const timer=setInterval(()=>api('/api/runs').then(setRuns).catch(e=>setError(e.message)),1500);return()=>clearInterval(timer)},[view]);
 useEffect(()=>{if(!runId)return;let live=true;async function poll(){try{const r=await api('/api/runs/'+runId);if(live)setRun(r);}catch(e){if(live){setError(e.message);setRunId(null);}}}poll();const timer=setInterval(poll,700);return()=>{live=false;clearInterval(timer)}},[runId]);
 const displayed=useMemo(()=>nodes.map(n=>({...n,data:{...n.data,status:run?.steps?.[n.id]?.state,flow:flowOf(nodes,edges,n)}})),[nodes,edges,run]);
 const coloured=useMemo(()=>edges.map(e=>{const color=portInfo(ports.edgeType(nodes,edges,e)).color;return {...e,style:{stroke:color,strokeWidth:1.8},markerEnd:{type:MarkerType.ArrowClosed,color}}}),[nodes,edges]);
 function onConnect(c){
 const problem=ports.problem(nodes,edges,c)
 if(problem)return setError(problem)
 setError('')
 setEdges(prev=>addEdge(edge(c.source,c.target,c.sourceHandle,c.targetHandle),prev))
 }
 // React Flow does not call onConnect for a rejected drop, so explain the reason here.
 function onConnectEnd(_,state){
 if(state.isValid!==false||!state.toHandle||!state.fromHandle)return
 const [a,b]=state.fromHandle.type==='source'?[state.fromHandle,state.toHandle]:[state.toHandle,state.fromHandle]
 setError(a.type===b.type?'Połącz wyjście z wejściem':ports.problem(nodes,edges,{source:a.nodeId,sourceHandle:a.id,target:b.nodeId,targetHandle:b.id})||'Niezgodne porty')
 }
 async function importMedia(e){
 const f=e.target.files[0],id=selected;e.target.value=''
 if(!f)return
 setBusy(true);setError('')
 try{
  const m=await api('/api/media',{method:'POST',headers:{'Content-Type':'application/octet-stream','X-Filename':encodeURIComponent(f.name)},body:f})
  const next=nodes.map(n=>n.id===id?{...n,data:{...n.data,asset:m.asset,assetType:m.type,assetName:m.name}}:n)
  const kept=edges.filter(x=>x.source!==id||x.sourceHandle===m.type)
  setNodes(old=>old.map(n=>n.id===id?next.find(x=>x.id===id):n));setEdges(old=>old.filter(x=>x.source!==id||x.sourceHandle===m.type))
  setNotice('Zaimportowano plik do lokalnych danych.'+(kept.length<edges.length?' Usunięto połączenia niezgodne z nowym typem.':''))
 }catch(err){setError(err.message)}finally{setBusy(false)}
 }
 const upstream=new Set()
 if(selectedNode?.data.kind==='reel'){
  const pending=[selectedNode.id]
  while(pending.length){
   const id=pending.pop()
   for(const link of edges)if(link.target===id&&!upstream.has(link.source)){
    upstream.add(link.source)
    pending.push(link.source)
   }
  }
 }
 const reelSources=nodes.filter(n=>upstream.has(n.id))
 const reelBoardNode=reelSources.find(n=>n.data.illustrate)||reelSources.find(n=>n.data.kind==='storyboard')
 const reelBoard=reelBoardNode?.data.board || []
 const reelGenerator=reelSources.find(n=>n.data.kind==='scene_generator'&&run?.steps?.[n.id]?.state==='done')
 const versions=mediaVersions.filter(item=>item.base===run?.id&&item.generator===reelGenerator?.id)
 const reelBoardUrl=[...reelSources].reverse().flatMap(n=>ownFiles(n.id,run?.steps?.[n.id]?.result))
  .find(file=>file.filename==='storyboard.json')?.url
 const reelMedia=reelSources.map(n=>{
  const files=ownFiles(n.id,run?.steps?.[n.id]?.result).filter(file=>!file.metadata?.scenePreview)
  for(const version of versions) for(const file of version.files){
   if(file.node===n.id&&!files.some(item=>item.id===file.id)) files.push(file)
  }
  if(n.data.kind==='media'&&n.data.asset&&!files.length) files.push({
   node:n.id,id:n.data.asset,type:n.data.assetType,filename:n.data.assetName,url:'/api/media/'+n.data.asset,
  })
  return {id:n.id,kind:n.data.kind,label:n.data.label||n.id,types:[...ports.available(nodes,edges,n.id)],files:files.map(file=>{
   const duration=Number(file.metadata?.format?.duration ?? file.metadata?.duration)
   return {...file,duration:duration>0?duration:undefined}
  })}
 })
 const usableRun=run?.mode==='execute'&&['done','failed'].includes(run.status)
 function editReelScene(index,scene,placements,scenes){
  if(active||!reelBoardNode)return
  const config=({index,visualAsset,motionAsset,motionFallback,...entry})=>entry
  setNodes(old=>old.map(node=>{
   if(node.id===reelBoardNode.id){
    const board=node.data.board?.length?node.data.board:scenes.map(config)
    return {...node,data:{...node.data,board:board.map((item,i)=>i===index-1?config(scene):item)}}
   }
   if(placements&&node.id===selectedNode.id)
    return {...node,data:{...node.data,reel:{...node.data.reel,placements}}}
   return node
  }))
 }
 async function waitForScene(id){
  for(let i=0;i<1200;i++){
   const state=await api('/api/runs/'+id)
   if(state.status==='done')return state
   if(['failed','cancelled','waiting'].includes(state.status)){
    const failure=Error(state.error||'Etap nie został ukończony')
    failure.qualityReport=Object.values(state.steps).find(step=>step.qualityReport)?.qualityReport
    throw failure
   }
   await new Promise(resolve=>setTimeout(resolve,1000))
  }
  throw Error('Przekroczono czas oczekiwania. Sprawdź Historię.')
 }
 const mediaVersion=scene=>versions.findLast(item=>item.scene.id===scene.id&&item.scene.variation===(scene.variation||0))
 const sceneActions=reelBoardNode&&{
  id:reelBoardNode.id+':'+selectedNode.id,api,change:editReelScene,
  render:async (index,scene)=>{
   const settings=selectedNode.data.reel||{}
   let job
   if(usableRun){
    const mediaRun=mediaVersion(scene)?.run
    job=await api(`/api/runs/${run.id}/scenes/${selectedNode.id}/render`,{
     method:'POST',body:JSON.stringify({index,scene,settings,mediaRun})
    })
   }else{
    const placements=(settings.placements||[]).filter(layer=>layer.scene===index).map(layer=>({...layer,scene:1}))
    const ids=new Set([scene.mediaSource,...(scene.direction?.shots||[]).flatMap(s=>[s.reference,s.foreground]),
      ...placements.filter(layer=>!layer.muted).map(layer=>layer.source)].filter(Boolean))
    const mediaNodes=reelSources.filter(node=>ids.has(node.id)&&node.data.kind==='media'&&node.data.asset)
    if(mediaNodes.length!==ids.size)throw Error('Najpierw wykonaj workflow, aby przygotować źródła tej sceny.')
    const board={...reelBoardNode,data:{kind:'storyboard',board:[scene]}}
    const reel={...selectedNode,data:{kind:'reel',reel:{...settings,placements}}}
    job=await api('/api/runs',{method:'POST',body:JSON.stringify({
     mode:'execute',workflow:{name:name.slice(0,86)+' · scena '+index,nodes:[board,...mediaNodes,reel],edges:[
      {source:board.id,target:reel.id,sourceHandle:'timeline',targetHandle:'timeline'},
      ...mediaNodes.map(node=>({source:node.id,target:reel.id,sourceHandle:node.data.assetType,targetHandle:node.data.assetType})),
     ]},
    })})
   }
   const output=await waitForScene(job.id)
   const video=ownFiles(selectedNode.id,output.steps[selectedNode.id]?.result).find(file=>file.filename==='video.mp4')
   if(!video)throw Error('Brak klipu sceny w Rezultatach')
   return video
  },
  regenerate:scene=>{
   if(scene.illustration)return async()=>({...scene,variation:(scene.variation||0)+1})
   const state=run?.steps?.[reelGenerator?.id]?.scenes?.[scene.id]
   if(!usableRun||!state||state.manual)return undefined
   return async ()=>{
    if(!window.confirm('Uruchomić lokalny ComfyUI dla wybranej sceny?'))return scene
    const source=versions.findLast(item=>item.scene.id===scene.id)?.run||run.id
    const job=await api(`/api/runs/${source}/scenes/${reelGenerator.id}/regenerate`,{
     method:'POST',body:JSON.stringify({scenes:[scene.id],edited:scene})
    })
    const output=await waitForScene(job.id)
    const result=output.steps[reelGenerator.id].result
    const board=await api(result.url)
    const entry=board.scenes.find(item=>item.id===scene.id)
    if(!entry)throw Error('Brak zregenerowanej sceny')
    setMediaVersions(old=>[...old,{base:run.id,generator:reelGenerator.id,run:job.id,scene:entry,
     files:result.artifacts.filter(item=>['image','video'].includes(item.type))}].slice(-30))
    return entry
   }
  },
 }
 const textVideoBoard=selectedNode?.data.kind==='text_to_video' && edges.find(e=>
  e.target===selectedNode.id && ports.resolve(nodes,e)?.[1]==='json')
 const connectedBoard=nodes.find(n=>n.id===textVideoBoard?.source&&n.data.kind==='storyboard')?.data.board
 const textVideoScenes=Array.isArray(connectedBoard)?connectedBoard:[]
 function addNode(kind){const movie=kind==='movie';if(movie)kind='video';const id=crypto.randomUUID().slice(0,12);setNodes(old=>[...old,{id,type:'studio',position:{x:80+(old.length%3)*290,y:90+Math.floor(old.length/3)*205},data:{kind,label:movie?'Generowanie wideo':kinds[kind].title,text:'',...(movie?preset:kind==='transcribe'?{device:'auto'}:kind==='agent'?{provider:'manual'}:kind==='video'?{animation:'slide',duration:5,format:'9:16'}:{})}}]);setSelected(id);setDrawer(true);}
 function change(key,value){if(active)return;setNodes(old=>old.map(n=>n.id===selected?{...n,data:{...n.data,[key]:value}}:n));}
 function remove(){if(!selected||active)return;setNodes(old=>old.filter(n=>n.id!==selected));setEdges(old=>old.filter(e=>e.source!==selected&&e.target!==selected));setSelected(null);}
 async function save(){setBusy(true);setError('');try{const result=await api(savedId?`/api/workflows/${savedId}`:'/api/workflows',{method:savedId?'PUT':'POST',body:JSON.stringify(workflow())});setSavedId(result.id);setNotice('Workflow zapisany lokalnie.');await refresh();}catch(e){setError(e.message)}finally{setBusy(false)}}
 function load(item,produce=false){if(active){setError('Zakończ aktywne wykonanie przed zmianą projektu.');return}sceneHistory.current.clear();setBudget(item.workflow.budget||{});resourceId.current=item.workflow.resourceId||item.id||crypto.randomUUID();const w=normalize(item.workflow);setName(item.name);setSavedId(item.id);setNodes(w.nodes);setEdges(w.edges);setSelected(w.nodes[0]?.id||null);setRun(null);setRunId(null);setView('editor');setNotice('');if(produce===true)return start('execute',item.workflow)}
 function newProject(){if(active)return;if(!window.confirm('Utworzyć nowy workflow? Niezapisane zmiany zostaną utracone.'))return;sceneHistory.current.clear();setBudget({});resourceId.current=crypto.randomUUID();setSavedId(null);setName('Nowy workflow');setNodes([{...initial[0],position:{x:100,y:100},data:{kind:'brief',label:'Brief projektu',text:''}}]);setEdges([]);setSelected('brief');setRun(null);setRunId(null);setView('editor')}
 async function start(mode,automaticWorkflow){setBusy(true);setError('');setRun(null);setRunId(null);setShowExecute(false);try{const r=await api('/api/runs',{method:'POST',body:JSON.stringify({workflow:automaticWorkflow||workflow(),mode,allow_external_ai:!automaticWorkflow&&mode==='execute'&&allowAI})});setRunId(r.id);setDrawer(true);setNotice('');}catch(e){setError(e.message)}finally{setBusy(false)}}
 async function regenerate(sourceId,nodeId,scenes){
  setBusy(true);setError('')
  try{
   const next=await api(`/api/runs/${sourceId}/scenes/${nodeId}/regenerate`,{method:'POST',body:JSON.stringify({scenes})})
   setRun(null);setRunId(next.id);setNotice('')
  }catch(e){setError(e.message)}finally{setBusy(false)}
 }
 async function decision(approve,auditioned=[],corrections={}){try{await api(`/api/runs/${runId}/decision`,{method:'POST',body:JSON.stringify({approve,auditioned,corrections})});setNotice(approve?'Etap zaakceptowany.':'Wykonanie odrzucone.');}catch(e){setError(e.message)}}
 function exportJSON(){const b=new Blob([JSON.stringify(workflow(),null,2)],{type:'application/json'});const url=URL.createObjectURL(b);const link=document.createElement('a');link.href=url;link.download='workflow.json';link.click();URL.revokeObjectURL(url)}
 async function importJSON(e){const f=e.target.files?.[0];if(!f)return;try{const data=JSON.parse(await f.text());if(!Array.isArray(data.nodes)||!Array.isArray(data.edges)||typeof data.name!=='string')throw Error('Nieprawidłowy plik workflow');if(data.nodes.length>100||data.edges.length>300||data.nodes.some(n=>!kinds[n.data?.kind]||typeof n.id!=='string'||!Number.isFinite(n.position?.x)||!Number.isFinite(n.position?.y)))throw Error('Nieobsługiwane bloki lub nieprawidłowe pozycje');await api('/api/validate',{method:'POST',body:JSON.stringify(data)});setBudget(data.budget||{});resourceId.current=data.resourceId||crypto.randomUUID();const wf=normalize(data);setNodes(wf.nodes);setEdges(wf.edges);setName(data.name);setSelected(wf.nodes[0]?.id);setSavedId(null);setRun(null);setRunId(null);setNotice('Zaimportowano workflow. Zapisz, aby zachować go lokalnie.')}catch(err){setError(err.message)}e.target.value=''}
 return <main className="app"><header className="topbar"><div className="brand"><div className="brand-mark"><Workflow size={25}/></div><div><strong>Workflow Studio</strong><small>LOKALNE STUDIO AI</small></div></div><nav>{Object.entries(pages).map(([k,v])=><button key={k} className={view===k?'active':''} onClick={()=>setView(k)}>{v}</button>)}</nav><div className="local"><span/> Lokalnie <small>0.3.0</small></div></header>
 {view==='system'?<SystemPage tools={tools}/>:view==='dashboard'?<section className="page"><h1>Dashboard</h1><div className="project-grid">{[['library',saved.length],['history',runs.length],['results',runs.flatMap(r=>Object.values(r.steps)).filter(s=>s.result?.url).length],['tools',tools.filter(t=>t.installed).length]].map(([k,n])=><button key={k} className="project-card" onClick={()=>setView(k)}>{pages[k]}<strong style={{fontSize:32}}>{n}</strong><ArrowRight/></button>)}</div><Planner load={load} active={active}/><h2>Nowy film</h2><button className="primary" onClick={()=>setView('wizard')}>Kreator filmów</button></section>:view==='settings'?<section className="page"><h1>Ustawienia</h1><label>Widok startowy<select defaultValue={localStorage.startPage||'editor'} onChange={e=>localStorage.startPage=e.target.value}>{Object.entries(pages).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select></label><h2>Budżet bieżącego workflow</h2><BudgetFields budget={budget} change={setBudget}/><p>Zgoda na zewnętrzne AI jest udzielana oddzielnie przy każdym uruchomieniu.</p></section>:view==='history'?<History runs={runs} action={action} regenerate={regenerate} busy={busy||!!active}/>:view==='wizard'?<Wizard load={load} tools={tools} active={active}/>:view==='results'?<Results runs={runs}/>:view==='editor'?<><div className="toolbar"><div className="project-name"><input aria-label="Nazwa workflow" value={name} onChange={e=>setName(e.target.value)} disabled={active}/><span>{savedId?'Zapisany projekt':'Nowy projekt'}</span></div><div className="toolbar-actions"><button className="secondary" disabled={active} onClick={()=>load(animationStudio(edge))}>Nowa animacja 2D</button><button className="secondary" disabled={active} onClick={()=>load(codeReel(edge))}>Nowa rolka kodowa</button><button className="secondary" disabled={active} onClick={()=>load(codeDrivenReel(edge))}>Nowa rolka Code Driven</button><button className="secondary" disabled={active} onClick={()=>load(editorialReel(edge))}>Nowa rolka Editorial</button><button className="quiet" disabled={active} onClick={newProject}><Plus size={16}/> Nowy</button><button className="quiet" onClick={exportJSON} title="Eksport JSON"><Download size={16}/></button><button className="quiet" disabled={active} onClick={()=>fileRef.current.click()} title="Import JSON"><Upload size={16}/></button><input ref={fileRef} hidden type="file" accept="application/json,.json" onChange={importJSON}/><button className="secondary" disabled={busy||active} onClick={save}><Save size={16}/> Zapisz</button><button className="secondary" disabled={busy||active} onClick={()=>start('preview')}><Eye size={16}/> Symuluj</button><button className="primary" disabled={busy||active} onClick={()=>(setAllowAI(false),setShowExecute(true))}><Play size={16} fill="currentColor"/> Uruchom</button></div></div><div className="editor-layout"><aside className="sidebar"><div className="section-title">BLOKI WORKFLOW</div><p className="subtle">Dodaj blok i połącz porty na płótnie.</p>{Object.entries(kinds).map(([id,k])=><button key={id} disabled={active} className="palette-item" onClick={()=>addNode(id)}><span className="palette-icon" style={{color:k.color,background:k.color+'18'}}><k.icon size={18}/></span><span><strong>{k.title}</strong><small>{k.description}</small></span><Plus size={15}/></button>)}<div className="sidebar-footer"><div className="section-title">NARZĘDZIA</div><div className="tool-summary"><Monitor size={15}/>{tools.filter(t=>t.installed).length}/{tools.length} wykrytych narzędzi</div><button className="inline-link" onClick={()=>{setView('tools');refresh()}}>Zarządzaj integracjami <ArrowRight size={14}/></button></div></aside><section className="canvas"><div className="canvas-title"><span><Link2 size={14}/> {nodes.length} bloków · {edges.length} połączeń</span><button className="quiet" title="Panel ustawień" onClick={()=>setDrawer(x=>!x)}><PanelRightClose size={17}/></button></div><ReactFlow nodes={displayed} edges={coloured} onNodesChange={active?undefined:onNodesChange} onEdgesChange={active?undefined:onEdgesChange} onConnect={active?undefined:onConnect} onConnectEnd={active?undefined:onConnectEnd} isValidConnection={c=>!ports.problem(nodes,edges,c)} nodesDraggable={!active} nodesConnectable={!active} elementsSelectable={!active} onNodeClick={(_,n)=>{setSelected(n.id);setDrawer(true)}} nodeTypes={nodeTypes} colorMode="dark" fitView fitViewOptions={{padding:.22}} minZoom={.25} maxZoom={2} deleteKeyCode={active?null:'Delete'}><Background gap={24} size={1} color="#293043"/><Controls showInteractive={false}/><MiniMap pannable zoomable nodeColor={n=>kinds[n.data.kind]?.color||'#64748b'} maskColor="#0d1119a8"/></ReactFlow><div className="canvas-hint">Połącz prawy port bloku z lewym portem kolejnego. Kolor oznacza typ danych.</div></section>{drawer&&<aside className="inspector"><div className="section-title">USTAWIENIA BLOKU</div>{selectedNode?<><div className="inspector-heading"><div className="node-icon" style={{color:kinds[selectedNode.data.kind].color}}>{React.createElement(kinds[selectedNode.data.kind].icon,{size:20})}</div><div><strong>{kinds[selectedNode.data.kind].title}</strong><small>Konfiguracja</small></div><button className="quiet danger" onClick={remove} disabled={active} title="Usuń blok"><Trash2 size={16}/></button></div><label>Nazwa<input disabled={active} value={selectedNode.data.label||''} onChange={e=>change('label',e.target.value)}/></label>{selectedNode.data.kind==='export'&&<label>Format eksportu<select disabled={active} value={selectedNode.data.document?'html':'txt'} onChange={e=>change('document',e.target.value==='html')}><option value="txt">TXT</option><option value="html">Dokument HTML</option></select></label>}{selectedNode.data.kind==='edit'&&<p>Podłącz teksty albo 2–8 bloków wideo w kolejności montażu. Film wynikowy ma 1280 × 720 i 30 fps.</p>}{selectedNode.data.kind==='image_to_video'&&<VideoFields api={api} value={selectedNode.data.imageVideo} change={v=>change('imageVideo',v)} disabled={!!active}/>}
 {selectedNode.data.kind==='text_to_video'&&<VideoFields api={api} value={selectedNode.data.textVideo} change={v=>change('textVideo',v)} disabled={!!active}
 textMode storyboardInput={!!textVideoBoard} sceneIds={[...new Set(textVideoScenes.map((scene,i)=>scene.id||`scene-${String(i+1).padStart(2,'0')}`))]}/>}{selectedNode.data.kind==='text_to_image'&&<ComfyFields api={api} value={selectedNode.data.comfy} change={v=>change('comfy',v)} disabled={!!active}/>}{selectedNode.data.kind==='transcribe'&&<label>Urządzenie Whisper<select disabled={active}
 value={selectedNode.data.device||'cpu'} onChange={e=>change('device',e.target.value)}>
 <option value="auto">Auto</option><option value="cpu">CPU</option><option value="gpu">GPU · CUDA</option>
 </select></label>}{selectedNode.data.kind==='reel'&&<React.Suspense fallback={<p className="subtle">Wczytywanie ustawień rolki…</p>}><ReelFields key={selectedNode.id} value={selectedNode.data.reel}
 change={v=>change('reel',v)} disabled={!!active} sources={reelMedia} board={reelBoard} boardUrl={reelBoardUrl}
 sceneActions={sceneActions} mediaVersions={versions} historyStore={sceneHistory.current}
 quality={run?.steps?.[selectedNode.id]?.qualityReport||run?.steps?.[selectedNode.id]?.result?.metadata?.qualityReport}/></React.Suspense>}
 {selectedNode.data.kind==='scene_generator'&&<>
 <p className="subtle">Podłącz storyboard przez JSON i przypisane media do odpowiednich portów. Do Produkcji rolki podłącz oś czasu oraz obraz lub wideo.</p>
 <label>Wspólny styl<textarea rows={2} maxLength={900} disabled={!!active} value={selectedNode.data.sceneGenerator?.style||''}
 onChange={e=>change('sceneGenerator',{style:e.target.value})}/></label>
 <ComfyFields api={api} value={selectedNode.data.comfy} change={v=>change('comfy',v)} disabled={!!active} sceneMode/>
 <SceneProgress key={run?.id+':'+selectedNode.id} step={run?.steps[selectedNode.id]}
 regenerate={scenes=>regenerate(run.id,selectedNode.id,scenes)}
 disabled={!!active||busy} Files={Files}/></>}
 {selectedNode.data.kind==='voice'&&<TakeFields value={selectedNode.data.voice||{alignment:"whisperx",speech:{provider:"piper",piperVoice:"darkman",speed:1,pause:.25,pronunciation:{}}}} change={v=>change('voice',v)} disabled={!!active} api={api}/>}
 {selectedNode.data.studio&&<StudioFields data={selectedNode.data} disabled={!!active} change={change}/>}
 {selectedNode.data.illustrate&&<p>Warstwy ilustracji i ustawienia postaci edytujesz w montażu po odsłuchu.</p>}
 {selectedNode.data.kind==='storyboard'&&!selectedNode.data.studio&&!selectedNode.data.illustrate&&<Board board={selectedNode.data.board||[]} disabled={!!active} change={v=>change('board',v)}
 sources={nodes.filter(n=>ports.outputs(n.data).some(type=>type==='image'||type==='video'))}/>}{selectedNode.data.kind==='media'&&<><label>Plik z dysku<input type="file" disabled={active||busy} accept=".png,.jpg,.jpeg,.webp,.mp4,.mov,.webm,.wav,.mp3,.m4a,.ogg,.flac,.srt,.json" onChange={importMedia}/></label><p className="subtle">Kopia trafia do studio-data na tym komputerze. Limity: obraz 30 MB, audio 200 MB, wideo 1 GB.</p>{selectedNode.data.asset&&<div className="step"><Files files={[{id:selectedNode.data.asset,type:selectedNode.data.assetType,format:selectedNode.data.assetName?.split('.').pop()||'plik',filename:selectedNode.data.assetName||'plik',url:'/api/media/'+selectedNode.data.asset}]}/></div>}</>}{selectedNode.data.kind==='file'&&<label>Plik TXT · do 12 000 znaków<input type="file" disabled={active} accept=".txt" onChange={async e=>{const f=e.target.files[0];if(!f)return;if(!f.name.endsWith('.txt')||f.size>48000)return setError('Wybierz mały plik TXT');const v=await f.text();if(v.length>12000)return setError('Za długi tekst');change('text',v)}}/></label>}{selectedNode.data.engine==='hyperframes'?<FilmFields data={selectedNode.data} disabled={active} change={change}/>:['brief','agent','video','image','condition','edit','file'].includes(selectedNode.data.kind)&&<label>{selectedNode.data.kind==='video'?'Tekst animacji':'Treść / prompt'}<textarea disabled={active} rows={5} value={selectedNode.data.text||''} onChange={e=>change('text',e.target.value)}/></label>}{selectedNode.data.kind==='agent'&&<label>Provider<select disabled={active} value={selectedNode.data.provider||'manual'} onChange={e=>change('provider',e.target.value)}><option value="manual">Manualny — tylko prompt</option><option value="claude">Claude Code CLI</option><option value="codex">Codex CLI</option></select></label>}{selectedNode.data.kind==='video'&&selectedNode.data.engine!=='hyperframes'&&<><label>Animacja<select disabled={active} value={selectedNode.data.animation||'slide'} onChange={e=>change('animation',e.target.value)}><option value="slide">Wjazd tekstu</option><option value="fade">Płynne pojawienie</option><option value="static">Statyczna plansza</option></select></label><div className="two"><label>Format<select disabled={active} value={selectedNode.data.format||'9:16'} onChange={e=>change('format',e.target.value)}><option>9:16</option><option>16:9</option><option>1:1</option></select></label><label>Sekundy<input type="number" min="1" max="30" disabled={active} value={selectedNode.data.duration??5} onChange={e=>change('duration',Number(e.target.value))}/></label></div><p className="subtle">MVP: lokalna animowana plansza 720p, 30 fps. Nie generuje scen AI.</p></>}{selectedNode.data.kind==='approval'&&<p className="subtle">Przerywa rzeczywiste wykonanie aż do Twojej decyzji.</p>}</>:<p className="subtle">Wybierz blok na płótnie.</p>}<section className="execution"><div className="section-title">WYKONANIE</div>{run?<><div className={`run-status ${run.status}`}>{run.status==='running'?<LoaderCircle className="spin" size={17}/>:run.status==='done'?<CheckCircle2 size={17}/>:<AlertCircle size={17}/>}<strong>{statusLabels[run.status]}</strong><small>{run.mode==='preview'?'Symulacja':'Tryb rzeczywisty'}</small></div><Progress r={run} total={run.total}/>{active&&<button className="secondary" onClick={()=>action(run.id,'cancel')}>Anuluj wykonanie</button>}{run.status==='waiting'&&<Approval key={run.id+run.waiting_node} run={run} decision={decision}/>}{run.error&&<p className="error-text">{run.error}</p>}{Object.entries(run.steps).map(([id,step])=><details key={id} className="step"><summary>{nodes.find(n=>n.id===id)?.data.label||id}<span>{stepLabels[step.state]}</span></summary>{step.input&&<pre>Wejście · {step.input}</pre>}{step.result?.note&&<p>{step.result.note}</p>}{step.result?.text&&<pre>{step.result.text}</pre>}{step.error&&<p className="error-text">{step.error}</p>}<Files files={ownFiles(id,step.result)}/></details>)}</>:<p className="subtle">Symuluj, aby sprawdzić kolejność, lub uruchom prawdziwe etapy.</p>}</section></aside>}</div></>:<section className="page"><div className="page-head"><div><h1>{view==='library'?'Zapisane workflow':'Integracje i narzędzia'}</h1><p>{view==='library'?'Projekty zapisane lokalnie w SQLite.':'Wykrywanie programów w PATH. Sama obecność CLI nie potwierdza autoryzacji.'}</p></div><button className="secondary" onClick={view==='library'?newProject:refresh}>{view==='library'?<Plus size={16}/>:<Settings2 size={16}/>} {view==='library'?'Nowy workflow':'Odśwież'}</button></div>{view==='library'?<div className="project-grid">{saved.length?saved.map(w=><button key={w.id} className="project-card" onClick={()=>load(w)}><Workflow size={30}/><h3>{w.name}</h3><span>{w.workflow.nodes.length} bloków · {new Date(w.updated*1000).toLocaleString('pl-PL')}</span><ArrowRight size={18}/></button>):<div className="empty">Brak zapisanych projektów. Zapisz pierwszy workflow w edytorze.</div>}</div>:<><div className="tools-grid integrations-grid"><ComfyStatus api={api}/>{tools.map(t=><IntegrationCard key={t.name} tool={t} version={toolVersions[t.name]} checkVersions={checkVersions}/>)}</div><div className="info-panel"><strong>Stan integracji</strong><p>Wykrywanie CLI nie sprawdza logowania ani działania. Wyniki konkretnych prób znajdziesz w Historii. Modele zewnętrzne wymagają każdorazowej zgody.</p></div></>}</section>}
 {(notice||error)&&<div className={`toast ${error?'error':''}`} role="status">{error?<AlertCircle size={18}/>:<CheckCircle2 size={18}/>}<span>{error||notice}</span><button className="quiet" onClick={()=>{setError('');setNotice('')}}>Zamknij</button></div>}
 {showExecute&&<div className="modal-backdrop"><div className="modal"><h2>Uruchomić workflow?</h2><p>Tryb rzeczywisty może uruchomić lokalne FFmpeg, HyperFrames lub wysłać prompt do lokalnego ComfyUI i zatrzyma się na blokach akceptacji. Zewnętrzni agenci są domyślnie wyłączeni.</p><label className="checkbox-row"><input type="checkbox" checked={allowAI} onChange={e=>setAllowAI(e.target.checked)}/> Zezwalam na przesłanie promptów i kontekstu do wybranych agentów Claude/Codex. Mogą wykorzystać limit planu lub generować koszty.</label><div className="modal-actions"><button className="secondary" onClick={()=>setShowExecute(false)}>Anuluj</button><button className="primary" onClick={()=>start('execute')}><Play size={16}/> Uruchom</button></div></div></div>}
 </main>
}
createRoot(document.getElementById('root')).render(<ReactFlowProvider><App/></ReactFlowProvider>);
