# OPT — Manipulator Sensor Optimization

OPT is a MuJoCo-based framework for tactile sensing, grasp control, and morphology/sensor co-design experiments on robotic grippers.

The codebase now follows a strict structure:

- `run/*` = executable app entrypoints
- `src/robot_grasp/*` = domain modules (control, sensing, simulation, analysis, etc.)

## Documentation Map

### Start here

- [Quickstart](docs/getting-started/quickstart.md)
- [Architecture](docs/runtime/architecture.md)

### Engineering references

- [Code Reference (files, classes, functions)](docs/reference/code_reference.md)
- [Controllers](docs/control/controllers.md)
- [Configuration](docs/configuration/configuration.md)
- [New Robot Onboarding](docs/configuration/new_robot_onboarding.md)

### Team/process references

- [Docs Maintenance](docs/process/docs_maintenance.md)
- [LLM Handoff](docs/process/llm_handoff.md)
- [Roadmap](docs/process/roadmap.md)

## Quick Start

From repository root:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install -e .
python run/benchmarks/run_ui.py
```

If MuJoCo viewer/OpenGL is unstable, use `mjpython` for interactive scripts.

## Most Used Commands

```bash
# Interactive UI
python run/benchmarks/run_ui.py

# Validation scripts
python run/validation/ramp_sensor_validation.py
python run/validation/empirical_sensor_validation.py
python run/validation/compare_reg_method.py
python run/validation/fingertip_benchmark.py

# Quality checks
bash src/scripts/check_sanity.sh
python -m pytest src/tests -q
```

## Repository Layout (High-Level)

```text
src/robot_grasp/
├── core/           # Shared primitives (paths, XML parsing)
├── control/        # PID/MPC + control inference + policies
├── sensing/        # Sensor models and channel utilities
├── simulation/     # Environment + XML build helpers
├── robots/         # Robot profiles and control plugin manifests
├── benchmarks/     # Scenario registry and deterministic runners
├── analysis/       # Plotting/reporting utilities
├── design_space/   # Co-design manifests and validation contracts
├── evaluation/     # Objective/fitness interfaces
├── optimization/   # Optimization interfaces
└── ui/             # Dashboard + physics runtime loops

run/
├── benchmarks/     # Executable benchmark/UI scripts
└── validation/     # Executable validation scripts
```

## Scope of This Project

- Interactive tuning of force/position grasp control
- Sensor behavior modeling from empirical datasets
- Benchmark scenario execution and diagnostics
- Design-space contract validation for co-design experiments