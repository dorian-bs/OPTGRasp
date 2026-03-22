# OPT - Manipulator Sensor Optimization

OPT is a MuJoCo-based robotics platform for tactile sensing, force/position grasp control, and morphology plus sensor co-design workflows.

This repository now supports three production workflows:

1. Interactive runtime tuning via DearPyGui UI.
2. Headless optimization batches for morphology/controller search.
3. Sensor surrogate training and model-validation reporting.

**Navigation:** [Getting Started](docs/getting-started.md) · [Architecture](docs/simulator-architecture.md) · [Control + Onboarding](docs/control-and-robot-onboarding.md) · [Sensor Modeling](docs/sensor-modeling.md) · [Control Modeling](docs/control-modeling.md) · [Optimization + Validation](docs/optimization-and-validation.md) · [Test Coverage Map](docs/test-coverage-map.md) · [Collaboration](docs/collaboration-playbook.md) · [Paper Summary](docs/paper-summary-hardman-2025.md)

## Quick Start

From repository root, bootstrap once:

```bash
# Windows (PowerShell)
powershell -ExecutionPolicy Bypass -File src/scripts/bootstrap.ps1

# macOS/Linux
bash src/scripts/bootstrap.sh
```

Then run the interactive UI:

```bash
python run/testing_ui/run_ui.py
```

If your OpenGL session is unstable, prefer `mjpython` for interactive viewer execution.

## Primary Entry Points

```text
run/testing_ui/run_ui.py
	-> run_interactive_ui()
	-> SharedState + PhysicsThread + UIManager

run/optimization/run_headless_optimization.py
	-> discover_optimizable_xmls()
	-> run_headless_optimization_batch()

run/model_validation/train_a2_surrogate.py
	-> trains and exports A2 surrogate artifact + validation report

run/architecture/analyze_codebase_graph.py
	-> import/call graph + coupling hotspot report
```

## Runtime Model in One Screen

```text
UI loop (UIManager) <-> SharedState <-> Physics loop (PhysicsThread)

Control path:
force intent policy -> PID/MPC -> topology mapping -> runtime clamp -> MuJoCo controls

Sensor path:
MuJoCo contacts/sensordata -> sensor family processor (ideal/P1/N1/A2)
-> force/tactile channels -> plots + controller feedback
```

## Most Used Commands

```bash
# Main UI
python run/testing_ui/run_ui.py

# Full sanity gate (compile + tests)
bash src/scripts/check_sanity.sh

# Train/export A2 surrogate
python run/model_validation/train_a2_surrogate.py

# Headless optimization (single XML)
python run/optimization/run_headless_optimization.py \
	--config data/plots/optimization/example_config.json \
	--xml pincer/two_finger/scene.xml

# Headless optimization (all supported XMLs)
python run/optimization/run_headless_optimization.py \
	--config data/plots/optimization/example_config.json \
	--all-xml

# Run tests directly
python -m pytest src/tests -q

# Architecture dependency graph + report
python run/architecture/analyze_codebase_graph.py \
	--repo-root . \
	--roots src/robot_grasp run \
	--output-dir data/plots/architecture
```

## Repository Layout

```text
run/                 executable entrypoints and scripts
src/robot_grasp/     runtime, control, sensing, optimization, UI modules
src/tests/           behavior/regression contract tests
docs/                operational guides and architecture references
data/                XML assets, sensor data, plots, and artifacts
```

## Documentation Map

- Setup and troubleshooting: [docs/getting-started.md](docs/getting-started.md)
- Runtime architecture and thread contract: [docs/simulator-architecture.md](docs/simulator-architecture.md)
- Controller tuning and robot/XML onboarding: [docs/control-and-robot-onboarding.md](docs/control-and-robot-onboarding.md)
- Sensor families and calibration roadmap: [docs/sensor-modeling.md](docs/sensor-modeling.md)
- MPC/PID behavior guardrails and acceptance metrics: [docs/control-modeling.md](docs/control-modeling.md)
- Optimization and model-validation workflows: [docs/optimization-and-validation.md](docs/optimization-and-validation.md)
- Test suites and behavior contracts: [docs/test-coverage-map.md](docs/test-coverage-map.md)
- Collaboration and merge quality gates: [docs/collaboration-playbook.md](docs/collaboration-playbook.md)

Reference material:

- Architecture graph generation: [docs/reference/codebase-graph-analysis.md](docs/reference/codebase-graph-analysis.md)
- Defaults surface by subsystem: [docs/reference/defaults-reference.md](docs/reference/defaults-reference.md)
- N1 equation sheet: [docs/reference/n1-equation-sheet.md](docs/reference/n1-equation-sheet.md)

## Scope

- force and position grasp control under scenario playback
- sensor-model experimentation with modeled and ideal families
- morphology/controller optimization in UI and headless modes
- reproducible validation with saved profiles, recipes, and results