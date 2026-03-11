# Quickstart

**Navigation:** [README](../../README.md) · [Architecture](../runtime/architecture.md) · [Code Reference](../reference/code_reference.md) · [Configuration](../configuration/configuration.md)

## 1) Setup Environment

Run from repository root:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install -e .
```

For unstable OpenGL/viewer environments, prefer `mjpython` for interactive scripts.

## 2) Run Main App

Entrypoint:

```bash
python run/benchmarks/run_ui.py
```

## 3) Run Validation Apps

Entrypoints:

```bash
python run/validation/ramp_sensor_validation.py
python run/validation/empirical_sensor_validation.py
python run/validation/compare_reg_method.py
python run/validation/fingertip_benchmark.py
```

## 4) Quality Checks

```bash
bash src/scripts/check_sanity.sh
python -m pytest src/tests -q
```

Targeted tests:

```bash
python -m pytest src/tests/test_shared_state_controller_io.py src/tests/test_robot_profile_defaults.py -q
```

## 5) Important Paths

- Assets/XML: `data/assets/`
- Sensor datasets: `data/sensor_models/sensor_data/`
- Plot outputs: `data/plots/`
- Controller configs: `src/robot_grasp/config/controller/`
- Setup recipes: `src/robot_grasp/config/controller/setup_recipes/`

## 6) Runtime Anchors

- UI entry: `run/benchmarks/run_ui.py`
- Shared state: `src/robot_grasp/ui/runtime/shared/state.py`
- Physics loop: `src/robot_grasp/ui/runtime/physics/thread.py`
- UI manager: `src/robot_grasp/ui/dashboard/manager.py`