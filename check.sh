#!/usr/bin/env bash
# Global Media Hub — one-shot local check.
#
#   bash check.sh          # compile, collect, export, list
#
# Runs the whole pipeline against the local database and prints what
# happened. Useful as a smoke test after editing an adapter.

set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

echo "=== 1. compile ==="
python -m compileall -q hub || { echo "COMPILE FAILED"; exit 1; }
echo "ok"

echo
echo "=== 2. collect ==="
# `;` not `&&` — a collector with no credentials is a gap, not a failure,
# and must not stop the export from running.
python hub/collect.py
COLLECT=$?

echo
echo "=== 3. export ==="
python hub/export.py
EXPORT=$?

echo
echo "=== 4. output ==="
if [ -d site/data ]; then
  ls -la site/data/
else
  echo "site/data/ not created"
fi

echo
echo "=== 5. serve ==="
echo "start the preview with:  python hub/serve.py"
echo "then open http://localhost:8000/dashboard.html"

if [ $COLLECT -ne 0 ] || [ $EXPORT -ne 0 ]; then
  echo
  echo "NOTE: non-zero exit above means a collector hit a real error."
  echo "Collectors without credentials report a gap and exit cleanly."
  exit 1
fi
echo
echo "all good"
