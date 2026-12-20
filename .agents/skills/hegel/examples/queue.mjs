import * as h from '@hegeldev/hegel'
import assert from 'node:assert/strict'
const g = h.generators
const [mode = 'find', blob] = process.argv.slice(2)
assert.ok(['find', 'fixed', 'replay', 'replay-fixed'].includes(mode))
const fixed = mode.endsWith('fixed')
function consume(items, corrected) {
  if (corrected) items.shift()
  else items.pop()
}
// The explicit control remains usable even if replay diverges.
const control = [0,1]
consume(control,fixed)
assert.deepEqual(control, fixed ? [1] : [0])
console.log('enqueue 0, enqueue 1, dequeue leaves', control)
let callbacks = 0, shortest = Infinity, peak = 0
const test = new h.Hegel(tc => {
  callbacks++
  const state = {items: [], model: [], actions: []}
  h.stateful.run(tc, {
    rules: {
      enqueue: {weight: 3, apply(tc, s) {
        const value = tc.draw(g.integers({minValue: 0, maxValue: 3}), 'value')
        s.actions.push(['enqueue', value])
        s.items.push(value)
        s.model.push(value)
        peak = Math.max(peak, s.model.length)
      }},
      dequeue(tc, s) {
        tc.assume(s.model.length > 0) // before any mutation
        s.actions.push(['dequeue'])
        consume(s.items, fixed)
        s.model = s.model.slice(1)
      },
      reset(_tc, s) {
        s.actions.push(['reset'])
        s.items = []
        s.model = []
      }
    },
    invariants: {
      fifo: {alwaysCheck: true, check(_tc, s) {
        if (s.items.some((x, i) => s.model[i] !== x) && s.actions.length < shortest) {
          shortest = s.actions.length
          console.log('shorter mismatch', JSON.stringify(s))
        }
        assert.deepEqual(s.items, s.model, 'queue differs from FIFO reference')
      }}
    }
  }, state, {stepCount: 15})
}).settings({seed: 125, testCases: 100, database: h.Database.disabled, printBlob: true})
if (mode.startsWith('replay')) {
  assert.ok(blob)
  test.reproduceFailure(blob)
}
try {
  test.runSync()
  assert.equal(mode, 'fixed')
  console.log('PASS corrected queue')
} catch (error) {
  if (mode === 'replay-fixed' && error instanceof h.DidNotReproduceError) {
    console.log('DidNotReproduceError on corrected queue')
  } else if (!fixed && error instanceof assert.AssertionError &&
             error.message.startsWith('queue differs from FIFO reference')) {
    console.log('EXPECTED FIFO mismatch', error.actual, error.expected)
    process.exitCode = 1
  } else throw error
} finally {
  console.log({callbacks, peak})
}
