import React from 'react'

const severity = {error:'Błąd',warning:'Ostrzeżenie',info:'Informacja'}
const fixes = {fit_captions:'Dopasuj napisy',lower_audio:'Obniż głośność sceny'}

export default function QualityReport({report,navigate,fix}) {
  if(!report?.scenes?.length) return null
  const {error=0,warning=0,info=0} = report.counts || {}
  return <details className="quality-report" open={!!fix}>
    <summary>Kontrola techniczna · {error} błędów · {warning} ostrzeżeń · {info} informacji</summary>
    <p>Oceń osobno trafność obrazów, rytm montażu i naturalność lektora w podglądzie filmu.</p>
    {!error&&!warning&&!info&&<p>Kontrola zakończona bez uwag.</p>}
    {report.scenes.filter(row=>row.findings.length).map(row=><section key={row.scene}>
      <strong>Scena {row.index} · {row.scene}</strong>
      <ul>{row.findings.map((item,index)=><li key={item.code+index}>
        <span className="quality-severity" data-level={item.severity}>{severity[item.severity]}</span>
        {' '}{item.message} {item.action}
        {item.start!=null&&<small> · {item.start.toFixed(2)}–{item.end.toFixed(2)} s</small>}
        {navigate&&<button type="button" className="quiet"
          onClick={()=>navigate(row,item.start || 0)}>Przejdź do sceny</button>}
        {fix&&fixes[item.fix]&&<button type="button" className="secondary"
          onClick={()=>fix(item.fix)}>{fixes[item.fix]}</button>}
      </li>)}</ul>
    </section>)}
  </details>
}
