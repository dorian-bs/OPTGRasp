# Quickstart

**Navigation:** [Project README](../../README.md) · [Architecture](../runtime/architecture.md) · [Controllers](../control/controllers.md) · [Configuration](../configuration/configuration.md) · [New Robot Onboarding](../configuration/new_robot_onboarding.md) · [Docs Maintenance](../process/docs_maintenance.md)

## 1) Environment Setup

Run from repository root:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install -e .
```

If MuJoCo viewer/OpenGL is unstable on your machine, run interactive scripts with `mjpython`.

## 2) Launch Interactive Tuning

```bash
python experiments/benchmarks/tuning_ui.py
```

Recommended setup recipes in the UI:

- `bench_lift_ui.json`
- `bench_lift_pos_ui.json`
- `squeezing_ui.json`

Recipes are loaded from `src/opt_grasp/config/controller/setup_recipes/`.

## 3) Run Validation Scripts

```bash
python experiments/validation/ramp_sensor_validation.py
python experiments/validation/empirical_sensor_validation.py
python experiments/validation/compare_reg_method.py
```

## 4) Quality Gates

Sanity compile checks:

```bash
bash scripts/check_sanity.sh
```

Focused regression tests:

```bash
python -m pytest tests/test_physics_thread_gripper_mapping.py tests/test_robot_profile_defaults.py tests/test_shared_state_controller_io.py
```

Full test run:

```bash
python -m pytest
```

Pytest discovery is scoped to `tests/` by `pyproject.toml`.

## 5) Output and Config Locations

- Plots: `workspace/plots/`
- Sensor datasets: `workspace/data/sensors/`
- Controller profiles: `src/opt_grasp/config/controller/*.json`
- Setup recipes: `src/opt_grasp/config/controller/setup_recipes/*.json`

## 6) Core Entry Points

- Runtime loop: `src/opt_grasp/ui/runtime/physics_thread.py`
- Shared runtime state: `src/opt_grasp/ui/runtime/shared_state.py`
- UI manager: `src/opt_grasp/ui/ui_manager.py`
- Interactive launcher: `experiments/benchmarks/tuning_ui.py`