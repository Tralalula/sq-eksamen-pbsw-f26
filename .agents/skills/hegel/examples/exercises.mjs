import * as h from '@hegeldev/hegel'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
const g = h.generators
const options = {testCases: 100, seed: 125, database: h.Database.disabled}
console.log(process.version, process.platform, process.arch, 'Hegel',
  JSON.parse(readFileSync('node_modules/@hegeldev/hegel/package.json')).version,
  'engine', h.engineVersion())


// A linked generator always chooses a valid positive offset below the total.
const page = g.composite(tc => {
  const count = tc.draw(g.integers({minValue:2,maxValue:50}))
  const skip = tc.draw(g.integers({minValue:1,maxValue:count-1}))
  const take = tc.draw(g.integers({minValue:1,maxValue:count}))
  return {count, skip, take}
})
let pages = 0, wrong = 0, partial = 0
await h.testAsync(async tc => {
  const {count, skip, take} = tc.draw(page)
  const source = Array.from({length:count}, (_,i)=>i)
  const expected = Math.min(take, count-skip)
  const actual = source.slice(skip, skip+take)
  assert.equal(actual.length, expected)
  const mutant = source.slice(0,take).slice(skip)
  if (mutant.length !== expected) wrong++
  if (expected < take) partial++
  tc.event(expected < take ? 'partial' : 'full')
  tc.target(skip, 'offset')
  pages++
}, options)
assert.ok(wrong && partial && partial < pages)
console.log({pages, partial, wrong})

// Every array is length three. Rejecting when the length is three aborts the run.
assert.throws(() => h.test(tc => {
  const a = tc.draw(g.arrays(g.booleans(), {minSize:3, maxSize:3}))
  tc.assume(a.length > 3)
}, options), e => {
  console.log(e.name, e.message.split(' —')[0])
  return e instanceof h.FailedHealthCheckError && e.message.includes("FilterTooMuch")
})

// Two clients read and write independent flags. AABB means A completes before B reads.
// An explicit finite schedule model separates overlap from data selection.
const schedules = ['AABB','BBAA','ABAB','BABA','ABBA','BAAB']
function exercise(order, maskA, maskB, merge) {
  const snapshot = {}
  let flags = 0
  for (const id of order) {
    if (!(id in snapshot)) snapshot[id] = flags
    else flags = (merge ? flags : snapshot[id]) | (id === 'A' ? maskA : maskB)
  }
  return flags
}
const counts = Object.fromEntries(schedules.map(s=>[s,0]))
h.test(tc=>{
  const [a,b] = tc.draw(g.arrays(g.integers({minValue:0,maxValue:7}),
    {unique:true,minSize:2,maxSize:2}))
  const want = (1<<a) | (1<<b)
  for (const s of schedules) {
    const old = exercise(s,1<<a,1<<b,false)
    const corrected = exercise(s,1<<a,1<<b,true)
    assert.equal(corrected,want)
    assert.equal(old === want, s === 'AABB' || s === 'BBAA')
    if (old !== want) counts[s]++
  }
},options)
assert.ok(counts.ABAB)
console.log('Lost updates by model order', counts)
