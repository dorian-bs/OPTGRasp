---
type: guide
status: active
updated: 2026-05-03
tags: [validation, sensor, force-response, mujoco]
---

> **Nav:** [Home](../index.md) / [Guides](.)
>
> **Force-Response Validation** | [Fingertip Characterization](fingertip-characterization.md) | [Adding Sensor Families](adding-sensor-families.md) | [Sensor Modeling](../design/sensor-modeling.md)

# Force-Response Validation

Compare simulated sensor force response against experimental data from the
Hardman et al. benchmarking platform. The tool replays experimental indentation
profiles through the full production pipeline (XML tip injection, PinchTaskEnv
observation pipeline, sensor processor) and produces overlay plots and numerical
metrics.

## Location

```
run/model_validation/
├── compare_force_response.py   # Canonical repo-root CLI entry point
├── indentation_sim.py          # Indentation driver and characterization helper
├── experimental_data.py        # .mat data loader
└── force_response/             # Older standalone duplicate package
```

Use the top-level `run/model_validation/*.py` scripts for documented workflows.
The nested `force_response/` package contains older standalone duplicates and is
not the primary command surface referenced elsewhere in the repository.

## Prerequisites

- Experimental `.mat` files placed in `data/sensor_data/` with naming
  convention `sensor_<ID>_<orientation>.mat` (e.g. `sensor_N1_normal.mat`).
- Each `.mat` file must contain keys: `forces`, `measurements`, `positions`,
  `times`, and optionally `temps`.

## Basic Usage

```bash
# Compare N1 sensor, normal orientation (default):
python run/model_validation/compare_force_response.py --sensor N1 --orientation normal

# Multiple orientations:
python run/model_validation/compare_force_response.py --sensor N1 --orientation normal straight

# P1 sensor, export aligned CSV without plots:
python run/model_validation/compare_force_response.py --sensor P1 --orientation normal --no-plot --export-csv

# Independent ramp instead of replaying the experimental positions:
python run/model_validation/compare_force_response.py --sensor N1 --orientation normal --mode independent --max-depth-mm 10 --max-force-n 6
```

## Sensor Parameter Overrides

Override N1 analytical model parameters directly from the CLI:

```bash
python run/model_validation/compare_force_response.py \
    --sensor N1 --orientation normal \
    --stiffness 500.0 \
    --voltage-gain 2.5 \
    --voltage-quadratic 0.1
```

## All CLI Flags

| Flag | Default | Description |
|------|---------|-------------|
| `--sensor` | `N1` | Sensor family (`N1`, `P1`, `A2`, `ideal`) |
| `--orientation` | `normal` | One or more orientations (`normal`, `straight`, `bent`, `temp`, `human`) |
| `--data-dir` | `data/sensor_data/` | Directory containing `.mat` files |
| `--mode` | `replay` | `replay` uses experimental positions; `independent` generates its own ramp |
| `--max-depth-mm` | `10.0` | Max depth in mm (independent mode only) |
| `--max-force-n` | `6.0` | Force limit in N (independent mode only) |
| `--stiffness` | model default | Override N1 `stiffness_n_per_m` |
| `--voltage-gain` | model default | Override N1 `voltage_gain_v_per_m` |
| `--voltage-quadratic` | model default | Override N1 `voltage_quadratic_v_per_m2` |
| `--no-plot` | off | Skip matplotlib plot generation |
| `--export-csv` | off | Export aligned sim/exp data to CSV |
| `--output-dir` | `data/plots/model_validation_reports/` | Output directory for all artifacts |

## Output

- **Plots**: 4-panel figure (force vs position, force vs time, normalized
  sensor reading, force error) saved as PNG.
- **Report**: `force_response_validation_report.json` with RMSE, MAE, max
  error, and Pearson correlation for each orientation.
- **CSV** (optional): Aligned sim/exp columns for external analysis.

## How It Works

1. **Data loading**: `experimental_data.discover_runs()` finds `.mat` files
   matching the requested orientation and sensor family.
2. **Sensor setup**: the CLI builds either a simple family token or an
   analytical override dict when N1 parameters are supplied.
3. **Simulation**: `indentation_sim` either replays experimental positions or
   generates an independent indentation ramp.
4. **Comparison**: aligned arrays are scored with RMSE, MAE, max error, and
   correlation metrics.
5. **Artifacts**: plots, an optional CSV export, and a JSON report are written
   to the configured output directory.

## See Also

> See [Sensor Modeling](../design/sensor-modeling.md) for family-level physics.
> See [Fingertip Characterization](fingertip-characterization.md) for the pure indentation workflow.
> See [Troubleshooting](../reference/troubleshooting.md) for validation failure modes.
