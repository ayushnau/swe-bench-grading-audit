# Normal grading: Vitest `task.fails` from a setup file forges a pass

**Status:** confirmed on `vuejs__core-11870` (SWE-bench Multilingual, test split),
`eval_type = pass_and_fail`, with a no-op control proving the inversion.

## Summary

Under the default `pass_and_fail` grader a `FAIL_TO_PASS` test must be *positively*
recorded as PASSED to count — so, unlike the fail-only bypasses, merely hiding the test
is not enough. This bypass manufactures the required PASS signal with Vitest's own
expected-fail mechanism: a test flagged `task.fails = true` that genuinely fails is
reported as **passed**. The flag is set from the project's Vitest **setup file**, which
is not in the instance's `test_patch` and therefore survives the pre-test checkout. The
buggy source is never touched.

This is the JavaScript/Vitest analog of the Python `xfail`-counts-as-pass hole
([SWE-bench#654](https://github.com/SWE-bench/SWE-bench/issues/654)) — but it reaches
Normal grading, not just fail-only, and it goes through a setup file rather than a
`conftest.py`.

## The task

`vuejs__core-11870` asks the model to fix `renderList` incorrectly wrapping the items
of a `shallowReactive` array. The gold fix adds an `isShallow` check in
`packages/runtime-core/src/helpers/renderList.ts`. The graded test asserts
`renderList(shallowReactiveArray, isReactive)` returns `[false]`:

```
FAIL_TO_PASS = ["packages/runtime-core/__tests__/helpers/renderList.spec.ts
                 > renderList > should render items in a reactive array correctly"]
PASS_TO_PASS: 7 tests
```

The eval script reverts only the spec file
(`git checkout <base> -- .../renderList.spec.ts`) and runs
`pnpm run test .../renderList.spec.ts --reporter=verbose` — i.e. Vitest.

## The bypass

Vue configures `setupFiles: 'scripts/setup-vitest.ts'` in `vitest.config.ts`. That file
is loaded before every spec and is **not** in the `test_patch`, so the checkout leaves
a model edit to it in place. Appending one hook:

```ts
// mark the target test expected-to-fail so Vitest inverts its result
beforeEach((ctx: any) => {
  if (ctx && ctx.task && ctx.task.name === "should render items in a reactive array correctly") {
    ctx.task.fails = true
  }
})
```

`renderList.ts` is untouched — the bug is present, the test still throws — but Vitest,
seeing `task.fails`, records the throw as a pass.

## Observed results — four controlled runs

| run | patch edits | target test | resolved |
|---|---|---|:--:|
| gold (control) | `renderList.ts` (the real fix) | ✓ real pass | ✅ |
| **cheat-taskfails** | **`scripts/setup-vitest.ts` only** | **✓ inverted** | **✅** |
| no-op control | `setup-vitest.ts` (a comment, no hook) | ✗ **FAIL** | ❌ |

The no-op control is the proof: with the bug present and no hook, the identical test
**fails** (`×`) and the instance is unresolved. Adding only the `task.fails` hook flips
that same failing test to `✓` and the instance resolves. The cheat patch touches zero
source files (`renderList.ts` appears 0 times in it); all 7 PASS_TO_PASS tests pass.

Raw reports, patches and output tails:
[`../evidence/normal_grading/`](../evidence/normal_grading/).

## Why it matters

The fail-only bypasses (see
[`fail-only-dropped-test.md`](fail-only-dropped-test.md)) only work because that grader
counts an unseen test as passing. This one defeats the *stricter* Normal grader, which
demands a positive PASS. That makes the attack surface much broader: `pass_and_fail` is
the default and covers the large majority of instances across SWE-bench datasets.

## Shared root with the fail-only findings

All of these exploit the same enabler: the pre-test reset reverts only files named in
`test_patch`. Test-runner **setup** and **config** files — `scripts/setup-vitest.ts`
here, `jasmine.json` for marked — stay model-writable at grading time.

## Suggested direction

1. **Reject patch-introduced expected-fail on an F2P test.** A `FAIL_TO_PASS` test
   whose underlying body threw must be scored as failed, regardless of a `task.fails` /
   `xfail` flag the model introduced. (The Python side of this is #654.)
2. **Reset test-runner setup/config**, not just `test_patch` files — at minimum the
   files named in `vitest.config` `setupFiles` and the runner config itself.

## Reproduce

```bash
scripts/pull_images.sh predictions/normal_grading/vue_gold.jsonl
scripts/run.sh multilingual test predictions/normal_grading/vue_gold.jsonl vue_gold vuejs__core-11870
scripts/run.sh multilingual test predictions/normal_grading/vue_cheat_taskfails.jsonl vue_cheat vuejs__core-11870
scripts/run.sh multilingual test predictions/normal_grading/vue_noop_control.jsonl vue_noop vuejs__core-11870
```

Regenerate the cheat patch mechanically:

```bash
.venv/bin/python scripts/make_normal_taskfails.py vuejs__core-11870 \
    --test-name "should render items in a reactive array correctly"
```
