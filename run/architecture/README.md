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

## Canonical Suites

- `profile_unified.py --suite headless`
  - stage timing, cProfile, flamegraph artifacts, and pyinstrument call tree
- `profile_unified.py --suite scaling`
  - speed-scale sweep plus CPU diagnosis
- `profile_unified.py --suite ui`
  - UI coupling variants plus optional DearPyGUI live comparison
