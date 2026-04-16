---
type: guide
status: active
updated: 2026-04-16
tags: [validation, sensor, force-response, mujoco]
---

# Force-Response Validation

Compare simulated sensor force response against experimental data from the
Hardman et al. benchmarking platform. The tool replays experimental indentation
profiles through the full production pipeline (XML tip injection, PinchTaskEnv
observation pipeline, sensor processor) and produces overlay plots and numerical
metrics.

## Location

```
run/model_validation/force_response/
├── compare_force_response.py   # CLI entry point
├── indentation_sim.py          # MuJoCo indentation driver
├── experimental_data.py        # .mat data loader
├── indentation_scene.xml       # Standalone indentation scene
└── __init__.py
```

## Prerequisites

- Experimental `.mat` files placed in `data/sensor_data/` with naming
  convention `sensor_<ID>_<orientation>.mat` (e.g. `sensor_N1_normal.mat`).
- Each `.mat` file must contain keys: `forces`, `measurements`, `positions`,
  `times`, and optionally `temps`.

## Basic Usage

```bash
# Compare N1 sensor, normal orientation (default):
python run/model_validation/force_response/compare_force_response.py --sensor N1 --orientation normal

# Multiple orientations:
python run/model_validation/force_response/compare_force_response.py --sensor N1 --orientation normal straight

# P1 sensor, save plot without interactive display:
python run/model_validation/force_response/compare_force_response.py --sensor P1 --orientation normal --no-show
```

## Visual Inspection with MuJoCo Viewer

Open the MuJoCo 3D viewer to watch the indentation in real-time. The camera
spawns close to the fingertip contact zone. You can orbit, zoom, and pan
freely once the viewer opens.

```bash
# Watch the simulation live:
python run/model_validation/force_response/compare_force_response.py --sensor N1 --orientation normal --visualize

# Viewer only, skip matplotlib plots:
python run/model_validation/force_response/compare_force_response.py --sensor N1 --orientation normal --visualize --no-plot
```

## Tuning Contact Nonlinearity

The MuJoCo `solimp` width parameter controls how wide the nonlinear impedance
transition is across penetration depth. The default calibration produces a
narrow width (~0.0025 m) which makes the force-displacement curve appear nearly
linear. Widen it to see nonlinear stiffening across the full experimental range.

```bash
# Wider nonlinear transition (~8 mm range):
python run/model_validation/force_response/compare_force_response.py --sensor N1 --orientation normal --solimp-width 0.008

# Even wider (~15 mm range):
python run/model_validation/force_response/compare_force_response.py --sensor N1 --orientation normal --solimp-width 0.015

# Combine with viewer to inspect contact behavior:
python run/model_validation/force_response/compare_force_response.py --sensor N1 --orientation normal --solimp-width 0.008 --visualize
```

## Sensor Parameter Overrides

Override N1 analytical model parameters directly from the CLI:

```bash
python run/model_validation/force_response/compare_force_response.py \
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
| `--tip-body` | `basic_soft` | Tip body type (`basic_soft` or `flexcomp`) |
| `--solimp-width` | calibrated | Override solimp width (meters) for nonlinear contact tuning |
| `--stiffness` | model default | Override N1 `stiffness_n_per_m` |
| `--voltage-gain` | model default | Override N1 `voltage_gain_v_per_m` |
| `--voltage-quadratic` | model default | Override N1 `voltage_quadratic_v_per_m2` |
| `--visualize` | off | Open MuJoCo viewer during simulation |
| `--no-plot` | off | Skip matplotlib plot generation |
| `--no-show` | off | Save plots to disk without interactive display |
| `--export-csv` | off | Export aligned sim/exp data to CSV |
| `--output-dir` | `plots/model_validation_reports/` | Output directory for all artifacts |

## Output

- **Plots**: 4-panel figure (force vs position, force vs time, normalized
  sensor reading, force error) saved as PNG.
- **Report**: `force_response_validation_report.json` with RMSE, MAE, max
  error, and Pearson correlation for each orientation.
- **CSV** (optional): Aligned sim/exp columns for external analysis.

## How It Works

1. **Data loading**: `experimental_data.discover_runs()` finds `.mat` files
   matching the requested sensor and orientation.
2. **Scene build**: `build_active_xml()` injects the tip geometry into the
   indentation scene using the same pipeline as the production simulator.
3. **Contact offset**: Binary search finds the joint displacement where the
   indenter first contacts the injected fingertip.
4. **Sweep**: The indenter steps through positions (0.2 mm steps matching the
   experimental protocol), settling at each depth before recording force and
   sensor readings through `PinchTaskEnv._get_observations()`.
5. **Comparison**: Metrics are computed between sim and experimental arrays,
   plots are generated, and a JSON report is written.
