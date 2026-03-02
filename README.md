# Manipulator Sensor Optimization

MuJoCo-based university project on tactile sensing and grasp control for a two-finger pincer manipulator.

## Project goal

- Build a simulation pipeline that links contact force, sensor response, and control performance.
- Compare force-control strategies (PID and MPC) on a lifting task.
- Validate sensor models against empirical `.mat` datasets.

## Quick setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## How to run the experiments/tests

Run commands from the repository root.

### Benchmarks (control performance)

- `experiments/benchmarks/pos_bench_lift.py`  
	Baseline lift trajectory with position control only (no force feedback).  
	Output: `workspace/plots/benchmarks/pos_states_bench_lift.png`

- `experiments/benchmarks/ctrl_bench_lift.py`  
	Main benchmark with tactile force feedback and PID/MPC control during pinch/lift window.  
	Can load saved controller profiles (`LOAD_SAVED_CONTROLLER`) from `src/opt_grasp/config/controller/`.  
	Output: benchmark and controller-component plots in `workspace/plots/benchmarks/`.

- `experiments/benchmarks/interactive_tuning.py`  
	Interactive tuning interface (DearPyGui) to adjust gains/targets and save controller JSON profiles.  
	Intended for fast qualitative tuning before running reproducible scripted benchmarks.

### Validation tests (sensor-model fidelity)

- `experiments/validation/ramp_sensor_validation.py`  
	Applies a deterministic ramp/hold force command in simulation and checks modeled ADC response.  
	Output: `workspace/plots/validations/ramp_validation_<sensor>.png`

- `experiments/validation/empirical_sensor_validation.py`  
	Replays empirical force traces from dataset and compares simulated force/ADC against recorded measurements.  
	Output: `workspace/plots/validations/empirical_validation_<sensor>.png`

- `experiments/validation/compare_reg_method.py`  
	Compares regression choices (polynomial, spline, interpolation, isotonic) for sensor modeling, including CV-based polynomial degree selection.  
	Output: interactive HTML comparison in `workspace/plots/`.

## Recommended execution order

1. Run sensor validations (`ramp` then `empirical`) to verify model quality.
2. Optionally use `interactive_tuning.py` to tune and save PID/MPC profiles.
3. Run `ctrl_bench_lift.py` for final controlled lifting benchmark.
4. Use `pos_bench_lift.py` as a no-feedback baseline for comparison.

## Repository structure (high-level)

- `src/opt_grasp/`: controllers, environments, sensor models, plotting, interactive UI.
- `experiments/`: runnable benchmark and validation scripts.
- `workspace/assets/`: MuJoCo XMLs and robot assets.
- `workspace/data/`: empirical sensor datasets (`.mat`).
- `workspace/plots/`: generated figures and HTML comparisons.

## Path management and reproducibility

- Runtime paths are centralized in `src/opt_grasp/config/settings.py` (`ASSETS_DIR`, `DATA_DIR`, `PLOTS_DIR`).
- Controller profiles are stored in `src/opt_grasp/config/controller/*.json` and reused by interactive + scripted runs.
- For visual MuJoCo runs, use `mjpython` when needed by local MuJoCo/OpenGL setup.