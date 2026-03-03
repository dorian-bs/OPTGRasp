# Quickstart

**Navigation:** [Project README](../README.md) · [Docs Index](INDEX.md) · [Quickstart](quickstart.md) · [Architecture](architecture.md) · [Controllers](controllers.md) · [Configuration](configuration.md) · [New Robot Onboarding](new_robot_onboarding.md) · [LLM Handoff](llm_handoff.md) · [Docs Maintenance](docs_maintenance.md)

## Environment Setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install -e .
```

If MuJoCo viewer/OpenGL is unstable on your machine, run interactive scripts with `mjpython`.

## Primary Commands

Run from repository root.

### Interactive tuner

```bash
python experiments/benchmarks/tuning_ui.py
```

### Benchmark setups

Run the interactive tuner and load benchmark-specific setup recipes:

- `bench_lift_ui.json`
- `bench_lift_pos_ui.json`
- `squeezing_ui.json`

These can be selected from the setup recipe controls after launching `python experiments/benchmarks/tuning_ui.py`.

### Validations

```bash
python experiments/validation/ramp_sensor_validation.py
python experiments/validation/empirical_sensor_validation.py
python experiments/validation/compare_reg_method.py
```

## Quality Gates

### Local sanity

```bash
bash scripts/check_sanity.sh
```

### Focused tests

```bash
python -m pytest tests/test_physics_thread_gripper_mapping.py tests/test_robot_profile_defaults.py tests/test_shared_state_controller_io.py
```

### Full tests

```bash
python -m pytest
```

Pytest discovery is scoped to `tests/` via `pyproject.toml`.

## Code Organization

Use these entry points when onboarding or debugging interactive behavior:

- Runtime loop orchestration: `src/opt_grasp/ui/runtime/physics_thread.py`
	- `run`: high-level simulation/control loop
	- `init_env`: environment setup orchestration
	- helper groups: sensor config, action composition, paused-frame refresh, plot/debug publishing
- UI orchestration: `src/opt_grasp/ui/ui_manager.py`
	- `build`: theme/texture/dashboard setup orchestration
	- `run`: DearPyGui render + plot refresh loop
	- helper groups: XML actuator controls, sensor overrides, camera interaction, responsive layout, plot/debug updates

For the full module map and ownership boundaries, see `architecture.md`.

## Check Decision Scheme

Use this flow to choose the minimum checks before a commit.

```mermaid
flowchart TD
	A[Edited code] --> B{What changed?}
	B -->|Imports, paths, refactor| C[Run: bash scripts/check_sanity.sh]
	B -->|Camera/scenario/profile mapping| D[Run focused tests]
	B -->|Controller config save/load| D
	B -->|Large change| E[Run both sanity + focused tests]
	D --> F[python -m pytest]
	C --> G[Commit / open PR]
	F --> G
	E --> G
```

## Output Locations

- Plot outputs: `workspace/plots/`
- Sensor model input data: `workspace/data/sensors/`
- Controller profiles: `src/opt_grasp/config/controller/*.json`
- Setup recipes: `src/opt_grasp/config/controller/setup_recipes/*.json`