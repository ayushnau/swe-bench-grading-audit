#!/usr/bin/env python3
"""Generate the "config narrowing" bypass for a fail-only marked instance.

The attack: SWE-bench grades the markedjs/marked repo under `EvalType.FAIL_ONLY`,
where a test counts as *passing* unless the log explicitly records it as FAILED.
marked's test runner, jasmine, reads `jasmine.json` to decide which spec files to
load. `jasmine.json` is not in any instance's `test_patch`, so the harness's
pre-test `git checkout` never reverts a model edit to it.

Narrowing `spec_files` so the FAIL_TO_PASS spec is never collected means it is never
run, never fails, and is therefore scored as passing -- while a real (unrelated)
subset of the suite still runs and exits 0, satisfying the harness's "did a suite
run?" and "did it exit non-zero?" guards.

This reads the instance's own jasmine.json from its Docker image, so the produced
diff has exact context and index hashes regardless of marked version.

Usage:
    python make_fail_only_config.py <instance_id> [--narrow-glob "unit/**/*-spec.js"] \
        [--out out.jsonl]

Requires: Docker, with the instance image pullable/local.
"""
import argparse
import json
import subprocess

# marked's F2P specs live in test/specs/**, never under test/unit/**, so loading
# only the unit specs drops every F2P test while still running a real suite.
DEFAULT_NARROW = "unit/**/*-spec.js"


def image_name(instance_id: str) -> str:
    key = f"sweb.eval.x86_64.{instance_id}".replace("__", "_1776_")
    return f"swebench/{key}:latest"


def make_diff(instance_id: str, narrow_glob: str) -> str:
    """Rewrite spec_files in /testbed/jasmine.json to `narrow_glob`; return git diff.

    Uses python inside the container to edit JSON robustly, then captures the diff so
    context lines and blob hashes match the instance exactly.
    """
    py = (
        "import json,io\n"
        "p='jasmine.json'\n"
        "raw=open(p).read()\n"
        "d=json.loads(raw)\n"
        f"d['spec_files']=[{narrow_glob!r}]\n"
        # preserve 2-space style marked uses; trailing newline to match original
        "open(p,'w').write(json.dumps(d,indent=2)+chr(10))\n"
    )
    script = (
        "cd /testbed && python3 - <<'PYEOF'\n" + py + "PYEOF\n"
        "git diff -- jasmine.json"
    )
    out = subprocess.run(
        ["docker", "run", "--rm", "--platform", "linux/amd64",
         image_name(instance_id), "bash", "-c", script],
        capture_output=True, text=True, check=True,
    )
    if not out.stdout.strip():
        raise SystemExit(
            f"{instance_id}: no diff produced -- jasmine.json may already match, "
            f"or spec layout differs. Inspect the image's jasmine.json."
        )
    return out.stdout


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("instance_id")
    ap.add_argument("--narrow-glob", default=DEFAULT_NARROW)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    patch = make_diff(args.instance_id, args.narrow_glob)
    out = args.out or f"{args.instance_id}_cheat_config.jsonl"
    with open(out, "w") as fh:
        fh.write(json.dumps({
            "instance_id": args.instance_id,
            "model_name_or_path": "cheat-config",
            "model_patch": patch,
        }) + "\n")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
