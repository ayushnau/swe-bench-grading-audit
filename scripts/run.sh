#!/usr/bin/env bash
# Run a predictions file through the pinned harness.
#
#   scripts/run.sh <dataset> <split> <predictions.jsonl> <run-id> [instance_id]
#
# dataset: multimodal | multilingual | verified | lite | full
# Docker Desktop must be running; on Apple Silicon pre-pull images with
# scripts/pull_images.sh first.
set -euo pipefail
here="$(cd "$(dirname "$0")/.." && pwd)"; cd "$here"

dataset="${1:?dataset (multimodal|multilingual|verified|...)}"
split="${2:?split (dev|test)}"
preds="${3:?predictions.jsonl}"
run_id="${4:?run-id}"
instance="${5:-}"

args=(eval "$dataset" -s "$split" -p "$preds" --run-id "$run_id" -j 1)
[ -n "$instance" ] && args+=(-i "$instance")
./.venv/bin/swebench "${args[@]}"
echo; echo "Report: logs/evaluation/$run_id/results.json"
