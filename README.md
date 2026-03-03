# Manipulator Sensor Optimization

MuJoCo-based framework for tactile sensing and grasp control on pincer-like manipulators.

## Documentation

Getting started:

- Setup and daily commands: [docs/getting-started/quickstart.md](docs/getting-started/quickstart.md)

Technical references:

- Runtime/module map: [docs/runtime/architecture.md](docs/runtime/architecture.md)
- PID/MPC behavior and tuning knobs: [docs/control/controllers.md](docs/control/controllers.md)
- Scenarios, profiles, persistence, XML overrides: [docs/configuration/configuration.md](docs/configuration/configuration.md)
- New robot onboarding: [docs/configuration/new_robot_onboarding.md](docs/configuration/new_robot_onboarding.md)

Additional references:

- AI handoff playbook: [docs/process/llm_handoff.md](docs/process/llm_handoff.md)
- Docs maintenance contract: [docs/process/docs_maintenance.md](docs/process/docs_maintenance.md)
- Long-range roadmap: [docs/process/roadmap.md](docs/process/roadmap.md)

### Project Tree

```text
project/
├── README.md                              (project overview)
├── pyproject.toml                         (package/build config)
├── requirements.txt                       (Python dependencies)
├── setup.cfg                              (tooling/lint/test config)
├── docs/                                  (user and developer documentation)
│   └── (see linked docs above)
├── src/                                   (main source tree)
│   ├── robot_grasp/                       (core package)
│   │   ├── config/
│   │   ├── control/
│   │   ├── envs/
│   │   ├── sensors/
│   │   ├── ui/
│   │   └── utils/
│   ├── scripts/                           (project utility scripts)
│   │   └── check_sanity.sh
│   └── tests/                             (regression tests)
├── run/                                   (entry points for experiments)
│   ├── benchmarks/                        (interactive UI + benchmark scripts)
│   │   ├── run_ui.py
│   │   └── bench_lift.py
│   └── validation/                        (sensor/fit validation scripts)
│       ├── ramp_sensor_validation.py
│       ├── empirical_sensor_validation.py
│       └── compare_reg_method.py
└── data/                                  (assets, datasets, generated outputs)
    ├── assets/                            (MuJoCo XML assets)
    ├── sensor_models/                     (sensor/model datasets)
    ├── plots/                             (generated plots/reports)
    └── zarchival/                         (legacy archive, usually ignore)
```

## What this project provides

- Sensor modeling from empirical tactile/torque datasets
- Interactive tuning UI for scenario + controller iteration
- Force and position control workflows
- PID and robust nonlinear MPC controllers
- Repeatable benchmark/validation scripts

Core package code is in `src/robot_grasp`; executable scripts are in `run`.

## Quick Start

From repository root:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install -e .
python run/benchmarks/run_ui.py
```

If viewer/OpenGL is unstable, use `mjpython` for interactive scripts.

## Common Commands

### Interactive testing UI

```bash
python run/benchmarks/run_ui.py
```

### Validation scripts

```bash
python run/validation/ramp_sensor_validation.py
python run/validation/empirical_sensor_validation.py
python run/validation/compare_reg_method.py
```

### Local checks

```bash
bash src/scripts/check_sanity.sh
python -m pytest
```