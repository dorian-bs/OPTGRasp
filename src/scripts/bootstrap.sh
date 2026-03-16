#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT_DIR"

PYTHON_BIN="${PYTHON_BIN:-python3}"
if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
  PYTHON_BIN="python"
fi

VENV_PYTHON=".venv/bin/python"
if [[ ! -x "$VENV_PYTHON" ]]; then
  echo "[bootstrap] creating virtual environment (.venv)"
  "$PYTHON_BIN" -m venv .venv
fi

echo "[bootstrap] upgrading pip/setuptools/wheel"
"$VENV_PYTHON" -m pip install --upgrade pip setuptools wheel

echo "[bootstrap] installing project requirements"
"$VENV_PYTHON" -m pip install -r requirements.txt

echo "[bootstrap] done"
echo "[bootstrap] activate with: source .venv/bin/activate"
