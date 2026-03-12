# OPT Platform Guide

**Navigation:** [Architecture and Code Map](./02-architecture-and-code-map.md) · [Configuration, Control, and Onboarding](./03-configuration-control-and-onboarding.md) · [Paper Summary](./04-paper-summary-hardman-2025.md) · [Sensor Modelling Roadmap](./05-sensor-modelling-roadmap.md) · [Control Modelling Roadmap (Compact)](./10-control-modelling-roadmap.md) · [Roadmap and Collaboration](./06-roadmap-and-collaboration.md)

This guide is the fastest way to become productive in OPT.

## 1) What OPT Is

OPT is a MuJoCo-based research and engineering platform for:

- grasp controller tuning (PID and MPC),
- tactile and force sensor modelling,
- benchmark scenario execution,
- morphology and sensor co-design workflows.

The repository follows one strict rule:

- `run/*` contains executable scripts.
- `src/robot_grasp/*` contains reusable package logic.

## 2) First 10 Minutes

Run from repository root:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install -e .
python run/benchmarks/run_ui.py
```

If OpenGL viewer behavior is unstable on your machine, use `mjpython` for interactive sessions.

## 3) Most Used Commands

```bash
# Main UI
python run/benchmarks/run_ui.py

# Validation scripts
python run/validation/ramp_sensor_validation.py
python run/validation/empirical_sensor_validation.py
python run/validation/compare_reg_method.py

# Sanity + tests
bash src/scripts/check_sanity.sh
python -m pytest src/tests -q
```

## 4) Repository Map (Visual)

```text
OPT/
├── run/
│   ├── benchmarks/      # Runnable UI/benchmark scripts
│   └── validation/      # Runnable validation scripts
├── src/robot_grasp/
│   ├── control/         # PID/MPC, intent policy, control inference
│   ├── sensing/         # Sensor families, presets, model routing
│   ├── simulation/      # MuJoCo env and XML assembly
│   ├── robots/          # Robot profiles and control plugins
│   ├── benchmarks/      # Scenario registry and playback
│   ├── ui/              # Shared state, physics loop, dashboard
│   ├── analysis/        # Plotting and reporting utilities
│   └── core/            # Shared XML/path helpers
├── data/
│   ├── assets/          # XML assets and menagerie imports
│   ├── sensor_models/   # Sensor datasets and artifacts
│   └── plots/           # Validation/benchmark outputs
└── docs/                # This documentation set
```

## 5) Read Order By Goal

- New contributor: continue with [02 - Architecture and Code Map](./02-architecture-and-code-map.md).
- Controller/config work: jump to [03 - Configuration, Control, and Onboarding](./03-configuration-control-and-onboarding.md).
- Controller development roadmap: use [10 - Control Modelling Roadmap (Compact)](./10-control-modelling-roadmap.md).
- Paper and benchmark context: jump to [04 - Paper Summary (Hardman et al., 2025)](./04-paper-summary-hardman-2025.md).
- Sensor model research/calibration: jump to [05 - Sensor Modelling Roadmap](./05-sensor-modelling-roadmap.md).
- Planning/release coordination: use [06 - Roadmap and Collaboration](./06-roadmap-and-collaboration.md).

## 6) Fast Troubleshooting

When `run_ui.py` fails:

1. Confirm environment is active and package install completed.
2. Re-run `bash src/scripts/check_sanity.sh`.
3. Run a focused test set:

```bash
python -m pytest src/tests/test_shared_state_controller_io.py src/tests/test_robot_profile_defaults.py -q
```

4. If XML-specific failure appears, inspect include/path behavior in simulation XML handling and robot profile matching.
