import {test} from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {animationStudio,styles} from './animationStudio.mjs'
import {portRules} from './ports.js'

test('2D template has typed inputs, a required audition and a vertical output',()=>{
  const spec=JSON.parse(readFileSync(new URL('../../backend/ports.json',import.meta.url)))
  const rules=portRules(spec)
  const {workflow:{nodes,edges}}=animationStudio((source,target,sourceHandle,targetHandle)=>
    ({source,target,sourceHandle,targetHandle}))
  assert.equal(Object.keys(styles).length,6)
  assert.equal(nodes[2].data.voice.speech.provider,'piper')
  assert.equal(nodes[2].data.voice.speech.piperVoice,'darkman')
  assert.equal(nodes[2].data.voice.alignment,'whisperx')
  assert.equal(nodes[1].data.studio.duration,30)
  assert.equal(nodes[5].data.reel.captionStyle.activeColor,'#ffff00')
  assert.equal(nodes[5].data.reel.resolution,1080)
  assert.equal(nodes[5].data.reel.format,'9:16')
  assert.ok(!nodes.some(n=>n.data.kind==='text_to_video'))
  for(const e of edges)assert.equal(rules.problem(nodes,edges.filter(x=>x!==e),e),null)
  assert.deepEqual([...rules.available(nodes,edges,'mp4')],['video'])
})
