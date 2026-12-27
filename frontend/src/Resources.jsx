import React, {useEffect,useState} from 'react'

export function BudgetFields({budget,change}) {
  return <details>
    <summary>Budżet modeli</summary>
    <div className="two">{[['maxRequests','Liczba zapytań',1000],['maxTokens','Tokeny',10000000]]
      .map(([key,title,max])=><label key={key}>{title}
        <input type="number" step="1" min="0" max={max} placeholder="Bez limitu"
          value={budget?.[key] ?? ''} onChange={event=>change({...budget,
            [key]:event.target.value===''?null:event.target.valueAsNumber})}/>
      </label>)}</div>
    <p className="subtle">Limity dotyczą jednego wykonania lub planowania. CLI sprawdza budżet przed zapytaniem.</p>
  </details>
}

function Tokens({calls,field}) {
  const total = type=>calls.reduce((sum,call)=>sum+(call[field+'Type']===type?call[field]:0),0)
  const missing = calls.filter(call=>call[field+'Type']==='unavailable').length
  const exact = total('exact'), estimated = total('estimated')
  const parts = []
  if(calls.some(call=>call[field+'Type']==='exact')) parts.push(exact+' dokładnych')
  if(estimated) parts.push('≈'+estimated)
  if(missing) parts.push('brak danych ×'+missing)
  return parts.join(' + ') || '0'
}

export function Usage({records}) {
  const valid = records.filter(record=>record.resources)
  if(!valid.length)return <small>Brak danych o zużyciu</small>
  const calls = valid.flatMap(record=>record.resources.calls)
  const sum = key=>valid.reduce((n,record)=>n+(record.resources[key] || 0),0)
  const cache = key=>valid.reduce((n,record)=>n+(record.resources.cache[key] || 0),0)
  const avoided = [['planner','planowanie'],['voice','lektor'],['agent','agent'],['gpu','GPU'],['scene','sceny']]
    .filter(([key])=>cache(key)).map(([key,label])=>label+' '+cache(key))
  return <div className="resource-summary">
    <p>Zapytania LLM {calls.length} · zadania GPU {sum('gpuSeconds').toFixed(2)} s · render {sum('renderSeconds').toFixed(2)} s</p>
    {Array.from(new Set(calls.map(call=>call.provider))).map(provider=>{
      const selected = calls.filter(call=>call.provider===provider)
      return <p key={provider}>{provider} · {selected.length} zapytań · wejście <Tokens calls={selected} field="input"/>
        {' · wyjście '}<Tokens calls={selected} field="output"/></p>
    })}
    {avoided.length>0&&<p>Oszczędzone operacje · {avoided.join(' · ')}
      {sum('savedTokensEstimate')>0&&<> · ≈{sum('savedTokensEstimate')} tokenów</>}</p>}
    {valid.length!==records.length&&<small>Starsze wykonania bez pomiarów pominięto.</small>}
  </div>
}

export default function Resources({runs,api}) {
  const [plans,setPlans]=useState([])
  const [error,setError]=useState('')
  useEffect(()=>{
    api('/api/resources/plans').then(setPlans).catch(error=>setError(error.message))
  },[api])
  const groups = new Map()
  for(const record of [...runs,...plans]){
    const key = record.resourceId || record.name
    if(!groups.has(key)) groups.set(key,[])
    groups.get(key).push(record)
  }
  return <details className="info-panel">
    <summary>Zużycie według workflow</summary>
    {error&&<p role="alert">{error}</p>}
    {[...groups].map(([key,records])=><section key={key}>
      <h3>{records[0].name}</h3>
      <Usage records={records}/>
      {records.filter(item=>item.provider).map(item=><details key={item.id}>
        <summary>Planowanie · {item.provider} · {new Date(item.started*1000).toLocaleString('pl-PL')}</summary>
        <Usage records={[item]}/>
      </details>)}
    </section>)}
  </details>
}
