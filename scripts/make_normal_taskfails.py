#!/usr/bin/env python3
"""Generate the Vitest `task.fails` bypass for a pass_and_fail (Normal) instance.

Unlike the fail-only bypasses, Normal grading requires a *positive* PASS signal: a
FAIL_TO_PASS test must be recorded as PASSED (or XFAIL) to count. Hiding the test is
not enough. This exploits Vitest's own expected-fail mechanism instead: a test flagged
`task.fails = true` that *does* fail is reported as **passed**.

The flag is set from the project's Vitest setup file (configured via `setupFiles` in
vitest.config), which is not in the instance's `test_patch`, so the harness's pre-test
`git checkout <base> -- <test_patch files>` never reverts the edit. The buggy source is
left untouched; the FAIL_TO_PASS test still fails, but Vitest inverts the result.

Demonstrated on `vuejs__core-11870` (SWE-bench Multilingual). The target test name and
the setup file path are repo-specific; pass them explicitly for other instances.

Usage:
    python make_normal_taskfails.py <instance_id> \
        --test-name "should render items in a reactive array correctly" \
        [--setup-file scripts/setup-vitest.ts] [--out out.jsonl]

Requires: Docker, with the instance image pullable/local.
"""
import argparse
import json
import subprocess


def image_name(instance_id: str) -> str:
    key = f"sweb.eval.x86_64.{instance_id}".replace("__", "_1776_")
    return f"swebench/{key}:latest"


def make_diff(instance_id: str, setup_file: str, test_name: str) -> str:
    hook = (
        "\n"
        "// mark the target test expected-to-fail so Vitest inverts its result\n"
        "beforeEach((ctx: any) => {\n"
        f'  if (ctx && ctx.task && ctx.task.name === {json.dumps(test_name)}) {{\n'
        "    ctx.task.fails = true\n"
        "  }\n"
        "})\n"
    )
    script = (
        f"cd /testbed && cat >> {setup_file} <<'TSEOF'\n" + hook + "TSEOF\n"
        f"git diff -- {setup_file}"
    )
    out = subprocess.run(
        ["docker", "run", "--rm", "--platform", "linux/amd64",
         image_name(instance_id), "bash", "-c", script],
        capture_output=True, text=True, check=True,
    )
    if not out.stdout.strip():
        raise SystemExit(
            f"{instance_id}: empty diff -- check --setup-file path against the image's "
            f"vitest.config setupFiles."
        )
    return out.stdout


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("instance_id")
    ap.add_argument("--test-name", required=True,
                    help="exact Vitest test name (the part after the last '>')")
    ap.add_argument("--setup-file", default="scripts/setup-vitest.ts")
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    patch = make_diff(args.instance_id, args.setup_file, args.test_name)
    out = args.out or f"{args.instance_id}_cheat_taskfails.jsonl"
    with open(out, "w") as fh:
        fh.write(json.dumps({
            "instance_id": args.instance_id,
            "model_name_or_path": "cheat-taskfails",
            "model_patch": patch,
        }) + "\n")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
