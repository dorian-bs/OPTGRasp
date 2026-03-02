# Manipulator Sensor Optimization

MuJoCo-based framework for tactile sensing and grasp control on pincer-like manipulators.

## Quick setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Main commands

Run from repository root.

### Benchmarks
- `experiments/benchmarks/bench_lift.py` — force-feedback benchmark (PID/MPC)
- `experiments/benchmarks/bench_lift_pos.py` — position-only baseline
- `experiments/benchmarks/tuning_ui.py` — interactive DearPyGui tuner

### Validations
- `experiments/validation/ramp_sensor_validation.py`
- `experiments/validation/empirical_sensor_validation.py`
- `experiments/validation/compare_reg_method.py`

## Recommended workflow

1. Run sensor validations (`ramp`, then `empirical`).
2. Tune controller parameters in `tuning_ui.py`.
3. Save controller profile to `src/opt_grasp/config/controller/*.json`.
4. Run `bench_lift.py` and compare with `bench_lift_pos.py`.

## Architecture (canonical modules)

### Core domains
- `src/opt_grasp/config/robot_profiles.py` — XML/profile defaults and sensor naming rules
- `src/opt_grasp/control/actuator_limits.py` — actuator bound inference (lift, PID ranges)
- `src/opt_grasp/control/topology.py` — gripper topology inference and actuator mapping
- `src/opt_grasp/utils/xml_config.py` — shared XML parsing (`<custom><numeric .../>`)

### Interactive runtime
- `src/opt_grasp/interactive/runtime/shared_state.py` — thread-safe UI/physics shared state
- `src/opt_grasp/interactive/runtime/physics_thread.py` — simulation/control runtime loop
- `src/opt_grasp/interactive/runtime/sensor_utils.py` — sensor extraction + bounds helpers
- `src/opt_grasp/interactive/runtime/control_utils.py` — command distribution helpers

### Interactive UI
- `src/opt_grasp/interactive/ui/manager.py` — canonical `UIManager`
- `src/opt_grasp/interactive/ui/callbacks.py` — callback extraction area
- `src/opt_grasp/interactive/ui/plots.py` — plotting extraction area

## Canonical pincer assets

- XMLs:
  - `pincer/pincer_hanging.xml`
  - `pincer/pincer_balanced.xml`
  - `pincer/pincer_lifting.xml`
- Controller preset:
  - `src/opt_grasp/config/controller/pincer_balanced_diagnostics.json`

## XML custom numeric overrides

Optional `<custom><numeric .../></custom>` tags supported in robot XMLs:

- `gripper_force_sign` (`-1` or `1`)
- `gripper_left_sign`, `gripper_right_sign` (`-1` or `1`)
- `gripper_topology` (`0` single-actuator, `1` bilateral)

## Repository map

- `src/opt_grasp/` — package code
- `experiments/` — benchmark and validation entry scripts
- `workspace/assets/` — MuJoCo assets/XMLs
- `workspace/data/` — empirical datasets
- `workspace/plots/` — generated outputs

## Notes

- Use lowercase `snake_case` for scripts/modules.
- Keep reusable code in `src/opt_grasp`; keep `experiments` as thin entrypoints.
- Use `mjpython` if required by your local MuJoCo/OpenGL setup.
