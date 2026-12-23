import test from 'node:test'
import assert from 'node:assert/strict'
import {layerEnd,moveLayer,readSrt,splitLayer} from './timeline.mjs'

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
