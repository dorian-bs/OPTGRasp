# Manipulator Sensor Optimization

MuJoCo-based tactile sensing and grasp-control experiments for a pincer manipulator.

## Quick start

1. Create/activate a Python environment.
2. Install dependencies:

```bash
pip install -r requirements.txt
```

3. Run a benchmark:

```bash
cd experiments/benchmarks
mjpython ctrl_bench_lift.py
```

4. Run a validation script:

```bash
cd experiments/validation
python ramp_sensor_validation.py
```

## Project layout

- `src/opt_grasp/`: package source code (controllers, envs, learning, utils, interactive UI)
- `experiments/`: runnable benchmark and validation scripts
- `workspace/assets/`: MuJoCo XMLs, robot assets, menagerie data
- `workspace/data/`: empirical sensor `.mat` files
- `workspace/plots/`: generated plots (`benchmarks/`, `validations/`, `comparisons/`)
- `workspace/archival/`: legacy experiments and scripts
- `src/opt_grasp/config/controller/`: saved controller profiles used by interactive UI and benchmark loader

## Path conventions

All runtime paths are centralized in `src/opt_grasp/config/settings.py`.

- `ASSETS_DIR -> workspace/assets`
- `DATA_DIR -> workspace/data`
- `PLOTS_DIR -> workspace/plots`
- `CONTROLLER_CONFIG_DIR -> src/opt_grasp/config/controller`

If you move files/folders again, update `settings.py` rather than hardcoding paths in experiments.

## Controller profiles

- Interactive UI save/load uses `src/opt_grasp/config/controller/*.json`.
- `ctrl_bench_lift.py` can load the same JSON profiles via `LOAD_SAVED_CONTROLLER`.
- MPC NN cache/weights are also saved near controller configs when tuning is enabled.

## Notes

- `requirements.txt` is the recommended install source for experiments.
- `pyproject.toml` contains package metadata and runtime dependencies for `opt_grasp`.