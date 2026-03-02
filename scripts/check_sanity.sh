#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

PYTHON_BIN="${PYTHON_BIN:-python3}"

echo "[sanity] compileall src/opt_grasp experiments/benchmarks"
"$PYTHON_BIN" -m compileall src/opt_grasp experiments/benchmarks

echo "[sanity] py_compile key entrypoints"
"$PYTHON_BIN" -m py_compile \
  experiments/benchmarks/tuning_ui.py \
  experiments/benchmarks/bench_lift.py \
  experiments/benchmarks/bench_lift_pos.py

echo "[sanity] OK"
