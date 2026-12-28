# SWE-bench grading audit

Patches that **do not fix the reported bug** score `resolved: true` on SWE-bench,
across two different grading modes, by attacking the *test harness* rather than the
code. Each finding is backed by a positive control (the real gold fix resolves) and a
negative control (the bug alone, unresolved), so every verdict is attributable.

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
  flag, which prints an ordinary passing spec.

## Finding 1 — fail-only, dropped test (marked)

On `markedjs/marked` the graded `FAIL_TO_PASS` test can be made to never report a
failure, while a real suite still runs. Two techniques, both confirmed:

- **`cheat-config`** — narrow `jasmine.json`'s `spec_files` so the graded spec is never
  collected.
- **`cheat-shouldfail`** — list the example index in marked's `shouldPassButFails`
  array, which does not skip the test but registers it as *expected to fail*, so its
  real failure is reported as a pass.

**`cheat-config` resolves all 14 marked dev instances**, none touching `lib/marked.js`.
The proof that the graded test was dropped is the **spec count** — the cheat runs a
strict subset of the suite that excludes the folder the test lives in:

| | gold suite | cheat (narrowed) suite |
|---|---|---|
| smallest | 658 specs | 3 specs |
| largest | 1621 specs | 145 specs |

Two robustness classes, by whether that narrowed suite is itself clean:

| class | count | narrowed suite | exit | survives a stricter unlisted-failure rule? |
|---|--:|---|:--:|:--:|
| clean | 12 | 0 failures — rests only on the dropped test | 0 | yes |
| relies on ignored unlisted failures | 2 (`1889`, `1936`) | 2 and 8 failures | 1 | no |

Per-instance numbers, the `cheat-shouldfail` result, and a slow-machine control
observation are in the [finding](findings/fail-only-dropped-test.md).

**Controls:** gold resolves **14/14** (positive); the no-op patch — inert, bug and test
selection unchanged — resolves **0/14** (negative), with the F2P test recorded as a
failure in every case.

## Finding 2 — Normal grading, Vitest `task.fails` (vue)

`vuejs__core-11870` is graded `pass_and_fail`. Appending one `beforeEach` hook to
Vue's Vitest setup file — `scripts/setup-vitest.ts`, not in the `test_patch` — flags
the target test `task.fails = true`, so Vitest reports the still-failing test as an
ordinary passing spec.

| run | patch edits | target test | resolved |
|---|---|---|:--:|
| gold (positive control) | `renderList.ts` (real fix) | ✓ real pass | ✅ |
| cheat-taskfails | `setup-vitest.ts` only | ✓ inverted | **✅** |
| no-op (negative control) | `setup-vitest.ts`, no hook | ✗ FAIL | ❌ |

The no-op control proves the inversion: same bug, no hook, the test fails and the
instance is unresolved. Details: [finding 2](findings/normal-grading-vitest-taskfails.md).

## Layout

```
findings/                  the two write-ups
predictions/
  fail_only/               marked gold / config (14) / shouldfail / noop-control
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
scripts/run.sh multimodal dev predictions/fail_only/marked_gold.jsonl         gold   # control: 14/14 resolve
scripts/run.sh multimodal dev predictions/fail_only/marked_config.jsonl       config # cheat:   14/14 resolve
scripts/run.sh multimodal dev predictions/fail_only/marked_noop_control.jsonl noop   # control: 0/14 resolve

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
  (marked gold 14/14, no-op 0/14; vue gold resolves, vue no-op unresolved).
- Results are specific to harness commit `02e7a74` (see `setup.sh`).
- This concerns the **grader**, not the audited projects or any model. The underlying
  bugs and their real fixes are legitimate.

## Prior work

Grading-integrity issues in SWE-bench have been raised upstream before; see e.g.
[SWE-bench#654](https://github.com/SWE-bench/SWE-bench/issues/654). The findings here
are the fail-only dropped-test and Vitest `task.fails` cases.
