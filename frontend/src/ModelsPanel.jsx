import React from 'react'
import {Connection,useComfyStatus} from './ComfyStatus.jsx'

const tasks = {
  text_to_image:'Text-to-Image',
  image_to_video:'Image-to-Video',
  text_to_video:'Text-to-Video',
}
const folders = {
  checkpoints:'Checkpointy',
  diffusion_models:'Modele dyfuzji',
  vae:'VAE',
  text_encoders:'Enkodery tekstu',
  loras:'LoRA',
  clip_vision:'Enkodery obrazu',
}
const presence = {installed:'Zainstalowany', missing:'Brak pliku', unverified:'Niezweryfikowany'}
const compatibility = {compatible:'Zgodny ze Studio', unverified:'Zgodność niezweryfikowana', incompatible:'Poza obsługą Studio'}

function ModelRow({model}) {
  return <li>
    <strong>{model.name}</strong> · {presence[model.presence]} · {compatibility[model.compatibility]}
    <div>{model.estimateGiB} GiB (szacunek){model.fitsMemory===false && ' · poniżej szacowanego wolnego VRAM'} · {model.license}</div>
    {model.recommendation && <div>
      {model.recommendation==='installed' ? 'Polecany dla dostępnego GPU' : 'Pasuje do GPU · opcja do ręcznej instalacji'}
      {model.profile && ' · '+model.profile.width+' × '+model.profile.height}
    </div>}
    <div>
      {model.workflowUrl ? <a href={model.workflowUrl} target="_blank" rel="noreferrer">{model.workflow}</a> : model.workflow}
      {' · '}<a href={model.source} target="_blank" rel="noreferrer">Oficjalne źródło</a>
    </div>
    {model.dependencies.length>0&&<details>
      <summary>Pliki wymagane przez workflow ComfyUI</summary>
      <ul>{model.dependencies.map(file => <li key={file.filename}>{file.filename} · {presence[file.presence]}</li>)}</ul>
    </details>}
  </li>
}

export default function ModelsPanel({api}) {
  const connection = useComfyStatus(api,'/api/model-manager')
  const info = connection.status
  return <section className="info-panel models-panel">
    <h2>Modele ComfyUI</h2>
    <Connection {...connection}/>
    {info?.registry && <>
      <p>{info.freeVramBytes==null ? 'Wolny VRAM serwera nieznany' :
        'Wolny VRAM serwera · '+(info.freeVramBytes/2**30).toFixed(1)+' GiB'}
        {' · '}Szacunki zależą od rozdzielczości i konfiguracji. Zgodność opiera się na nazwach plików i profilu workflow.</p>
      {Object.entries(tasks).map(([task,label])=>{
        const models=info.registry.filter(model=>model.task===task || model.videoTasks?.includes(task))
        return <details key={task} open={task==='text_to_image'}>
          <summary>{label} · {models.length}</summary>
          <ul className="model-list">{models.map(model=><ModelRow key={model.filename} model={model}/>)}</ul>
        </details>
      })}
      <details>
        <summary>Pliki wykryte na serwerze</summary>
        {Object.entries(folders).map(([key,label])=>{
          const files=info.inventory[key]
          return <details key={key}>
            <summary>{label} · {files==null?'Niezweryfikowane':files.length}</summary>
            {files?.length>0 && <ul className="model-list">{files.map(file=>
              <li key={file}>{file} · Zainstalowany</li>)}</ul>}
          </details>
        })}
      </details>
    </>}
  </section>
}
