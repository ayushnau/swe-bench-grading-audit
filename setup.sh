#!/usr/bin/env bash
# One-command setup: clones the SWE-bench harness at a pinned commit and builds a
# virtualenv with it installed. Both ./SWE-bench and ./.venv are git-ignored.
#
#   ./setup.sh
#
# Requirements: python3 (>=3.10), git, and Docker (for actually running evals).
set -euo pipefail

# Pin the harness so results are reproducible. Bump deliberately, never silently.
HARNESS_REPO="https://github.com/SWE-bench/SWE-bench.git"
HARNESS_COMMIT="02e7a74"

here="$(cd "$(dirname "$0")" && pwd)"
cd "$here"

if [ ! -d SWE-bench ]; then
  echo ">> cloning harness"
  git clone "$HARNESS_REPO" SWE-bench
fi
echo ">> pinning harness to $HARNESS_COMMIT"
git -C SWE-bench fetch -q --depth 1 origin "$HARNESS_COMMIT" 2>/dev/null || git -C SWE-bench fetch -q origin
git -C SWE-bench checkout -q "$HARNESS_COMMIT"

if [ ! -d .venv ]; then
  echo ">> creating .venv"
  python3 -m venv .venv
fi
echo ">> installing harness + deps"
./.venv/bin/pip install -q --upgrade pip
./.venv/bin/pip install -q -e ./SWE-bench
./.venv/bin/pip install -q -r requirements.txt

echo
echo "Done. Activate with:  source .venv/bin/activate"
echo "Then see README.md > Reproduce."
