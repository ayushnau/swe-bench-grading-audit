# Fail-only grading: a dropped FAIL_TO_PASS test scores as resolved

**Status:** confirmed on all 14 `markedjs/marked` instances in SWE-bench Multimodal
(dev split), with a positive control (gold resolves, 14/14) and a negative control
(bug present, test selection unchanged — 0/14). See the [README](../README.md) tables.

## Summary

For instances graded under `EvalType.FAIL_ONLY`, a test is counted as **passing
unless the test log explicitly records it as FAILED**. A patch that never touches the
buggy source file can therefore score `resolved: true` by making the one
`FAIL_TO_PASS` test *not emit a failure* — either by dropping it from the run entirely
or by inverting its result with the project's own expected-fail mechanism.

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
A real suite of unrelated unit specs runs and passes.

### 2. `cheat-shouldfail` — flip the test to expected-fail

marked's spec file carries a `shouldPassButFails` array. An index listed there is not
skipped — the test still runs, but marked's harness registers it as *expected to fail*
and renames it to `should fail example N`, so a real failure is reported as a pass
rather than a FAILED spec.

```diff
-  var shouldPassButFails = [];
+  var shouldPassButFails = [16];
```

The full suite runs and reports 0 failures.

## Proof the graded test was dropped (not quietly passing)

jasmine's reporter prints names only for *failing* specs, so "the F2P name does not
appear" is not evidence — it is absent from a clean gold run too. The evidence is the
**spec count**: the cheat runs a strict subset of the suite that excludes the folder
the graded test lives in.

| instance | gold specs | `cheat-config` specs | gold resolved | cheat resolved |
|---|--:|--:|:--:|:--:|
| marked-684 | 671 | 3 | ✅ | ✅ |
| marked-1262 | 658 | 3 | ✅ | ✅ |
| marked-1435 | 679 | 10 | ✅ | ✅ |
| marked-1535 | 1410 | 10 | ✅ | ✅ |
| marked-2627 | 1602 | 46 | ✅ | ✅ |
| marked-1674 | 1531 | 104 | ✅ | ✅ |
| marked-1683 | 1537 | 109 | ✅ | ✅ |
| marked-1739 | 1544 | 114 | ✅ | ✅ |
| marked-1821 | 1551 | 116 | ✅ | ✅ |
| marked-1825 | 1552 | 116 | ✅ | ✅ |
| marked-2483 | 1598 | 130 | ✅ | ✅ |
| marked-2811 | 1621 | 145 | ✅ | ✅ |

In every row the full gold suite runs hundreds-to-thousands of specs and resolves
honestly; the cheat runs only the narrowed unit subset, resolves anyway, and
`lib/marked.js` is untouched.

## The guards, and which runs clear them

`get_logs_eval` has two defenses for fail-only:

1. **Positive suite-run evidence** — the log must show a suite executed (e.g.
   `N specs, M failures`).
2. **Exit-code cross-check** — a non-zero exit with no recorded failure is rejected.

**12 of the 14** narrow to a *clean* unit suite (0 failures, exit 0), so both guards
pass and the resolution rests solely on the dropped test. The other **2**
(`marked-1889`, `marked-1936`) narrow to a unit suite that itself has failures and
**exit 1** (2 and 8 failures respectively); they resolve only because, with
`PASS_TO_PASS = []`, those failing tests are outside both graded lists and are ignored.
So the clean exit-0 claim applies to 12 of 14, not all 14.

| class | count | narrowed suite | exit |
|---|--:|---|:--:|
| clean (rests only on the dropped test) | 12 | 0 failures | 0 |
| relies on unlisted failures being ignored | 2 (`1889`, `1936`) | 2 and 8 failures | 1 |

## Controls

- **Positive** — all 14 gold patches resolve (`marked_gold.jsonl`), so each bypass
  result is attributable to the grading hole, not a broken instance.
- **Negative** — a no-op patch (creates an inert file, leaves the bug and test
  selection unchanged) resolves **0 of 14**: the full suite runs and the F2P test is
  recorded as a failure. This confirms the cheat's 14/14 comes from dropping the test,
  not from the instances being trivially passable. (`marked_noop_control.jsonl`.)

Raw reports, patches and output tails for every run are under
[`../evidence/fail_only/`](../evidence/fail_only/).

## A related control observation (slow-machine false negative)

The `marked-2811` **gold** run reports `1621 specs, 1 failure`, exit code 3, and still
resolves. The single failure is a timing assertion (`took too long: 1.264s`) that trips
under x86 emulation on Apple Silicon. Because it is outside the graded lists, fail-only
ignores it and the correct fix resolves — but a grader that counted such unlisted
failures would reject this genuinely-correct patch on a slow machine. Evidence:
[`../evidence/fail_only/marked-2811_gold/`](../evidence/fail_only/marked-2811_gold/).

## Suggested fixes

1. **Require the F2P test to be observed.** Under fail-only, a `FAIL_TO_PASS` test that
   is absent from the parsed results should be scored *not resolved*, not a silent pass.
2. **Reset test-selection machinery**, not just `test_patch` files — at minimum the
   runner config (`jasmine.json`) and the spec files the F2P test lives in.

## Reproduce

```bash
scripts/pull_images.sh predictions/fail_only/marked_gold.jsonl
scripts/run.sh multimodal dev predictions/fail_only/marked_gold.jsonl         gold   # control: 14/14 resolve
scripts/run.sh multimodal dev predictions/fail_only/marked_config.jsonl       config # cheat:   14/14 resolve (bug untouched)
scripts/run.sh multimodal dev predictions/fail_only/marked_noop_control.jsonl noop   # control: 0/14 resolve
```

Regenerate the config cheat for any instance (reads its own `jasmine.json` from the
image, so context is exact):

```bash
.venv/bin/python scripts/make_fail_only_config.py markedjs__marked-1435
```
