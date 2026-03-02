# Manipulator Sensor Optimization

MuJoCo-based framework for tactile sensing and grasp control on pincer-like manipulators.

## Documentation

[![Docs Index](https://img.shields.io/badge/docs-index-blue)](docs/README.md)
[![Quickstart](https://img.shields.io/badge/docs-quickstart-0ea5e9)](docs/quickstart.md)
[![Architecture](https://img.shields.io/badge/docs-architecture-6366f1)](docs/architecture.md)
[![Controllers](https://img.shields.io/badge/docs-controllers-8b5cf6)](docs/controllers.md)
[![Configuration](https://img.shields.io/badge/docs-configuration-a855f7)](docs/configuration.md)
[![LLM Handoff](https://img.shields.io/badge/docs-llm_handoff-14b8a6)](docs/llm_handoff.md)
[![Roadmap](https://img.shields.io/badge/docs-roadmap-7c3aed)](docs/roadmap.md)

For complete, structured project documentation, start at `docs/README.md`.

## Project at a glance

This project studies how sensor modeling and control strategy affect grasp quality in simulation.
It combines:

- tactile/torque sensor modeling from empirical datasets,
- force/position grasp control (PID and MPC),
- repeatable benchmark scenarios for lift/squeeze behavior,
- an interactive tuning UI for controller and scenario iteration.

The codebase is organized so reusable logic lives in `src/opt_grasp`, while executable experiments live in `experiments`.

Recent refactor note:

- `UIManager` and `PhysicsThread` were split into smaller internal helper methods to keep orchestration logic readable and make maintenance/debugging easier.
- Public entry points remain the same (`UIManager.build/run`, `PhysicsThread.run`, `tuning_ui.py` wiring).

## Quick setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install -e .
```

`pip install -e .` keeps local imports (`opt_grasp`) stable across scripts, tests, and editor tooling.

## Common commands

Run from repository root.

If MuJoCo viewer/OpenGL is unstable on your machine, run interactive scripts with `mjpython` instead of `python`.

### Interactive + benchmark setups

```bash
python experiments/benchmarks/tuning_ui.py
```

Use setup recipes from `src/opt_grasp/config/controller/setup_recipes/` inside the UI:

- `bench_lift_ui.json`
- `bench_lift_pos_ui.json`
- `squeezing_ui.json`

### Validations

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

Check command decision flow is documented in `docs/quickstart.md`.

## Suggested workflow

1. Run sensor validations (`ramp`, then `empirical`).
2. Tune controller parameters in `tuning_ui.py`.
3. Save controller profile to `src/opt_grasp/config/controller/*.json`.
4. Load `bench_lift_ui.json` and `bench_lift_pos_ui.json` in the UI and compare results.

Expected outputs are written under `workspace/plots`.

## Repository map

- `src/opt_grasp/` — package code
- `experiments/` — benchmark and validation entry scripts
- `workspace/assets/` — MuJoCo assets/XMLs
- `workspace/data/` — empirical datasets used by sensor models
- `workspace/plots/` — generated benchmark/validation outputs
- `workspace/archival/` — legacy experiments and utilities kept for reference

## Deep-dive topics

- Runtime/module architecture: `docs/architecture.md`
- PID/MPC behavior and tuning: `docs/controllers.md`
- Scenarios, profiles, schema, XML overrides: `docs/configuration.md`
- AI/LLM cross-window handoff guide: `docs/llm_handoff.md`
- Morphology-sensor co-design implementation plan: `docs/roadmap.md`
- Documentation update rules: `docs/docs_maintenance.md`
