import {test} from 'node:test'
import assert from 'node:assert/strict'
import {productionScenes, attachAudio, reelWorkflow} from './smartReel.mjs'

test('one-click production builds a named workflow without an approval gate',()=>{
  const args = {name:'Jesień',data:{fps:24,voice:'pl-PL',format:'9:16',resolution:720},
    scenes:[{text:'Liść',duration:5}],style:'Natural light',production:'fast',audio:{},automatic:true}
  const edge = (source,target,sourceHandle,targetHandle)=>({source,target,sourceHandle,targetHandle})
  const auto = reelWorkflow(args,edge)
  assert.equal(auto.name,'Jesień')
  assert.deepEqual(auto.nodes.map(n=>n.data.kind),['storyboard','scene_generator','reel','output'])
  assert.deepEqual(auto.edges[0],edge('reel0','reel2','json','json'))
  assert.ok(auto.edges.every(e=>auto.nodes.some(n=>n.id===e.source)&&auto.nodes.some(n=>n.id===e.target)))
  assert.equal(auto.nodes[2].data.reel.showTitles,false)
  assert.equal(auto.nodes[1].data.sceneGenerator.autoCheck,true)
  const manual = reelWorkflow({...args,automatic:false},edge)
  assert.equal(manual.nodes[1].data.kind,'approval')
})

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
