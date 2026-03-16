# OPT - Manipulator Sensor Optimization

OPT is a MuJoCo-based platform for tactile sensing, force/position grasp control, and morphology plus sensor co-design experiments.

**Navigation:** [Getting Started](docs/getting-started.md) · [Architecture](docs/simulator-architecture.md) · [Control + Onboarding](docs/control-and-robot-onboarding.md) · [Sensor Modeling](docs/sensor-modeling.md) · [Control Modeling](docs/control-modeling.md) · [Collaboration](docs/collaboration-playbook.md) · [Paper Summary](docs/paper-summary-hardman-2025.md)

## Start Here

If you want to run the simulator now:

```bash
# from repository root (one-command setup)

# Windows (PowerShell)
powershell -ExecutionPolicy Bypass -File src/scripts/bootstrap.ps1

# macOS/Linux
bash src/scripts/bootstrap.sh
```

Manual setup (fallback):

```bash
python -m venv .venv

# Windows (PowerShell)
.\.venv\Scripts\Activate.ps1

# macOS/Linux
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Run UI:

```bash
python run/testing_ui/run_ui.py
```

If OpenGL viewer behavior is unstable, use `mjpython` for interactive sessions.

## What You Can Find

- Quick setup and common fixes: [docs/getting-started.md](docs/getting-started.md)
- Runtime mental model and architecture contracts: [docs/simulator-architecture.md](docs/simulator-architecture.md)
- Controller tuning and robot XML onboarding: [docs/control-and-robot-onboarding.md](docs/control-and-robot-onboarding.md)
- Sensor family status, calibration direction, implementation plan: [docs/sensor-modeling.md](docs/sensor-modeling.md)
- MPC/PID behavior direction and guardrails: [docs/control-modeling.md](docs/control-modeling.md)
- Collaboration standards, validation gates, handoff format: [docs/collaboration-playbook.md](docs/collaboration-playbook.md)
- Research context and benchmark numbers (kept intact): [docs/paper-summary-hardman-2025.md](docs/paper-summary-hardman-2025.md)

Reference:

- Architecture graph workflow: [docs/reference/codebase-graph-analysis.md](docs/reference/codebase-graph-analysis.md)
- Modularization program: [docs/reference/modularization-program.md](docs/reference/modularization-program.md)
- N1 force/ADC equations: [docs/reference/n1-equation-sheet.md](docs/reference/n1-equation-sheet.md)

## Runtime In One Screen

```text
run/testing_ui/run_ui.py
	-> UIManager
	-> SharedState
	-> PhysicsThread
	-> PinchTaskEnv (MuJoCo)

Control path:
	intent policy -> PID/MPC -> topology mapping -> runtime clamp -> MuJoCo ctrl

Sensor path:
	MuJoCo sensordata/contact context -> family processor -> force/tactile channels -> UI plots + controller feedback
```

## Most Used Commands

```bash
# Main UI
python run/testing_ui/run_ui.py

# Model validation / surrogate training
python run/model_validation/train_a2_surrogate.py

# Sanity and tests (macOS/Linux)
bash src/scripts/check_sanity.sh

# Sanity and tests (Windows PowerShell)
powershell -ExecutionPolicy Bypass -File src/scripts/check_sanity.ps1

# Direct pytest
python -m pytest src/tests -q

# Architecture graph + coupling report
python run/architecture/analyze_codebase_graph.py --repo-root . --roots src/robot_grasp run --output-dir data/plots/architecture
```

## Repo Structure

```text
run/*                 executable entrypoints
src/robot_grasp/*     reusable domain logic
docs/*                operational docs and references
```

## Project Scope

- interactive tuning for force/position grasp control
- empirical sensor behavior modeling
- benchmark scenario execution and diagnostics
- design-space contract validation for co-design workflows