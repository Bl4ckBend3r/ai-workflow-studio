import React,{useEffect,useMemo,useRef,useState,useCallback} from 'react';
import {createRoot} from 'react-dom/client';
import {ReactFlow,ReactFlowProvider,Background,Controls,MiniMap,Handle,Position,useNodesState,useEdgesState,addEdge,MarkerType} from '@xyflow/react';
import {Workflow,Plus,FileText,Sparkles,ShieldCheck,Film,Flag,Save,Play,Eye,Settings2,Download,Upload,FolderOpen,CheckCircle2,AlertCircle,LoaderCircle,ChevronDown,Trash2,ArrowRight,Monitor,Link2,PanelRightClose,ExternalLink} from 'lucide-react';
import '@xyflow/react/dist/style.css';
import './styles.css';

const kinds={
 movie:{title:'Generowanie wideo',description:'Szablony HyperFrames',icon:Film,color:'#77efbc'},
 file:{title:'Plik wejściowy',description:'Tekst UTF-8',icon:Upload,color:'#67c6eb'},
 image:{title:'Generowanie obrazów',description:'Plansza PNG · FFmpeg',icon:Film,color:'#f9a965'},
 audio:{title:'Generowanie dźwięku',description:'Melodia WAV · 4 s',icon:Play,color:'#75dfc7'},
 edit:{title:'Montaż',description:'Teksty lub 2–8 klipów',icon:Link2,color:'#addd87'},
 condition:{title:'Warunek',description:'Tekst zawiera frazę',icon:ChevronDown,color:'#eec26b'},
 transcribe:{title:'Transkrypcja',description:'Whisper · PL',icon:FileText,color:'#76bbee'},
 export:{title:'Eksport',description:'Dokument HTML lub TXT',icon:Download,color:'#a391ff'},
 brief:{title:'Dane wejściowe',description:'Brief i kontekst',icon:FileText,color:'#63a3ff'},agent:{title:'Generowanie tekstu',description:'Plan i scenariusz',icon:Sparkles,color:'#b58aff'},approval:{title:'Akceptacja',description:'Decyzja użytkownika',icon:ShieldCheck,color:'#eec26b'},video:{title:'Renderowanie',description:'Lokalny render FFmpeg',icon:Film,color:'#64d2c3'},output:{title:'Zapis rezultatu',description:'Wyniki workflow',icon:Flag,color:'#9bbfef'}};
