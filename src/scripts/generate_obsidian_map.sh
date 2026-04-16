#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT_DIR"

if [[ -x ".venv/bin/python" ]]; then
  PYTHON_BIN=".venv/bin/python"
else
  PYTHON_BIN="${PYTHON_BIN:-python3}"
  if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
    PYTHON_BIN="python"
  fi
fi

echo "[obsidian-map] regenerating architecture artifacts + Obsidian notes"
"$PYTHON_BIN" run/architecture/codebase_analysis/export_obsidian_module_map.py --run-analysis --clean "$@"

echo "[obsidian-map] done"
