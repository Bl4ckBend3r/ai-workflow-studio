import test from 'node:test'
import assert from 'node:assert/strict'
import {suggestTimes} from './speechHints.mjs'

test('fills unresolved words inside the gap between timed neighbours',()=>{
 const check={script:'Jak pszczoły robią miód? Wszystko',
  observations:[{start:0,end:.34},{start:.4,end:1.05},{start:1.15,end:2.11},{reason:'confidence'},{start:3.16,end:3.58}],
  unresolved:[{index:3,text:'miód?',reason:'confidence'}]}
 assert.deepEqual(suggestTimes(check,5.7),{3:{index:3,start:2.12,end:3.15}})
})

test('splits a run of words by letters and skips silence',()=>{
 const check={script:'a bbb cc',observations:[{start:0,end:1},{reason:'boundary'},{reason:'silence'}],
  unresolved:[{index:1,text:'bbb',reason:'boundary'},{index:2,text:'cc',reason:'silence'}]}
 const hints=suggestTimes(check,3)
 assert.deepEqual(Object.keys(hints),['1'])
 assert.ok(hints[1].start>=1&&hints[1].end<=3)
 const run={script:'a bbb c d',observations:[{start:0,end:1},{reason:'boundary'},{reason:'confidence'},{start:3,end:3.5}],
  unresolved:[{index:1,text:'bbb',reason:'boundary'},{index:2,text:'c',reason:'confidence'}]}
 const both=suggestTimes(run,4)
 assert.ok(both[1].end<=both[2].start&&both[2].end<=3)
 assert.ok(both[1].end-both[1].start>both[2].end-both[2].start)
})
