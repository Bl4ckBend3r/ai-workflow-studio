// Suggested times for words WhisperX could not place: the gap between the
// neighbouring timed words, split by letters. The user still listens and approves.
export function suggestTimes(check,duration){
 const rows=check?.observations||[]
 const words=(check?.script||'').normalize('NFC').split(/\s+/).filter(Boolean)
 const open=new Set((check?.unresolved||[]).filter(w=>w.reason!=='silence').map(w=>w.index))
 const timed=i=>Number.isFinite(rows[i]?.start)&&Number.isFinite(rows[i]?.end)&&!open.has(i)
 const result={}
 for(let i=0;i<rows.length;i++){
  if(!open.has(i)||(i>0&&open.has(i-1)))continue
  let j=i
  while(open.has(j+1))j++
  const from=i>0&&timed(i-1)?rows[i-1].end:0
  const to=j+1<rows.length&&timed(j+1)?rows[j+1].start:duration
  const letters=k=>Math.max(1,(words[k]||'').replace(/[^\p{L}\p{N}]/gu,'').length)
  let total=0
  for(let k=i;k<=j;k++)total+=letters(k)
  let at=from
  for(let k=i;k<=j;k++){
   const end=Math.min(to,at+(to-from)*letters(k)/total)
   const round=v=>Math.round(v*100)/100
   // Keep 10 ms clear of the neighbours, as the backend rejects overlaps.
   const start=round(Math.min(at+.01,end)),stop=round(Math.max(start+.01,end-.01))
   if(stop<=to&&stop>start)result[k]={index:k,start,end:stop}
   at=end
  }
  i=j
 }
 return result
}
