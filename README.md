# Manipulator Sensor Optimization (OPT)

MuJoCo-based framework for tactile sensing and grasp control on pincer-like manipulators.

## Documentation

Start here: [docs/INDEX.md](docs/INDEX.md)

- Setup and daily commands: [docs/quickstart.md](docs/quickstart.md)
- Runtime/module map: [docs/architecture.md](docs/architecture.md)
- PID/MPC behavior and tuning knobs: [docs/controllers.md](docs/controllers.md)
- Scenarios, profiles, persistence, XML overrides: [docs/configuration.md](docs/configuration.md)
- New robot onboarding: [docs/new_robot_onboarding.md](docs/new_robot_onboarding.md)
- AI handoff + triage checklist: [docs/llm_handoff.md](docs/llm_handoff.md)
- Documentation maintenance rules: [docs/docs_maintenance.md](docs/docs_maintenance.md)
- Long-range implementation plan: [docs/roadmap.md](docs/roadmap.md)

## Project at a glance

OPT combines:

- tactile/torque sensor modeling from empirical datasets,
- grasp control in force and position modes,
- PID and robust nonlinear MPC controllers,
- reusable benchmark scenarios and setup recipes,
- an interactive DearPyGui tuning environment.

Reusable package logic lives in `src/opt_grasp/`; executable experiments live in `experiments/`.

## Quick setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install -e .
```

If viewer/OpenGL is unstable on your machine, use `mjpython` for interactive scripts.

## Common commands

Run commands from repository root.

### Interactive tuner

```bash
python experiments/benchmarks/tuning_ui.py
```

In the UI, load setup recipes from `src/opt_grasp/config/controller/setup_recipes/`:

- `bench_lift_ui.json`
- `bench_lift_pos_ui.json`
- `squeezing_ui.json`

### Validation scripts

```bash
python experiments/validation/ramp_sensor_validation.py
python experiments/validation/empirical_sensor_validation.py
python experiments/validation/compare_reg_method.py
```

### Local quality checks

```bash
bash scripts/check_sanity.sh
python -m pytest
```

## Repository map

- `src/opt_grasp/` — package source
- `experiments/` — benchmark and validation entry scripts
- `tests/` — regression tests
- `workspace/assets/` — MuJoCo XML assets
- `workspace/data/` — sensor/model datasets
- `workspace/plots/` — generated benchmark and validation outputs
- `workspace/zarchival/` — legacy archive material