const initial=[{id:'brief',position:{x:50,y:80},data:{kind:'brief',label:'Brief projektu',text:'15-sekundowa rolka edukacyjna o sztucznej inteligencji'}},{id:'agent',position:{x:355,y:80},data:{kind:'agent',label:'Scenariusz i storyboard',provider:'manual',text:'Przygotuj krótki storyboard i plan animacji.'}},{id:'approval',position:{x:660,y:80},data:{kind:'approval',label:'Akceptacja storyboardu'}},{id:'video',position:{x:355,y:300},data:{kind:'video',label:'Animacja tytułu',text:'Sztuczna inteligencja',animation:'slide',format:'9:16',duration:5}},{id:'output',position:{x:660,y:300},data:{kind:'output',label:'Eksport i kontrola'}}].map(n=>({...n,type:'studio'}));
const edge=(a,b)=>({id:`${a}-${b}`,source:a,target:b,type:'smoothstep',markerEnd:{type:MarkerType.ArrowClosed,color:'#60718e'},style:{stroke:'#60718e',strokeWidth:1.6}});
const initialEdges=[edge('brief','agent'),edge('agent','approval'),edge('approval','video'),edge('video','output')];
const statusLabels={cancelled:'Anulowano',queued:'W kolejce',running:'Uruchomiony',waiting:'Czeka na akceptację',done:'Zakończony',failed:'Błąd',rejected:'Odrzucony'};
const stepLabels={rejected:'Odrzucono',cancelled:'Anulowano',skipped:'Pominięto',running:'W trakcie',waiting:'Oczekuje',done:'Gotowe',failed:'Błąd'};
async function api(url,options={}){const r=await fetch(url,{...options,headers:{'Content-Type':'application/json',...options.headers}});if(!r.ok){const j=await r.json().catch(()=>({detail:r.statusText}));throw Error(typeof j.detail==='string'?j.detail:JSON.stringify(j.detail));}return r.json();}
function NodeView({data,selected}){const info=kinds[data.kind]||kinds.brief;const Icon=info.icon;return <div className={`node-card ${selected?'selected':''}`} style={{'--node-color':info.color}}><Handle type="target" position={Position.Left} className="port"/><div className="node-top"><div className="node-icon"><Icon size={18}/></div><div><div className="node-kind">{info.title}</div><strong>{data.label||info.title}</strong></div><span className={`status-dot ${data.status||''}`}/></div><div className="node-desc">{data.kind==='agent'?`Provider: ${data.provider||'manual'}`:data.kind==='video'?`${data.format||'9:16'} · ${data.duration||5}s · ${data.animation||'slide'}`:info.description}</div>{data.status&&<div className="node-result">{stepLabels[data.status]||data.status}</div>}<Handle type="source" position={Position.Right} className="port"/></div>}
const nodeTypes={studio:NodeView};
const normalize=(wf)=>({nodes:wf.nodes.map(n=>({...n,type:'studio',data:{...n.data}})),edges:wf.edges.map(e=>({...edge(e.source,e.target),id:e.id||`${e.source}-${e.target}`}))});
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
 const [data,set]=useState(preset),[topic,title]=useState('Poranek')
 const missing=['hyperframes','node','ffmpeg','ffprobe'].filter(k=>!tools.some(t=>t.name===k&&t.installed))
 const valid=topic.trim()&&data.text.trim().split('\n').length===data.scenes&&data.text.trim().split('\n').every(l=>l.trim()&&l.length<=90)&&data.duration>=data.scenes
 function open(e){
  e.preventDefault()
  const nodes=[{kind:'brief',label:'Temat filmu',text:topic},{kind:'approval',label:'Akceptacja scen'},{kind:'video',label:'Render HyperFrames',...data},{kind:'output',label:'Wynik'}].map((data,i)=>({id:'s'+i,position:{x:i*270,y:80},data}))
  load({name:topic,id:null,workflow:{nodes,edges:nodes.slice(1).map((n,i)=>edge('s'+i,n.id))}})
 }
 return <section className="page"><h1>Kreator filmów</h1><form className="wizard" onSubmit={open}>
 <div className="tool-card"><label>Temat filmu<input required maxLength={100} value={topic} onChange={e=>title(e.target.value)}/></label>
 <FilmFields data={data} change={(k,v)=>set({...data,[k]:v})}/></div>
 <div><div className={'sample '+(data.style==='Noc'?'':'dawn')}><small>01 / {data.scenes} · Szkic</small><h2>{data.text.split('\n')[0]}</h2></div>
 <h2>HyperFrames</h2><p>{missing.length?'Brakuje w PATH · '+missing.join(', '):'Wykryto CLI. Render wymaga lokalnego Chrome i HYPERFRAMES_BROWSER_PATH.'}</p>
 <p>HyperFrames: 2D, Motion Graphics, typografia, infografika, paralaksa 2.5D i izometria. Modelowanie 3D i sceny AI wymagają dodatkowych silników.</p>
 {!valid&&<p className="error-text">Sprawdź temat, liczbę i długość linii oraz minimum sekundę na scenę.</p>}
 <button disabled={!valid||active} className="primary">Otwórz w edytorze <ArrowRight size={16}/></button></div></form></section>
}
function Results({runs}){
 const items=runs.filter(r=>r.mode==='execute'&&Object.values(r.steps).some(s=>s.result?.url))
 return <section className="page"><div className="page-head"><h1>Rezultaty</h1>{items.length>0&&<a className="secondary" href="/api/archive">Wszystkie wyniki ZIP</a>}</div>
 {!items.length&&<div className="empty">Brak plików. Uruchom workflow w trybie rzeczywistym.</div>}
 {items.map(r=><article key={r.id}><h2>{r.name} · {statusLabels[r.status]}</h2>
 <a href={'/api/archive?project=true&run_id='+r.id}>Pobierz projekt ZIP</a>
 <div className="project-grid files">{Object.entries(r.steps).map(([id,{result:f}])=>{
 if(!f?.url)return null
 const ext=f.filename.split('.').pop(),v=f.metadata?.streams?.[0]
 return <div key={id} className="tool-card"><strong>{id} · {ext.toUpperCase()}</strong>
 <p>{f.size.toLocaleString('pl-PL')} B {v&&v.width+' × '+v.height} · {new Date(f.created*1000).toLocaleString('pl-PL')}</p>
 {ext==='mp4'?<video controls preload="metadata" src={f.url}/>:ext==='png'?<img src={f.url}/>:ext==='wav'?<audio controls src={f.url}/>:ext==='html'?<iframe title="Podgląd dokumentu" sandbox="" src={f.url}/>:<pre>{f.text}</pre>}
 <a download={f.filename} href={f.url}>Pobierz {f.filename}</a></div>
 })}</div></article>)}</section>
}
const pages={dashboard:'Dashboard',library:'Projekty',editor:'Edytor workflow',wizard:'Kreator filmów',results:'Rezultaty',tools:'Integracje',system:'Narzędzia i modele',history:'Historia',settings:'Ustawienia'}
function Progress({r,total}){
 const count=Object.values(r.steps).filter(x=>['done','skipped'].includes(x.state)).length
 return <div><progress value={count} max={total}/> <small>{count} / {total} etapów</small></div>
}
function Review({run}){
 const step=run.steps[run.waiting_node]
 return <div className="review"><strong>Do akceptacji</strong><pre>{step?.result?.text}</pre>
 {step?.review?.map((d,i)=><div key={i}><strong>{d.label} {d.engine}</strong><pre>{d.text}</pre></div>)}</div>
}
function History({runs,action}){
 return <section className="page"><h1>Historia</h1>{!runs.length&&<p>Brak uruchomień</p>}
 {runs.map(r=><article className="info-panel" key={r.id}>
 <div className="tool-title"><strong>{r.name} · {r.mode==='execute'?'Wykonanie':'Symulacja'}</strong>{statusLabels[r.status]}</div>
 <small>{new Date(r.started*1000).toLocaleString('pl-PL')}</small><Progress r={r} total={r.total}/>
 {r.error&&<p className="error-text">{r.error}</p>}
 <details><summary>Dziennik i dane etapów</summary>{r.events?.map(([t,status,pos],i)=><p key={i}>{new Date(t*1000).toLocaleTimeString()} · {statusLabels[status]} · {pos}/{r.total}</p>)}
 {Object.entries(r.steps).map(([id,s])=><pre key={id}>{id} · {stepLabels[s.state]}<br/>{s.result?.text}</pre>)}</details>
 {r.status==='waiting'&&<><Review run={r}/><button className="primary" onClick={()=>action(r.id,'decision',{approve:true})}>Zatwierdź {r.waiting_node}</button><button className="secondary" onClick={()=>action(r.id,'decision',{approve:false})}>Odrzuć</button></>}
 {r.status==='failed'&&<button className="secondary" onClick={()=>action(r.id,'retry')}>Wznów od błędu</button>}
 {['waiting','running','queued'].includes(r.status)&&<button className="secondary" onClick={()=>action(r.id,'cancel')}>Anuluj wykonanie</button>}
 </article>)}</section>
}
function Planner({load,active}){
 const [brief,set]=useState(''),[provider,pick]=useState('codex'),[plan,show]=useState(null),[error,fail]=useState(''),[busy,wait]=useState(false)
 async function propose(){
  if(!window.confirm('Przesłać opis do '+provider+'? CLI użyje Twojej konfiguracji i może naliczyć opłatę.'))return
  fail('');show(null);wait(true)
  try{show(await api('/api/propose',{method:'POST',body:JSON.stringify({provider,brief,consent:true})}))}catch(e){fail(e.message)}finally{wait(false)}
 }
 return <div className="info-panel"><h2>Zaproponuj workflow z opisu</h2>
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
 const refresh=()=>api('/api/package').then(update).catch(e=>fail(e.message))
 useEffect(()=>{api('/api/system').then(set).catch(e=>fail(e.message));refresh()},[])
 useEffect(()=>{if(job.status==='running'){const id=setInterval(refresh,500);return()=>clearInterval(id)}},[job.status])
 async function approve(name,question,callback){
  if(!confirm(question))return
  fail('')
  try{callback(await api('/api/'+name,{method:'POST',body:'{"approve":true}'}))}catch(e){fail(e.message)}
 }
 const pkg=info?.package
 return <section className="page"><h1>Narzędzia i modele</h1>{error&&<p className="error-text">{error}</p>}
 {info&&<><div className="tools-grid"><div className="tool-card"><h3>{info.os}</h3><p>{info.cpu} · {info.threads} wątków</p>RAM · {info.ram??'?'} GiB · Python {info.python}
 {info.gpus.map((g,i)=><p key={i}>{g.name} · VRAM {g.vram??'?'} GiB</p>)}</div>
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
 </section>
}
function App(){
 const [nodes,setNodes,onNodesChange]=useNodesState(initial),[edges,setEdges,onEdgesChange]=useEdgesState(initialEdges);
 const [name,setName]=useState('Moja pierwsza rolka'),[savedId,setSavedId]=useState(null),[selected,setSelected]=useState('brief'),[saved,setSaved]=useState([]),[tools,setTools]=useState([]),[view,setView]=useState(localStorage.startPage||'editor'),[run,setRun]=useState(null),[runId,setRunId]=useState(null),[notice,setNotice]=useState(''),[error,setError]=useState(''),[busy,setBusy]=useState(false),[allowAI,setAllowAI]=useState(false),[drawer,setDrawer]=useState(true),[showExecute,setShowExecute]=useState(false);
 const [runs,setRuns]=useState([])
 const fileRef=useRef(null);const selectedNode=nodes.find(x=>x.id===selected);const active=runId&&(!run||['queued','running','waiting'].includes(run.status));
 const workflow=useCallback(()=>({name:name.trim()||'Bez nazwy',nodes:nodes.map(({id,type,position,data})=>({id,type,position,data:{...data,status:undefined}})),edges:edges.map(({id,source,target})=>({id,source,target}))}),[name,nodes,edges]);
 const refresh=async()=>{try{const [w,t]=await Promise.all([api('/api/workflows'),api('/api/tools')]);setRuns(await api("/api/runs"));setSaved(w);setTools(t);}catch(e){setError('Backend niedostępny: '+e.message);}};
 const action=async(id,what,body={})=>{try{await api('/api/runs/'+id+'/'+what,{method:'POST',body:JSON.stringify(body)});await refresh()}catch(e){setError(e.message)}}
 useEffect(()=>{refresh();if(!['history','results','dashboard'].includes(view))return;const timer=setInterval(()=>api('/api/runs').then(setRuns).catch(e=>setError(e.message)),1500);return()=>clearInterval(timer)},[view]);
 useEffect(()=>{if(!runId)return;let live=true;async function poll(){try{const r=await api('/api/runs/'+runId);if(live)setRun(r);}catch(e){if(live){setError(e.message);setRunId(null);}}}poll();const timer=setInterval(poll,700);return()=>{live=false;clearInterval(timer)}},[runId]);
 const displayed=useMemo(()=>nodes.map(n=>({...n,data:{...n.data,status:run?.steps?.[n.id]?.state}})),[nodes,run]);
 function onConnect(c){
 const kind=id=>nodes.find(n=>n.id===id)?.data.kind
 const seen=new Set([c.target])
 for(let i=0;i<nodes.length;i++)for(const e of edges)if(seen.has(e.source))seen.add(e.target)
 if(seen.has(c.source)||['brief','file'].includes(kind(c.target))||kind(c.target)==='transcribe'&&!['video','audio'].includes(kind(c.source))||edges.some(e=>e.source===c.source&&e.target===c.target))return setError('Niezgodne porty, powtórzenie lub cykl')
 setEdges(prev=>addEdge(edge(c.source,c.target),prev))
 }
 function addNode(kind){const movie=kind==='movie';if(movie)kind='video';const id=crypto.randomUUID().slice(0,12);setNodes(old=>[...old,{id,type:'studio',position:{x:80+(old.length%3)*290,y:90+Math.floor(old.length/3)*205},data:{kind,label:movie?'Generowanie wideo':kinds[kind].title,text:'',...(movie?preset:kind==='agent'?{provider:'manual'}:kind==='video'?{animation:'slide',duration:5,format:'9:16'}:{})}}]);setSelected(id);setDrawer(true);}
 function change(key,value){if(active)return;setNodes(old=>old.map(n=>n.id===selected?{...n,data:{...n.data,[key]:value}}:n));}
 function remove(){if(!selected||active)return;setNodes(old=>old.filter(n=>n.id!==selected));setEdges(old=>old.filter(e=>e.source!==selected&&e.target!==selected));setSelected(null);}
 async function save(){setBusy(true);setError('');try{const result=await api(savedId?`/api/workflows/${savedId}`:'/api/workflows',{method:savedId?'PUT':'POST',body:JSON.stringify(workflow())});setSavedId(result.id);setNotice('Workflow zapisany lokalnie.');await refresh();}catch(e){setError(e.message)}finally{setBusy(false)}}
 function load(item){if(active){setError('Zakończ aktywne wykonanie przed zmianą projektu.');return}const w=normalize(item.workflow);setName(item.name);setSavedId(item.id);setNodes(w.nodes);setEdges(w.edges);setSelected(w.nodes[0]?.id||null);setRun(null);setRunId(null);setView('editor');setNotice('')}
 function newProject(){if(active)return;if(!window.confirm('Utworzyć nowy workflow? Niezapisane zmiany zostaną utracone.'))return;setSavedId(null);setName('Nowy workflow');setNodes([{...initial[0],position:{x:100,y:100},data:{kind:'brief',label:'Brief projektu',text:''}}]);setEdges([]);setSelected('brief');setRun(null);setRunId(null);setView('editor')}
 async function start(mode){setBusy(true);setError('');setRun(null);setRunId(null);setShowExecute(false);try{const r=await api('/api/runs',{method:'POST',body:JSON.stringify({workflow:workflow(),mode,allow_external_ai:mode==='execute'&&allowAI})});setRunId(r.id);setDrawer(true);setNotice('');}catch(e){setError(e.message)}finally{setBusy(false)}}
 async function decision(approve){try{await api(`/api/runs/${runId}/decision`,{method:'POST',body:JSON.stringify({approve})});setNotice(approve?'Etap zaakceptowany.':'Wykonanie odrzucone.');}catch(e){setError(e.message)}}
 function exportJSON(){const b=new Blob([JSON.stringify(workflow(),null,2)],{type:'application/json'});const url=URL.createObjectURL(b);const link=document.createElement('a');link.href=url;link.download='workflow.json';link.click();URL.revokeObjectURL(url)}
 async function importJSON(e){const f=e.target.files?.[0];if(!f)return;try{const data=JSON.parse(await f.text());if(!Array.isArray(data.nodes)||!Array.isArray(data.edges)||typeof data.name!=='string')throw Error('Nieprawidłowy plik workflow');if(data.nodes.length>100||data.edges.length>300||data.nodes.some(n=>!kinds[n.data?.kind]||typeof n.id!=='string'||!Number.isFinite(n.position?.x)||!Number.isFinite(n.position?.y)))throw Error('Nieobsługiwane bloki lub nieprawidłowe pozycje');await api('/api/validate',{method:'POST',body:JSON.stringify(data)});const wf=normalize(data);setNodes(wf.nodes);setEdges(wf.edges);setName(data.name);setSelected(wf.nodes[0]?.id);setSavedId(null);setRun(null);setRunId(null);setNotice('Zaimportowano workflow. Zapisz, aby zachować go lokalnie.')}catch(err){setError(err.message)}e.target.value=''}
 return <main className="app"><header className="topbar"><div className="brand"><div className="brand-mark"><Workflow size={25}/></div><div><strong>Workflow Studio</strong><small>LOKALNE STUDIO AI</small></div></div><nav>{Object.entries(pages).map(([k,v])=><button key={k} className={view===k?'active':''} onClick={()=>setView(k)}>{v}</button>)}</nav><div className="local"><span/> Lokalnie <small>0.2.0</small></div></header>
 {view==='system'?<SystemPage tools={tools}/>:view==='dashboard'?<section className="page"><h1>Dashboard</h1><div className="project-grid">{[['library',saved.length],['history',runs.length],['results',runs.flatMap(r=>Object.values(r.steps)).filter(s=>s.result?.url).length],['tools',tools.filter(t=>t.installed).length]].map(([k,n])=><button key={k} className="project-card" onClick={()=>setView(k)}>{pages[k]}<strong style={{fontSize:32}}>{n}</strong><ArrowRight/></button>)}</div><Planner load={load} active={active}/><h2>Nowy film</h2><button className="primary" onClick={()=>setView('wizard')}>Kreator filmów</button></section>:view==='settings'?<section className="page"><h1>Ustawienia</h1><label>Widok startowy<select defaultValue={localStorage.startPage||'editor'} onChange={e=>localStorage.startPage=e.target.value}>{Object.entries(pages).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select></label><p>Zgoda na zewnętrzne AI jest udzielana oddzielnie przy każdym uruchomieniu.</p></section>:view==='history'?<History runs={runs} action={action}/>:view==='wizard'?<Wizard load={load} tools={tools} active={active}/>:view==='results'?<Results runs={runs}/>:view==='editor'?<><div className="toolbar"><div className="project-name"><input aria-label="Nazwa workflow" value={name} onChange={e=>setName(e.target.value)} disabled={active}/><span>{savedId?'Zapisany projekt':'Nowy projekt'}</span></div><div className="toolbar-actions"><button className="quiet" disabled={active} onClick={newProject}><Plus size={16}/> Nowy</button><button className="quiet" onClick={exportJSON} title="Eksport JSON"><Download size={16}/></button><button className="quiet" disabled={active} onClick={()=>fileRef.current.click()} title="Import JSON"><Upload size={16}/></button><input ref={fileRef} hidden type="file" accept="application/json,.json" onChange={importJSON}/><button className="secondary" disabled={busy||active} onClick={save}><Save size={16}/> Zapisz</button><button className="secondary" disabled={busy||active} onClick={()=>start('preview')}><Eye size={16}/> Symuluj</button><button className="primary" disabled={busy||active} onClick={()=>(setAllowAI(false),setShowExecute(true))}><Play size={16} fill="currentColor"/> Uruchom</button></div></div><div className="editor-layout"><aside className="sidebar"><div className="section-title">BLOKI WORKFLOW</div><p className="subtle">Dodaj blok i połącz porty na płótnie.</p>{Object.entries(kinds).map(([id,k])=><button key={id} disabled={active} className="palette-item" onClick={()=>addNode(id)}><span className="palette-icon" style={{color:k.color,background:k.color+'18'}}><k.icon size={18}/></span><span><strong>{k.title}</strong><small>{k.description}</small></span><Plus size={15}/></button>)}<div className="sidebar-footer"><div className="section-title">NARZĘDZIA</div><div className="tool-summary"><Monitor size={15}/>{tools.filter(t=>t.installed).length}/{tools.length} wykrytych CLI</div><button className="inline-link" onClick={()=>{setView('tools');refresh()}}>Zarządzaj integracjami <ArrowRight size={14}/></button></div></aside><section className="canvas"><div className="canvas-title"><span><Link2 size={14}/> {nodes.length} bloków · {edges.length} połączeń</span><button className="quiet" title="Panel ustawień" onClick={()=>setDrawer(x=>!x)}><PanelRightClose size={17}/></button></div><ReactFlow nodes={displayed} edges={edges} onNodesChange={active?undefined:onNodesChange} onEdgesChange={active?undefined:onEdgesChange} onConnect={active?undefined:onConnect} nodesDraggable={!active} nodesConnectable={!active} elementsSelectable={!active} onNodeClick={(_,n)=>{setSelected(n.id);setDrawer(true)}} nodeTypes={nodeTypes} colorMode="dark" fitView fitViewOptions={{padding:.22}} minZoom={.25} maxZoom={2} deleteKeyCode={active?null:'Delete'}><Background gap={24} size={1} color="#293043"/><Controls showInteractive={false}/><MiniMap pannable zoomable nodeColor={n=>kinds[n.data.kind]?.color||'#64748b'} maskColor="#0d1119a8"/></ReactFlow><div className="canvas-hint">Połącz prawy port bloku z lewym portem kolejnego.</div></section>{drawer&&<aside className="inspector"><div className="section-title">USTAWIENIA BLOKU</div>{selectedNode?<><div className="inspector-heading"><div className="node-icon" style={{color:kinds[selectedNode.data.kind].color}}>{React.createElement(kinds[selectedNode.data.kind].icon,{size:20})}</div><div><strong>{kinds[selectedNode.data.kind].title}</strong><small>Konfiguracja</small></div><button className="quiet danger" onClick={remove} disabled={active} title="Usuń blok"><Trash2 size={16}/></button></div><label>Nazwa<input disabled={active} value={selectedNode.data.label||''} onChange={e=>change('label',e.target.value)}/></label>{selectedNode.data.kind==='export'&&<label>Format eksportu<select disabled={active} value={selectedNode.data.document?'html':'txt'} onChange={e=>change('document',e.target.value==='html')}><option value="txt">TXT</option><option value="html">Dokument HTML</option></select></label>}{selectedNode.data.kind==='edit'&&<p>Podłącz teksty albo 2–8 bloków wideo w kolejności montażu. Film wynikowy ma 1280 × 720 i 30 fps.</p>}{selectedNode.data.kind==='file'&&<label>Plik TXT · do 12 000 znaków<input type="file" disabled={active} accept=".txt" onChange={async e=>{const f=e.target.files[0];if(!f)return;if(!f.name.endsWith('.txt')||f.size>48000)return setError('Wybierz mały plik TXT');const v=await f.text();if(v.length>12000)return setError('Za długi tekst');change('text',v)}}/></label>}{selectedNode.data.engine==='hyperframes'?<FilmFields data={selectedNode.data} disabled={active} change={change}/>:['brief','agent','video','image','condition','edit','file'].includes(selectedNode.data.kind)&&<label>{selectedNode.data.kind==='video'?'Tekst animacji':'Treść / prompt'}<textarea disabled={active} rows={5} value={selectedNode.data.text||''} onChange={e=>change('text',e.target.value)}/></label>}{selectedNode.data.kind==='agent'&&<label>Provider<select disabled={active} value={selectedNode.data.provider||'manual'} onChange={e=>change('provider',e.target.value)}><option value="manual">Manualny — tylko prompt</option><option value="claude">Claude Code CLI</option><option value="codex">Codex CLI</option></select></label>}{selectedNode.data.kind==='video'&&selectedNode.data.engine!=='hyperframes'&&<><label>Animacja<select disabled={active} value={selectedNode.data.animation||'slide'} onChange={e=>change('animation',e.target.value)}><option value="slide">Wjazd tekstu</option><option value="fade">Płynne pojawienie</option><option value="static">Statyczna plansza</option></select></label><div className="two"><label>Format<select disabled={active} value={selectedNode.data.format||'9:16'} onChange={e=>change('format',e.target.value)}><option>9:16</option><option>16:9</option><option>1:1</option></select></label><label>Sekundy<input type="number" min="1" max="30" disabled={active} value={selectedNode.data.duration??5} onChange={e=>change('duration',Number(e.target.value))}/></label></div><p className="subtle">MVP: lokalna animowana plansza 720p, 30 fps. Nie generuje scen AI.</p></>}{selectedNode.data.kind==='approval'&&<p className="subtle">Przerywa rzeczywiste wykonanie aż do Twojej decyzji.</p>}</>:<p className="subtle">Wybierz blok na płótnie.</p>}<section className="execution"><div className="section-title">WYKONANIE</div>{run?<><div className={`run-status ${run.status}`}>{run.status==='running'?<LoaderCircle className="spin" size={17}/>:run.status==='done'?<CheckCircle2 size={17}/>:<AlertCircle size={17}/>}<strong>{statusLabels[run.status]}</strong><small>{run.mode==='preview'?'Symulacja':'Tryb rzeczywisty'}</small></div><Progress r={run} total={nodes.length}/>{active&&<button className="secondary" onClick={()=>action(run.id,'cancel')}>Anuluj wykonanie</button>}{run.status==='waiting'&&<div className="approval-actions"><Review run={run}/><p>Sprawdź poprzednie wyniki. Zatwierdź kontynuację?</p><button className="primary" onClick={()=>decision(true)}>Zatwierdź</button><button className="secondary" onClick={()=>decision(false)}>Odrzuć</button></div>}{run.error&&<p className="error-text">{run.error}</p>}{Object.entries(run.steps).map(([id,step])=><details key={id} className="step"><summary>{nodes.find(n=>n.id===id)?.data.label||id}<span>{stepLabels[step.state]}</span></summary>{step.input&&<pre>Wejście · {step.input}</pre>}{step.result?.note&&<p>{step.result.note}</p>}{step.result?.text&&<pre>{step.result.text}</pre>}{step.error&&<p className="error-text">{step.error}</p>}{step.result?.artifact&&<><video controls preload="metadata" src={step.result.artifact}/><a className="inline-link" href={step.result.artifact} download>Pobierz MP4 <Download size={14}/></a></>}</details>)}</>:<p className="subtle">Symuluj, aby sprawdzić kolejność, lub uruchom prawdziwe etapy.</p>}</section></aside>}</div></>:<section className="page"><div className="page-head"><div><h1>{view==='library'?'Zapisane workflow':'Integracje i narzędzia'}</h1><p>{view==='library'?'Projekty zapisane lokalnie w SQLite.':'Wykrywanie programów w PATH. Sama obecność CLI nie potwierdza autoryzacji.'}</p></div><button className="secondary" onClick={view==='library'?newProject:refresh}>{view==='library'?<Plus size={16}/>:<Settings2 size={16}/>} {view==='library'?'Nowy workflow':'Odśwież'}</button></div>{view==='library'?<div className="project-grid">{saved.length?saved.map(w=><button key={w.id} className="project-card" onClick={()=>load(w)}><Workflow size={30}/><h3>{w.name}</h3><span>{w.workflow.nodes.length} bloków · {new Date(w.updated*1000).toLocaleString('pl-PL')}</span><ArrowRight size={18}/></button>):<div className="empty">Brak zapisanych projektów. Zapisz pierwszy workflow w edytorze.</div>}</div>:<><div className="tools-grid">{tools.map(t=><div key={t.name} className="tool-card"><div className="tool-title"><strong>{t.name}</strong><span className={`tool-badge ${t.installed?'ok':''}`}>{t.installed?'Wykryty':'Brak'}</span></div><p>{t.capability}</p><p>{t.missing.length?'Brakuje · '+t.missing.join(', '):'Wykryto wymagane składniki'}</p><a href={t.source} target="_blank" rel="noreferrer">Oficjalna dokumentacja <ExternalLink size={14}/></a></div>)}</div><div className="info-panel"><strong>Stan integracji</strong><p>Wykrywanie CLI nie sprawdza logowania ani działania. Wyniki konkretnych prób znajdziesz w Historii. Modele zewnętrzne wymagają każdorazowej zgody.</p></div></>}</section>}
 {(notice||error)&&<div className={`toast ${error?'error':''}`} role="status">{error?<AlertCircle size={18}/>:<CheckCircle2 size={18}/>}<span>{error||notice}</span><button className="quiet" onClick={()=>{setError('');setNotice('')}}>Zamknij</button></div>}
 {showExecute&&<div className="modal-backdrop"><div className="modal"><h2>Uruchomić workflow?</h2><p>Tryb rzeczywisty może uruchomić lokalne FFmpeg lub HyperFrames i Chrome i zatrzyma się na blokach akceptacji. Zewnętrzni agenci są domyślnie wyłączeni.</p><label className="checkbox-row"><input type="checkbox" checked={allowAI} onChange={e=>setAllowAI(e.target.checked)}/> Zezwalam na przesłanie promptów i kontekstu do wybranych agentów Claude/Codex. Mogą wykorzystać limit planu lub generować koszty.</label><div className="modal-actions"><button className="secondary" onClick={()=>setShowExecute(false)}>Anuluj</button><button className="primary" onClick={()=>start('execute')}><Play size={16}/> Uruchom</button></div></div></div>}
 </main>
}
createRoot(document.getElementById('root')).render(<ReactFlowProvider><App/></ReactFlowProvider>);
