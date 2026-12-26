import {test} from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {editorialReel,editorialLines} from './editorialReel.mjs'
import {portRules} from './ports.js'

const json=path=>JSON.parse(readFileSync(new URL(path,import.meta.url)))
const plain=(source,target,sourceHandle,targetHandle)=>({source,target,sourceHandle,targetHandle})

test('editorial template keeps the typed 2D pipeline and a 30 s vertical export',()=>{
  const rules=portRules(json('../../backend/ports.json'))
  const catalog=json('../../backend/editorial.json')
  const {workflow:{nodes,edges}}=editorialReel(plain)
  const byId=Object.fromEntries(nodes.map(n=>[n.id,n.data]))
  for(const e of edges)assert.equal(rules.problem(nodes,edges.filter(x=>x!==e),e),null)
  assert.deepEqual([...rules.available(nodes,edges,'mp4')],['video'])
  assert.equal(byId.script.studio.duration,30)
  assert.deepEqual([byId.take.voice.speech.provider,byId.take.voice.speech.style,byId.take.voice.speech.accent],['chatterbox','expressive','polish'])
  assert.equal(byId.script.studio.director.consent,false)
  assert.equal(byId.montage.reel.resolution,1080)
  assert.equal(byId.montage.reel.fps,24)
  assert.equal(new Set(editorialLines.map(l=>l[1])).size,6)
  for(const [,style] of editorialLines)assert.ok(catalog.styles[style],style)
})

test('exported workflow file matches the template',()=>{
  const file=json('../../workflows/editorial-motion-reel-30s.json')
  const {workflow}=editorialReel((a,b,sourceHandle,targetHandle)=>({id:[a,b,sourceHandle,targetHandle].join('-'),
    source:a,target:b,sourceHandle,targetHandle}))
  assert.deepEqual(file.nodes,workflow.nodes)
  assert.deepEqual(file.edges.map(({id,source,target,sourceHandle,targetHandle})=>({id,source,target,sourceHandle,targetHandle})),workflow.edges)
})
