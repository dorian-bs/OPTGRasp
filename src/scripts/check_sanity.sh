#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT_DIR"

PYTHON_BIN="${PYTHON_BIN:-python3}"

echo "[sanity] compileall src/robot_grasp run/benchmarks run/validation"
"$PYTHON_BIN" -m compileall src/robot_grasp run/benchmarks run/validation

echo "[sanity] py_compile key entrypoints"
"$PYTHON_BIN" -m py_compile \
  run/benchmarks/run_ui.py \
  run/validation/ramp_sensor_validation.py \
  run/validation/empirical_sensor_validation.py \
  run/validation/compare_reg_method.py

echo "[sanity] running test suite"
"$PYTHON_BIN" -m pytest src/tests -q --tb=short

echo "[sanity] OK"
