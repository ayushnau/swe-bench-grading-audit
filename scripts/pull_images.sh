#!/usr/bin/env bash
# Pre-pull the x86_64 instance images for a predictions file, forcing linux/amd64
# so they run under emulation on Apple Silicon. The harness itself pulls without a
# platform flag and 404s on arm64, so pre-pulling here is required on Macs.
#
#   scripts/pull_images.sh <predictions.jsonl>
set -euo pipefail

here="$(cd "$(dirname "$0")/.." && pwd)"
preds="${1:?usage: pull_images.sh <predictions.jsonl>}"

ids=$("$here/.venv/bin/python" - "$preds" <<'PY'
import json, sys
seen = []
for line in open(sys.argv[1]):
    line = line.strip()
    if line:
        iid = json.loads(line)["instance_id"]
        if iid not in seen:
            seen.append(iid)
print("\n".join(seen))
PY
)

for iid in $ids; do
  img="swebench/sweb.eval.x86_64.$(printf '%s' "$iid" | sed 's/__/_1776_/'):latest"
  if docker image inspect "$img" >/dev/null 2>&1; then
    echo "have   $iid"
  else
    echo "pull   $iid"
    docker pull --platform linux/amd64 "$img" >/dev/null && echo "  ok" || echo "  FAILED"
  fi
done
