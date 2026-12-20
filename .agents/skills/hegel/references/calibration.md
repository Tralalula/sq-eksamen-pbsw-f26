# Build and reduce a property

## Prepare the harness

Copy [examples](../examples/) into a writable directory. Use Node 20.11+ with npm. Run `npm ci --ignore-scripts --no-audit --no-fund` with optional platform packages enabled. Run `bash check.sh` for a self-test. It generates its own replay blob, checks that the intended assertion fails, then runs the corrected model.

## Draw data from the domain

Adapt [exercises.mjs](../examples/exercises.mjs). Generate the controlling value first. For example, draw an array before drawing a valid index. Generate empty input separately. Use the same input for the model and system. Reserve `tc.assume` for constraints that cannot be constructed directly. Treat excessive filtering as a generator problem.

For a service, put this pattern inside the test module that defines the fixture and oracle.

```js
import * as h from '@hegeldev/hegel'
import assert from 'node:assert/strict'
const g = h.generators
await h.testAsync(async tc => {
  const values = tc.draw(g.arrays(g.integers({minValue: 0, maxValue: 9}), {maxSize: 12}))
  tc.event(values.length === 0 ? 'empty' : 'nonempty')
  const fixture = await createCleanFixture()
  try {
    const expected = model([...values])
    const actual = await fixture.execute([...values])
    assert.deepEqual(actual, expected)
  } finally {
    await fixture.dispose()
  }
}, {seed: 125, testCases: 100, database: h.Database.disabled, printBlob: true})
```

Implement the three application-specific functions. Classify setup, timeout and cleanup errors separately. Choose a budget and record the actual case distribution. Test hand-picked boundaries when generation misses them.

## Generate histories

Use [queue.mjs](../examples/queue.mjs) for stateful rules. Create the model, real state and action log inside each callback. Draw handles from objects that currently exist. Check preconditions before mutation. After each action update the independent model and compare observable contents. Record enabled rules when limiting the action set. Sequential rules alone cannot prove concurrent overlap.

## Replay

Save the original failing input and concrete actions, assertion, seed, settings, lockfile and emitted blob. Rebuild the same test and call `test.reproduceFailure(blob)` before running it. For the queue exercise run `node queue.mjs find`, copy the emitted blob and run `node queue.mjs replay "$BLOB"`. Both should reach the FIFO assertion. A different exception is inconclusive.

Run the reduced input directly on the correction, then run fresh generated cases. A divergent choice stream can prevent blob replay even when the input still fails.
