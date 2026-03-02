# Manipulator Sensor Optimization

MuJoCo-based project on tactile sensing and grasp control for a two-finger pincer manipulator.

## Project plan (concise)

### Goal
Study the co-dependency between robot morphology and sensory feedback by optimizing sensor placement and modality (touch, torque, tactile arrays) on generated robot topologies. Benchmark-derived fitness is used for design optimization toward an automated task-driven robot design pipeline.

### Methodology
1. **Simulator + sensor modeling:** build rigid-body simulation and sensor models.
2. **Task definition:** create benchmark manipulation tasks that produce fitness signals.
3. **Optimization framework:** compare algorithms for large parameter spaces.
4. **Testing/iteration:** improve robustness, speed, and data quality.
5. **Final analysis:** evaluate performance, limitations, and integration potential.

### Outcomes
- Robust simulation pipeline for testing sensor configurations.
- Efficient, polyvalent optimization process for high-dimensional tuning.
- Final report/paper covering setup, topologies, benchmarks, fitness, optimization, and results.

## Quick setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Main commands

Run from repository root.

### Benchmarks
- `experiments/benchmarks/bench_lift.py` — force-feedback benchmark (PID/MPC).
- `experiments/benchmarks/bench_lift_pos.py` — position-only baseline.
- `experiments/benchmarks/tuning_UI.py` — interactive DearPyGui tuner.

### Validations
- `experiments/validation/ramp_sensor_validation.py`
- `experiments/validation/empirical_sensor_validation.py`
- `experiments/validation/compare_reg_method.py`

## `tuning_UI.py` notes

- Startup keeps last PID/MPC parameters but resets runtime targets to neutral.
- `Reset Env` resets environment + runtime force/position targets (not gains/params).
- `Reset Targets` resets only force/position targets.
- Lift control: continuous slider + `Lift -` / `Lift +` step buttons.
- Basic UI conditionally shows force vs position targets and PID vs MPC parameter groups.
- In `manual_hold`, `Lift Height = 0` aligns tactile sites to cube-center height.

## New modular framework conventions

The interactive stack now uses centralized profile/metadata resolution for robot-specific defaults:

- `src/opt_grasp/interactive/robot_profiles.py`
	- XML → default camera
	- XML → default scenario
	- XML → default controller preset
	- XML/profile → sensor naming token rules (tactile/torque + left/right aliases)
- `src/opt_grasp/interactive/xml_utils.py`
	- shared XML parse helpers (`<custom><numeric .../>` extraction)

### Canonical pincer XML names

Use these active asset paths:

- `pincer/pincer_hanging.xml`
- `pincer/pincer_balanced.xml`
- `pincer/pincer_lifting.xml`

### Canonical pincer controller preset

- `src/opt_grasp/config/controller/pincer_balanced_diagnostics.json`

## Robot topology integration

The interactive controller now resolves gripper topology per robot model (bilateral multi-joint or single gripper actuator).

For custom XML robots, optional `<custom><numeric .../></custom>` tags can override defaults:

- `gripper_force_sign` (`-1` or `1`): inverts force/control polarity globally for reversed kinematics.
- `gripper_left_sign` / `gripper_right_sign` (`-1` or `1`): side-specific actuator direction signs for bilateral grippers.
- `gripper_topology` (`0` or `1`): force single-actuator mode (`0`) or bilateral mode (`1`).

## Recommended workflow

1. Validate sensor models (`ramp`, then `empirical`).
2. Tune in `tuning_UI.py` and save controller profile.
3. Run `bench_lift.py` for final benchmark.
4. Compare against `bench_lift_pos.py` baseline.

## Repository map

- `src/opt_grasp/` — controllers, env, sensors, plotting, interactive UI.
- `experiments/` — benchmark and validation scripts.
- `workspace/assets/` — MuJoCo XMLs/assets.
- `workspace/data/` — empirical `.mat` datasets.
- `workspace/plots/` — generated figures/reports.

## Reproducibility

- Centralized paths in `src/opt_grasp/config/settings.py`.
- Controller profiles in `src/opt_grasp/config/controller/*.json`.
- Robot/profile mapping and sensor token rules in `src/opt_grasp/interactive/robot_profiles.py`.
- Use `mjpython` if required by your local MuJoCo/OpenGL setup.
