# Runtime Architecture Profiling Scripts

This folder is organized around a thin CLI orchestrator (`profile_unified.py`)
that imports from focused measurement modules, plus specialized standalone harnesses.

## Canonical Entrypoint

```bash
python run/architecture/profile_unified.py --suite full --skip-dearpygui --duration 8 --warmup 3
```

Produces JSON results, chart PNGs, and a markdown performance report in
`data/plots/performance_profile/run_<timestamp>/`.

## Suites

| Suite | What it runs |
|-------|-------------|
| `full` | All measurements below |
| `quick` | Stage timings + cProfile only |
| `headless` | Stage timings, cProfile, flamegraph, pyinstrument |
| `scaling` | Speed-scale sweep + CPU diagnosis |
| `ui` | UI coupling variants + optional DearPyGUI |
| `memory` | RSS tracking + GC statistics |
| `sensor` | Per-sensor-family observe cost comparison |
| `controller` | PID vs MPC side-by-side comparison |

## Module Structure

| File | Role |
|------|------|
| `profile_unified.py` | CLI orchestrator (~300 lines) |
| `_profiler_utils.py` | Shared `build_shared_state()`, constants |
| `_measure_stages.py` | `collect_stage_timings()`, `aggregate_stage_timings()` |
| `_measure_cprofile.py` | `run_cprofile()`, `run_pyinstrument()`, flame SVG |
| `_measure_speed_scaling.py` | `profile_speed_scale()`, CPU diagnosis |
| `_measure_ui_coupling.py` | `profile_ui_coupling()`, DearPyGUI live profiling |
| `_measure_memory.py` | RSS via `getrusage` + GC via `gc.get_stats()` |
| `_measure_sensor_comparison.py` | Per-family observe cost ranking |
| `_measure_controller_comparison.py` | PID vs MPC overhead comparison |
| `_charts.py` | All matplotlib chart generation |
| `_report_generator.py` | Markdown report from JSON (standalone CLI) |

## Specialized Entrypoints

- `profile_parallel_optimization.py` — process-parallel optimization scaling audit
- `profile_mpc_rate_horizon_speed.py` — MPC rate/horizon/speed interaction sweep

## Standalone Report Generation

```bash
python run/architecture/_report_generator.py \
  --input data/plots/performance_profile/latest/unified_profile_results.json \
  --output report.md
```
