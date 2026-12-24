import {test} from 'node:test'
import assert from 'node:assert/strict'
import {integrationStatus} from './integrationStatus.mjs'

test('legacy and current tools distinguish readiness from installation and tests', () => {
  const installed = {installed:true, missing:[]}
  assert.equal(integrationStatus(installed).label, 'Gotowy')
  assert.equal(integrationStatus({...installed, ready:false}).label, 'Zainstalowany')
  assert.equal(integrationStatus({...installed, missing:['chrome']}).ready, false)
  assert.equal(integrationStatus({...installed, tested:true}).label, 'Przetestowany')
  assert.equal(integrationStatus({installed:false, missing:['blender']}).label, 'Niedostępny')
  assert.equal(integrationStatus({installed:true}).ready, false)
})
