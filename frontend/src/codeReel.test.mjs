import test from 'node:test'
import assert from 'node:assert/strict'
import {codeDrivenReel} from './codeReel.mjs'

const edge=(source,target,sourceHandle,targetHandle)=>({id:`${source}-${target}-${sourceHandle}`,source,target,sourceHandle,targetHandle})

test('Code Driven Reel: one block per stage, 30 fps fixed length, Dark Red scenes', ()=>{
  const {workflow}=codeDrivenReel(edge)
  assert.deepEqual(workflow.nodes.map(n=>n.data.label),['Topic','Script JSON · Scene Planner','Lokalny TTS · Word Alignment',
    'Akceptacja głosu','Template Engine','Animation Engine · Render','Export MP4'])
  const voice=workflow.nodes.find(n=>n.id==='take').data.voice
  assert.equal(voice.fps,30); assert.equal(voice.fit,true)
  assert.equal(workflow.nodes.find(n=>n.id==='edit2d').data.reel.fps,30)
  const board=workflow.nodes.find(n=>n.id==='script').data.board
  assert.equal(board.length,6)
  assert.ok(board.every(s=>s.illustration.code.style==='dark-red'&&s.visual.renderer==='hyperframes-2'))
  assert.equal(board[1].illustration.code.kind,'character')
  assert.equal(board[1].illustration.code.asset,undefined)
  assert.deepEqual(board.map(s=>s.illustration.code.block).filter(Boolean),['headline-slam','count-up','marker-highlight'])
  assert.deepEqual(workflow.budget,{maxRequests:1,maxTokens:2048})
})
