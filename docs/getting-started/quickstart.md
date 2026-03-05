# Quickstart

**Navigation:** [Project README](../../README.md) · [Quickstart](../getting-started/quickstart.md) · [Architecture](../runtime/architecture.md) · [Controllers](../control/controllers.md) · [Configuration](../configuration/configuration.md) · [New Robot Onboarding](../configuration/new_robot_onboarding.md)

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
python run/benchmarks/run_ui.py
```

Recommended setup recipes in the UI:

- `bench_lift_ui.json`
- `bench_lift_pos_ui.json`
- `squeezing_ui.json`

Recipes are loaded from `src/robot_grasp/config/controller/setup_recipes/`.

## 3) Run Validation Scripts

```bash
python run/validation/ramp_sensor_validation.py
python run/validation/empirical_sensor_validation.py
python run/validation/compare_reg_method.py
```

## 4) Quality Gates

Sanity compile checks:

```bash
bash src/scripts/check_sanity.sh
```

Focused regression tests:

```bash
python -m pytest src/tests/test_physics_thread_gripper_mapping.py src/tests/test_robot_profile_defaults.py src/tests/test_shared_state_controller_io.py
```

Full test run:

```bash
python -m pytest
```

Pytest discovery is scoped to `src/tests/` by `pyproject.toml`.

## 5) Output and Config Locations

- Plots: `data/plots/`
- Sensor datasets: `data/sensor_models/sensor_data/`
- Controller profiles: `src/robot_grasp/config/controller/*.json`
- Setup recipes: `src/robot_grasp/config/controller/setup_recipes/*.json`

## 6) Core Entry Points

- Runtime loop: `src/robot_grasp/ui/runtime/physics/thread.py`
- Shared runtime state: `src/robot_grasp/ui/runtime/shared/state.py`
- UI manager: `src/robot_grasp/ui/dashboard/manager.py`
- Interactive launcher: `run/benchmarks/run_ui.py`