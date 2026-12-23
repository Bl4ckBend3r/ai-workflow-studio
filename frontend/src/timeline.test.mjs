import test from 'node:test'
import assert from 'node:assert/strict'
import {layerEnd,layerPose,moveLayer,readSrt,restoreSceneLayers,splitLayer} from './timeline.mjs'

test('drag and trim respect scene and source bounds',()=>{
  const layer = {start:1,end:3,offset:1,role:'video'}
  assert.deepEqual(moveLayer(layer,'move',10,5,3,.25,6),{...layer,start:3,end:5})
  const trimmed = moveLayer(layer,'start',.49,5,3,.25,6)
  assert.equal(trimmed.start,1.5)
  assert.equal(trimmed.offset,1.5)
  assert.equal(moveLayer(layer,'end',8,5,3,.25,3).end,3)
  assert.equal(layerEnd({...layer,end:null},5,3),3)
})

test('split preserves source time and external fades',()=>{
  const [left,right] = splitLayer({role:'voice',start:1,offset:.5,fadeIn:.25,fadeOut:.25},2,3,.25)
  assert.deepEqual([left.end,left.fadeOut,right.start,right.offset,right.end,right.fadeIn,right.fadeOut],
    [2,0,2,1.5,3,0,.25])
  assert.equal(splitLayer({role:'video',start:0},.1,1,.25),undefined)
})

test('caption preview reads multiline SRT text and timestamps',()=>{
  assert.deepEqual(readSrt('1\r\n00:00:00,250 --> 00:01:00,500\r\nPierwsza\r\nDruga'),
    [{start:.25,end:60.5,text:'Pierwsza\nDruga'}])
})

test('scene restore replaces local layers and keeps other edits',()=>{
  const other = {scene:2,role:'caption',text:'Unchanged'}
  const old = [{scene:1,role:'image',start:0}]
  assert.deepEqual(restoreSceneLayers([{scene:1,role:'video'},other],1,old),[...old,other])
})

test('playhead evaluates per-clip position, rotation and opacity',()=>{
  const layer = {start:1,transform:{rotation:10},motion:{keyframes:[
    {at:0,rotation:0,opacity:1},{at:1,rotation:90,opacity:.5},
  ]}}
  assert.deepEqual(layerPose(layer,2,3),{translate:'0% 0%',scale:1,rotate:'55deg',opacity:.75})
})
