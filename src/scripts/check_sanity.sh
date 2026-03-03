#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT_DIR"

PYTHON_BIN="${PYTHON_BIN:-python3}"

echo "[sanity] compileall src/robot_grasp run/benchmarks"
"$PYTHON_BIN" -m compileall src/robot_grasp run/benchmarks

echo "[sanity] py_compile key entrypoints"
"$PYTHON_BIN" -m py_compile \
  run/benchmarks/run_ui.py

echo "[sanity] OK"
