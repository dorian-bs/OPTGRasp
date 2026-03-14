# OPT — Manipulator Sensor Optimization

OPT is a MuJoCo-based framework for tactile sensing, grasp control, and morphology/sensor co-design experiments on robotic grippers.

The codebase now follows a strict structure:

- `run/*` = executable app entrypoints
- `src/robot_grasp/*` = domain modules (control, sensing, simulation, analysis, etc.)

## Documentation Map

### Core docs (read in order)

- [01 - Platform Guide](docs/01-platform-guide.md)
- [02 - Architecture and Code Map](docs/02-architecture-and-code-map.md)
- [03 - Configuration, Control, and Onboarding](docs/03-configuration-control-and-onboarding.md)
- [04 - Paper Summary (Hardman et al., 2025)](docs/04-paper-summary-hardman-2025.md)
- [05 - Sensor Modelling Roadmap](docs/05-sensor-modelling-roadmap.md)
- [06 - Roadmap and Collaboration](docs/06-roadmap-and-collaboration.md)
- [11 - Codebase Graph Analysis](docs/11-codebase-graph-analysis.md)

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

# Quality checks
bash src/scripts/check_sanity.sh
python -m pytest src/tests -q

# Architecture graph + coupling report
python run/architecture/analyze_codebase_graph.py --repo-root . --roots src/robot_grasp run --output-dir plots/architecture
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