# OPT — Manipulator Sensor Optimization

OPT is a MuJoCo-based framework for tactile sensing, grasp control, and morphology/sensor co-design experiments on robotic grippers.

The codebase now follows a strict structure:

- `run/*` = executable app entrypoints
- `src/robot_grasp/*` = domain modules (control, sensing, simulation, analysis, etc.)

## Documentation Map

### User guide docs (read in order)

- [01 - Platform Guide](docs/01-platform-guide.md)
- [02 - Architecture and Code Map](docs/02-architecture-and-code-map.md)
- [03 - Configuration, Control, and Onboarding](docs/03-configuration-control-and-onboarding.md)
- [04 - Paper Summary (Hardman et al., 2025)](docs/04-paper-summary-hardman-2025.md)
- [05 - Sensor Modelling Roadmap](docs/05-sensor-modelling-roadmap.md)
- [06 - Roadmap and Collaboration](docs/06-roadmap-and-collaboration.md)
- [07 - Control Modelling Roadmap (Compact)](docs/07-control-modelling-roadmap.md)

### Reference docs

- [11 - Codebase Graph Analysis](docs/reference/11-codebase-graph-analysis.md)
- [12 - Massive Cleanup and Modularization Program](docs/reference/12-massive-cleanup-and-modularization-program.md)

## Quick Start

From repository root:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install -e .
python run/testing_ui/run_ui.py
```

If MuJoCo viewer/OpenGL is unstable, use `mjpython` for interactive scripts.

## Most Used Commands

```bash
# Interactive UI
python run/testing_ui/run_ui.py

# Validation scripts
python run/model_validation/ramp_sensor_validation.py
python run/model_validation/empirical_sensor_validation.py
python run/model_validation/compare_reg_method.py

# Quality checks
bash src/scripts/check_sanity.sh
python -m pytest src/tests -q

# Architecture graph + coupling report
python run/architecture/analyze_codebase_graph.py --repo-root . --roots src/robot_grasp run --output-dir data/plots/architecture
```

## Repository Layout (High-Level)

```text
src/robot_grasp/
├── config/         # Paths, scenarios, and XML parsing/build helpers
├── robotics/       # Control, robot profiles/plugins, and sensing models
├── simulator/      # MuJoCo pinch-task environment
├── ui/             # Dashboard + physics/runtime shared state
└── plotting/       # Validation and diagnostics plotting utilities

run/
├── architecture/   # Architecture graph analysis entrypoint
├── testing_ui/     # Executable UI testing scripts
└── model_validation/ # Executable model validation scripts
```

## Scope of This Project

- Interactive tuning of force/position grasp control
- Sensor behavior modeling from empirical datasets
- Benchmark scenario execution and diagnostics
- Design-space contract validation for co-design experiments