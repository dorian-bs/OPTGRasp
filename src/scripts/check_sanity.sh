#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT_DIR"

PYTHON_BIN="${PYTHON_BIN:-python3}"

echo "[sanity] compileall src/robot_grasp run/testing_ui run/model_validation"
"$PYTHON_BIN" -m compileall src/robot_grasp run/testing_ui run/model_validation

echo "[sanity] py_compile key entrypoints"
"$PYTHON_BIN" -m py_compile \
  run/testing_ui/run_ui.py \
  run/model_validation/train_a2_surrogate.py

export PYTHONPATH="src${PYTHONPATH:+:$PYTHONPATH}"

echo "[sanity] running test suite"
"$PYTHON_BIN" -m pytest src/tests -q --tb=short

echo "[sanity] OK"
