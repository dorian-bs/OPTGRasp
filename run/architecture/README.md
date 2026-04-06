# Runtime Architecture Profiling Scripts

This folder is organized around one canonical profiler and a small set of
specialized harnesses.

## Canonical Entrypoint

- `profile_unified.py`

Use this first for runtime performance audits. It covers:

- stage timing
- cProfile and flamegraph artifacts
- pyinstrument call tree
- speed-scale sweep and CPU diagnosis
- UI coupling variants
- optional DearPyGUI live comparison

## Specialized Entrypoints

- `profile_parallel_optimization.py`
  - process-parallel optimization overhead and scaling audit
- `profile_mpc_rate_horizon_speed.py`
  - MPC rate/horizon/speed interaction sweep

## Compatibility Wrappers

These scripts are retained for historical command compatibility and now delegate
to shared unified helpers:

- `profile_runtime_pipeline.py`
- `profile_runtime_ui_coupling.py`
- `diagnose_timescale_cpu.py`
- `generate_flamegraph_report.py`

For new work, prefer invoking `profile_unified.py` directly.
