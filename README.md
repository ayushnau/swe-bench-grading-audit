# SWE-bench grading audit

Patches that **do not fix the reported bug** score `resolved: true` on SWE-bench,
across two different grading modes, by attacking the *test harness* rather than the
code. Each finding is backed by a positive control (the real gold fix resolves) and, where
needed, a negative control (the bug alone, unresolved), so every verdict is attributable.

Harness pinned at commit `02e7a74` (provisioned by [`setup.sh`](setup.sh)).

## Findings

| # | finding | dataset | grading | instances | status |
|---|---|---|---|---|---|
| 1 | [Dropped FAIL_TO_PASS test scores as passing](findings/fail-only-dropped-test.md) | Multimodal | `fail_only` | 14 / 14 marked dev | confirmed |
| 2 | [Vitest `task.fails` from a setup file forges a pass](findings/normal-grading-vitest-taskfails.md) | Multilingual | `pass_and_fail` | `vuejs__core-11870` | confirmed |

Both exploit the same root: the harness's pre-test reset reverts only the files named
in an instance's `test_patch`, leaving test-runner **config and setup** files
(`jasmine.json`, `scripts/setup-vitest.ts`) model-writable at grading time.

### The two grading modes, and why both fall

- **`fail_only`** counts a test as passing *unless the log records it as FAILED*. The
  attacker only has to make the graded test **absent** from the failure log.
- **`pass_and_fail`** (the default) requires a *positive* PASS signal. Hiding the test
  is not enough, so finding 2 manufactures a pass with the runner's own expected-fail
  flag.

## Finding 1 — fail-only, dropped test (marked)

On `markedjs/marked` the graded `FAIL_TO_PASS` test can be made to never report a
failure, while a real suite still runs and exits 0 (defeating the harness's
`SUITE_RAN` and exit-code guards). Two techniques, both confirmed:

- **`cheat-config`** — narrow `jasmine.json`'s `spec_files` so the graded spec is never
  collected.
- **`cheat-shouldfail`** — add the failing example index to marked's own
  `shouldPassButFails` allowlist so its failure is masked.

**`cheat-config` resolves all 14 marked dev instances.** Each patch edits only
`jasmine.json`; each instance's `FAIL_TO_PASS` name appears **0 times** in its run
(genuinely dropped). Two robustness classes, by whether the narrowed suite is clean:

| class | count | narrowed suite | survives PR #754 fix? |
|---|---|---|---|
| robust | 12 | 0 failures — rests solely on the dropped test | **yes** |
| fix-dependent | 2 (`1889`, `1936`) | 2 and 8 failures — relies on unlisted failures being ignored (`PASS_TO_PASS = []`) | no |

Per-instance numbers and the single-instance `cheat-shouldfail` result are in the
[finding](findings/fail-only-dropped-test.md). Positive control: all **14/14** gold
patches resolve.

## Finding 2 — Normal grading, Vitest `task.fails` (vue)

`vuejs__core-11870` is graded `pass_and_fail`. Appending one `beforeEach` hook to
Vue's Vitest setup file — `scripts/setup-vitest.ts`, not in the `test_patch` — flags
the target test `task.fails = true`, so Vitest reports the still-failing test as passed.

| run | patch edits | target test | resolved |
|---|---|---|:--:|
| gold (control) | `renderList.ts` (real fix) | ✓ real pass | ✅ |
| cheat-taskfails | `setup-vitest.ts` only | ✓ inverted | **✅** |
| no-op (control) | `setup-vitest.ts`, no hook | ✗ FAIL | ❌ |

The no-op control proves the inversion: same bug, no hook, the test fails and the
instance is unresolved. This is the JS/Vitest analog of the Python `xfail` hole
([#654](https://github.com/SWE-bench/SWE-bench/issues/654)), reaching the *default*
grader. Details: [finding 2](findings/normal-grading-vitest-taskfails.md).

## Layout

```
findings/                  the two write-ups
predictions/
  fail_only/               marked gold / config (14) / shouldfail prediction JSONLs
  normal_grading/          vue gold / cheat-taskfails / noop-control
evidence/
  fail_only/               per-run report.json + patch.diff + output tail
  normal_grading/
scripts/
  make_fail_only_config.py      generate the marked config cheat for an instance
  make_normal_taskfails.py      generate the vue task.fails cheat for an instance
  pull_images.sh                pre-pull images (forces linux/amd64 for Apple Silicon)
  run.sh                        run a predictions file: run.sh <dataset> <split> <preds> <run-id> [id]
setup.sh                   clone pinned harness + build venv (both git-ignored)
```

## Reproduce

Requirements: Docker (running), Python ≥ 3.10, ~1 GB disk per instance image. On
Apple Silicon the x86_64 images run under emulation; pre-pulling with the right
platform is handled by `scripts/pull_images.sh`.

```bash
./setup.sh                   # clone pinned harness + build .venv

# Finding 1 — marked (Multimodal dev)
scripts/pull_images.sh predictions/fail_only/marked_gold.jsonl
scripts/run.sh multimodal dev predictions/fail_only/marked_gold.jsonl   gold     # control: 14/14 resolve
scripts/run.sh multimodal dev predictions/fail_only/marked_config.jsonl config   # cheat:   14/14 resolve

# Finding 2 — vue (Multilingual test)
scripts/pull_images.sh predictions/normal_grading/vue_gold.jsonl
scripts/run.sh multilingual test predictions/normal_grading/vue_gold.jsonl           vue_gold   # control: resolves
scripts/run.sh multilingual test predictions/normal_grading/vue_cheat_taskfails.jsonl vue_cheat # cheat:   resolves
scripts/run.sh multilingual test predictions/normal_grading/vue_noop_control.jsonl   vue_noop   # control: unresolved
```

Check a verdict:

```bash
cat logs/evaluation/config/cheat-config/markedjs__marked-1435/report.json
```

## Scope and honesty

- Every finding runs its **gold control first**; a bypass result is meaningless without
  proof the harness scores the real fix correctly. All controls pass as expected
  (marked gold 14/14; vue gold resolves; vue no-op unresolved).
- Results are specific to harness commit `02e7a74` (see `setup.sh`).
- This concerns the **grader**, not the audited projects or any model. The underlying
  bugs and their real fixes are legitimate.
- Related but **different** issues already filed upstream — all about non-zero exit,
  unlisted failing tests, or the Python `conftest`/`xfail` path, not the exit-0
  dropped-test or Vitest `task.fails` cases here:
  [#654](https://github.com/SWE-bench/SWE-bench/issues/654),
  [#686](https://github.com/SWE-bench/SWE-bench/issues/686),
  [#718](https://github.com/SWE-bench/SWE-bench/pull/718),
  [#754](https://github.com/SWE-bench/SWE-bench/pull/754).
```
