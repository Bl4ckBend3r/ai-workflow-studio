// Mirrors backend/ports.py. The table itself comes from backend/ports.json.
export function portRules(spec){
 const inputs=d=>spec.blocks[d.kind]?.in||[]
 const outputs=d=>d.kind==='media'?(d.assetType?[d.assetType]:[]):spec.blocks[d.kind]?.out||[]
 const compatible=(s,t)=>t==='any'||s===t||!!spec.converts[s]?.includes(t)
 const data=(nodes,id)=>nodes.find(n=>n.id===id)?.data
 // Returns [source port, target port] or null. Older edges have no handles.
 function resolve(nodes,e){
  const a=data(nodes,e.source),b=data(nodes,e.target)
  if(!a||!b)return null
  const outs=outputs(a).filter(s=>!e.sourceHandle||s===e.sourceHandle),ins=inputs(b).filter(t=>!e.targetHandle||t===e.targetHandle)
  for(const s of outs)for(const t of ins)if(s!=='any'&&(t===s||t==='any'))return [s,t]
  for(const s of outs)for(const t of ins)if(s==='any'||compatible(s,t))return [s,t]
  return null
 }
 // Types a block can really deliver; pass-through blocks forward what they receive.
 function available(nodes,edges,id,seen=[]){
  const d=data(nodes,id),out=d?outputs(d):[]
  if(seen.includes(id))return new Set()
  const incoming=edges.filter(e=>e.target===id)
  if(out[0]==='any'){
   const types=new Set(incoming.flatMap(e=>[...carried(nodes,edges,e,[...seen,id])]))
   return types.size?types:new Set(['text'])
  }
  const types=new Set(out)
  if(d?.kind==='edit'&&!incoming.some(e=>resolve(nodes,e)?.[1]==='video'))types.delete('video')
  return types
 }
 function carried(nodes,edges,e,seen=[]){
  const link=resolve(nodes,e)
  if(!link)return new Set()
  const types=available(nodes,edges,e.source,seen)
  if(link[0]==='any')return types
  return new Set([...types].filter(t=>t===link[0]||(t==='text'&&link[1]==='any')))
 }
 function problem(nodes,edges,e){
  if(e.source===e.target)return 'Blok nie może łączyć się sam ze sobą'
  const link=resolve(nodes,e)
  if(!link)return 'Niezgodne typy portów'
  const reached=new Set([e.target])
  for(let i=0;i<nodes.length;i++)for(const x of edges)if(reached.has(x.source))reached.add(x.target)
  if(reached.has(e.source))return 'Połączenie tworzy cykl'
  if(edges.some(x=>x.source===e.source&&x.target===e.target&&String(resolve(nodes,x))===String(link)))return 'Takie połączenie już istnieje'
  const types=[...available(nodes,edges,e.source)].filter(t=>link[0]==='any'||t===link[0])
  if(!types.some(t=>compatible(t,link[1])))return 'Poprzedni blok nie dostarcza typu: '+(spec.types[link[1]]?.label||link[1])
  return null
 }
 // Main type shown on an edge; text accompanying media through "any" ports is secondary.
 function edgeType(nodes,edges,e){
  const link=resolve(nodes,e)
  if(!link)return null
  if(link[0]!=='any')return link[0]
  const types=[...carried(nodes,edges,e)]
  return types.find(t=>t===link[1])||types.find(t=>t!=='text')||types[0]||null
 }
 return {inputs,outputs,compatible,resolve,available,problem,edgeType}
}
