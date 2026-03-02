# Manipulator Sensor Optimization

MuJoCo-based framework for tactile sensing and grasp control on pincer-like manipulators.

## Documentation

[![Docs Index](https://img.shields.io/badge/docs-index-blue)](docs/README.md)
[![Quickstart](https://img.shields.io/badge/docs-quickstart-0ea5e9)](docs/quickstart.md)
[![Architecture](https://img.shields.io/badge/docs-architecture-6366f1)](docs/architecture.md)
[![Controllers](https://img.shields.io/badge/docs-controllers-8b5cf6)](docs/controllers.md)
[![Configuration](https://img.shields.io/badge/docs-configuration-a855f7)](docs/configuration.md)

For complete, structured project documentation, start at `docs/README.md`.

## What this project does

This project studies how sensor modeling and control strategy affect grasp quality in simulation.
It combines:

- tactile/torque sensor modeling from empirical datasets,
- force/position grasp control (PID and MPC),
- repeatable benchmark scenarios for lift/squeeze behavior,
- an interactive tuning UI for controller and scenario iteration.

The codebase is organized so reusable logic lives in `src/opt_grasp`, while executable experiments live in `experiments`.

## Quick setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install -e .
```

`pip install -e .` keeps local imports (`opt_grasp`) stable across scripts, tests, and editor tooling.

## Main commands

Run from repository root.

If MuJoCo viewer/OpenGL is unstable on your machine, run interactive scripts with `mjpython` instead of `python`.

### Quality gate
- Local sanity check: `bash scripts/check_sanity.sh`
- CI sanity check: GitHub Action in `.github/workflows/sanity.yml` runs compile checks and focused tests on push/PR
- Focused integration tests: `python -m unittest discover -s tests -p 'test_*.py' -v`

### When to run which check

```mermaid
flowchart TD
  A[Edited code] --> B{What changed?}
  B -->|Imports, paths, refactor| C[Run: bash scripts/check_sanity.sh]
  B -->|Camera/scenario/profile mapping| D[Run focused tests]
  B -->|Controller config save/load| D
  B -->|Large change| E[Run both sanity + focused tests]
  D --> F[python -m unittest discover -s tests -p 'test_*.py' -v]
  C --> G[Commit / open PR]
  F --> G
  E --> G
```

### Benchmarks
- `experiments/benchmarks/bench_lift.py` — force-feedback benchmark (PID/MPC) with benchmark plots
- `experiments/benchmarks/bench_lift_pos.py` — position-only baseline for comparison
- `experiments/benchmarks/tuning_ui.py` — interactive DearPyGui tuner for controller/scenario profiles

Run examples:

```bash
python experiments/benchmarks/tuning_ui.py
python experiments/benchmarks/bench_lift.py
python experiments/benchmarks/bench_lift_pos.py
```

### Validations
- `experiments/validation/ramp_sensor_validation.py` — controlled force-ramp sanity check
- `experiments/validation/empirical_sensor_validation.py` — empirical model behavior checks
- `experiments/validation/compare_reg_method.py` — regression/modeling method comparison

## Recommended workflow

1. Run sensor validations (`ramp`, then `empirical`).
2. Tune controller parameters in `tuning_ui.py`.
3. Save controller profile to `src/opt_grasp/config/controller/*.json`.
4. Run `bench_lift.py` and compare with `bench_lift_pos.py`.

Expected outputs are written under `workspace/plots` and can be used to compare tracking, force stability, and robustness.

## Runtime flow (high level)

1. A selected XML scene is parsed and sensor/actuator topology is inferred.
2. `SharedState` stores UI-selected targets and controller settings.
3. `PhysicsThread` runs simulation/control updates and emits live diagnostics.
4. `UIManager` renders controls, camera, and plots based on shared runtime state.

## Controller behavior (current implementation)

### PID (`PIDController`)

- Output saturation (`output_limit`)
- Slew-rate limiting (`max_velocity`)
- I-component saturation (`integral_output_limit`, defaults to `output_limit`)
- Non-negative integral buffer (`integral >= 0`) to prevent negative wind-down
- Contact-aware gain/setpoint shaping during runtime

### MPC (`RobustGraspMPC`)

- Offset-free nonlinear MPC with disturbance estimation (`d_est`) for steady-state force tracking
- Horizon-based optimization with force dynamics model and IPOPT solve (CasADi `Opti`)
- Hard command constraints: slew-rate (`max_velocity`) and absolute output bound (`output_limit`)
- Physics-aware minimum-force constraint to reduce slip risk under mass/friction assumptions
- Symmetric pre-contact command mode (before force contact) and dedicated release/open mode for non-positive targets
- Warm-started solve with robust fallback (error-proportional bounded command) when NLP solve fails

Practical note: select PID vs MPC via the interactive tuner (`controller_type`) and save/load profiles from `src/opt_grasp/config/controller/*.json`.

Common tuning knobs in saved profiles:

- PID: `pid_kp`, `pid_ki`, `pid_kd`
- MPC: `mpc_horizon`, `mpc_q`, `mpc_r`, `mpc_lf`, `mpc_ld`
- Shared command limits: `out_limit`, `max_vel`

## Architecture (core modules)

### Core domains
- `src/opt_grasp/config/robot_profiles.py` — XML/profile defaults, sensor naming rules, and binding hints
- `src/opt_grasp/control/actuator_limits.py` — actuator bound inference (lift range and PID slider bounds)
- `src/opt_grasp/control/topology.py` — gripper topology inference and actuator direction mapping
- `src/opt_grasp/utils/xml_config.py` — shared XML parsing (`<custom><numeric .../>`) helpers

### Interactive runtime
- `src/opt_grasp/interactive/runtime/shared_state.py` — thread-safe state contract between UI and simulation
- `src/opt_grasp/interactive/runtime/physics_thread.py` — simulation/control loop orchestration
- `src/opt_grasp/interactive/runtime/sensor_utils.py` — sensor extraction, scalar conversion, and data-bound helpers
- `src/opt_grasp/interactive/runtime/control_utils.py` — control-side weighting and command distribution helpers

### Interactive UI
- `src/opt_grasp/interactive/ui/manager.py` — `UIManager` dashboard assembly and event wiring
- `src/opt_grasp/interactive/ui/callbacks.py` — callback helpers
- `src/opt_grasp/interactive/ui/plots.py` — plotting helpers

## Pincer assets

- XMLs:
  - `pincer/pincer_hanging.xml`
  - `pincer/pincer_balanced.xml`
  - `pincer/pincer_lifting.xml`
- Controller preset:
  - `src/opt_grasp/config/controller/pincer_balanced_diagnostics.json`

## XML custom numeric overrides

Optional `<custom><numeric .../></custom>` tags supported in robot XMLs:

- `gripper_force_sign` (`-1` or `1`) — global force-control polarity
- `gripper_left_sign`, `gripper_right_sign` (`-1` or `1`) — side-specific actuator polarity
- `gripper_topology` (`0` single-actuator, `1` bilateral) — topology override when auto-detection is ambiguous

Also supported by control range logic (when present):

- `pid_kp_min`, `pid_kp_max`
- `pid_ki_min`, `pid_ki_max`
- `pid_kd_min`, `pid_kd_max`

## Repository map

- `src/opt_grasp/` — package code
- `experiments/` — benchmark and validation entry scripts
- `workspace/assets/` — MuJoCo assets/XMLs
- `workspace/data/` — empirical datasets used by sensor models
- `workspace/plots/` — generated benchmark/validation outputs
- `workspace/archival/` — legacy experiments and utilities kept for reference

## Notes

- Use lowercase `snake_case` for scripts/modules.
- Keep reusable code in `src/opt_grasp`; keep `experiments` as thin entrypoints.
- Use `mjpython` if required by your local MuJoCo/OpenGL setup.
- If changing module locations, update benchmark imports first, then run `bash scripts/check_sanity.sh`.
