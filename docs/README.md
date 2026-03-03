# Manipulator Sensor Optimization (OPT)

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

### Documentation Sitemap

```mermaid
flowchart TD
	R[README.md] --> GS[docs/getting-started/quickstart.md]
	R --> RT[docs/runtime/architecture.md]
	R --> CT[docs/control/controllers.md]
	R --> CFG[docs/configuration/configuration.md]
	CFG --> NRO[docs/configuration/new_robot_onboarding.md]
	R --> PR[docs/process/docs_maintenance.md]
	R --> LH[docs/process/llm_handoff.md]
	R --> RM[docs/process/roadmap.md]
```

### Documentation Tree

```text
OPT/
├── README.md
└── docs/
	├── getting-started/
	│   └── quickstart.md
	├── runtime/
	│   └── architecture.md
	├── control/
	│   └── controllers.md
	├── configuration/
	│   ├── configuration.md
	│   └── new_robot_onboarding.md
	└── process/
		├── docs_maintenance.md
		├── llm_handoff.md
		└── roadmap.md
```

## What OPT provides

- Sensor modeling from empirical tactile/torque datasets
- Interactive tuning UI for scenario + controller iteration
- Force and position control workflows
- PID and robust nonlinear MPC controllers
- Repeatable benchmark/validation scripts

Core package code is in `src/robot_grasp`; executable scripts are in `experiments`.

## Quick Start

From repository root:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install -e .
python experiments/benchmarks/run_ui.py
```

If viewer/OpenGL is unstable, use `mjpython` for interactive scripts.

## Common Commands

### Interactive tuner

```bash
python experiments/benchmarks/run_ui.py
```

### Validation scripts

```bash
python experiments/validation/ramp_sensor_validation.py
python experiments/validation/empirical_sensor_validation.py
python experiments/validation/compare_reg_method.py
```

### Local checks

```bash
bash src/scripts/check_sanity.sh
python -m pytest
```

## Repository Layout

- `src/robot_grasp/` — package source
- `src/scripts/` — project utility scripts
- `src/tests/` — regression tests
- `experiments/` — benchmark + validation entry scripts
- `data/assets/` — MuJoCo XML assets
- `data/sensor_models/sensor_data/` — sensor/model datasets
- `data/plots/` — generated outputs
- `data/zarchival/` — legacy archive material
