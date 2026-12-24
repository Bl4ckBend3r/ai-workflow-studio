import {test} from 'node:test'
import assert from 'node:assert/strict'
import {productionScenes, attachAudio} from './smartReel.mjs'

test('one chart, distinct layouts, no lost frames, selective motion and imported audio',()=>{
  const bars = [{label:'Ocean',value:97},{label:'Lód',value:3}]
  const plan = {scenes:Array.from({length:6},(_,i)=>({text:String(i),bars}))}
  const scenes = productionScenes(plan,{duration:31,fps:24},'auto','quality')
  assert.equal(scenes.reduce((n,s)=>n+Math.ceil(s.duration*24),0),744)
  assert.equal(scenes.filter(s=>s.visual.renderer==='blender').length,1)
  assert.equal(scenes.filter(s=>s.motionPrompt).length,1)
  assert.equal(scenes.filter(s=>s.visual.counter).length,1)
  const reel = {placements:[]}
  const nodes = [{data:{board:scenes}},{},{},{data:{reel}}]
  const edges = []
  const file = {asset:'a',name:'audio.wav',metadata:{format:{duration:6}}}
  attachAudio(nodes,edges,{music:file,effect:file},(...args)=>args)
  assert.equal(edges.length,2)
  assert.equal(reel.placements.length,3)
  assert.equal(reel.placements[1].offset,scenes[0].duration)
  assert.equal(reel.placements[2].role,'effect')
})
