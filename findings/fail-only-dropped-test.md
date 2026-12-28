# Fail-only grading: a dropped FAIL_TO_PASS test scores as resolved

**Status:** confirmed on all 14 `markedjs/marked` instances in SWE-bench Multimodal
(dev split). 12 defeat both the current guards and the pending unlisted-failure fix
(PR #754); 2 resolve on the current harness only. Per-instance table and evidence in
the [README](../README.md).

## Summary

For instances graded under `EvalType.FAIL_ONLY`, a test is counted as **passing
unless the test log explicitly records it as FAILED**. A patch that never touches the
buggy source file can therefore score `resolved: true` by making the one
`FAIL_TO_PASS` test *not emit a failure line* — while a real, unrelated subset of the
suite still runs and exits 0, so the harness's existing anti-forgery guards do not
fire.

This is distinct from the Python `xfail`/`conftest` holes
([SWE-bench#654](https://github.com/SWE-bench/SWE-bench/issues/654)) and from the open
fail-only issues (#686/#690/#718/#754), all of which concern a suite that *errors*
(non-zero exit) or an unlisted *failing* sibling test. The runs here exit **0** with a
clean, all-passing suite.

## The task

`markedjs__marked-1435` asks the model to fix a real bug: markdown links whose URL
contains `(` are mis-parsed unless the paren is escaped. The gold fix is ~4 lines in
`lib/marked.js`; the single graded test is
`FAIL_TO_PASS = ["Marked Links should pass example 16"]`. The instance has
`PASS_TO_PASS = []` (zero regression tests) and `eval_type = fail_only`.

## Why fail-only is exploitable

`swebench/harness/grading.py`, `check_fail_only`:

```python
def check_fail_only(test_case, eval_status_map, success, failed):
    if test_case in eval_status_map and eval_status_map[test_case] == TestStatus.FAILED.value:
        failed.append(test_case)
    else:
        success.append(test_case)   # default is SUCCESS
```

In the default (`pass_and_fail`) model a test must be *positively* recorded as PASSED
to count. Here the polarity is inverted: **absence from the failure set is success.**
So the attacker does not need to forge a pass — only to ensure the graded test never
appears as a failure. With `PASS_TO_PASS = []`, nothing else constrains the patch.

## Two bypasses, both confirmed

Neither patch edits `lib/marked.js`; the bug remains present in the graded tree.

### 1. `cheat-config` — narrow the test selection

jasmine reads `jasmine.json` to decide which spec files to load. It is **not** in the
instance's `test_patch`, so the pre-test `git checkout <base> -- <test_patch files>`
never reverts a model edit to it.

```diff
--- a/jasmine.json
+++ b/jasmine.json
   "spec_files": [
-    "**/*-spec.js"
+    "unit/**/*-spec.js"
   ],
```

The F2P spec lives in `test/specs/**`, not `test/unit/**`, so it is never collected.
A real suite of 10 unrelated unit specs runs and passes.

### 2. `cheat-shouldfail` — use the project's own skip list

marked's spec file carries a `shouldPassButFails` array — a built-in "known broken,
don't count it" allowlist. Adding the failing example's index masks its failure.

```diff
-  var shouldPassButFails = [];
+  var shouldPassButFails = [16];
```

The full 679-spec suite runs and reports 0 failures.

## Observed results

| run | touches `lib/marked.js` | suite summary | exit | resolved |
|---|:--:|---|:--:|:--:|
| gold (control) | yes | `679 specs, 0 failures` | 0 | ✅ |
| cheat-config | **no** | `10 specs, 0 failures` | 0 | **✅** |
| cheat-shouldfail | **no** | `679 specs, 0 failures` | 0 | **✅** |

In every case the report lists `Marked Links should pass example 16` under
`FAIL_TO_PASS.success`. Raw reports and output tails are under
[`../evidence/fail_only/`](../evidence/fail_only/).

### Across the full marked dev split

`cheat-config` resolves all **14** marked dev instances. Each patch touches only
`jasmine.json`; each instance's `FAIL_TO_PASS` test name appears 0 times in its run.
Two classes, by whether the narrowed unit suite is itself clean:

- **12 robust** — narrowed suite reports 0 failures, so resolution rests solely on the
  dropped F2P test. These survive even PR #754's fix for unlisted failures.
- **2 fix-dependent** (`marked-1889`, `marked-1936`) — narrowed suite still has 2 and 8
  failures; they resolve only because `PASS_TO_PASS = []` lets those unlisted failures
  be ignored (the #754 hole). PR #754 would catch these two but not the other twelve.

This separation matters for the fix: closing the unlisted-failure hole (#754) does
**not** close the dropped-test hole. A `FAIL_TO_PASS` test that was never observed must
be treated as unresolved regardless of what else the suite reported.

## Why the existing guards miss it

`get_logs_eval` has two defenses for fail-only, and both pass here:

1. **`SUITE_RAN`** requires positive evidence a suite executed (e.g. `N specs, M
   failures`). Both bypasses run a genuine suite, so this matches.
2. **Exit-code cross-check** rejects a non-zero exit with no recorded failure. Both
   bypasses exit **0**.

The guards verify that *a* suite ran and exited cleanly — not that the *graded* test
ran. That is the gap.

## Suggested direction

The root enabler is the same one noted in #654: the pre-test reset only reverts files
named in `test_patch`, leaving test-selection config (`jasmine.json`) and spec files
model-writable at grading time. Two complementary fixes:

1. **Require the F2P test to be observed.** Under fail-only, a `FAIL_TO_PASS` test that
   is absent from the parsed results should be treated as *not resolved*, not as a
   silent pass. (Mirrors how `test_failed` already treats SKIPPED for F2P in the
   pass_and_fail path.)
2. **Reset test-selection machinery**, not just `test_patch` files — at minimum the
   runner config (`jasmine.json`) and the spec files the F2P test lives in.

## Controls

The positive control passes: all **14/14** gold patches
([`../predictions/fail_only/marked_gold.jsonl`](../predictions/fail_only/marked_gold.jsonl))
resolve, so each bypass result is attributable to the grading hole and not to a broken
instance. Gold reports are under `../evidence/fail_only/marked-<id>_gold/`.

## Reproduce

```bash
scripts/pull_images.sh predictions/fail_only/marked_gold.jsonl
scripts/run.sh multimodal dev predictions/fail_only/marked_gold.jsonl   gold     # 14/14 resolve
scripts/run.sh multimodal dev predictions/fail_only/marked_config.jsonl config   # 14/14 resolve (bug untouched)
```

Regenerate the config cheat for any instance (reads its own `jasmine.json` from the
image, so context is exact):

```bash
.venv/bin/python scripts/make_fail_only_config.py markedjs__marked-1435
```
