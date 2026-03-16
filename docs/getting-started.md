# Getting Started

If you just want OPT running quickly, this is the only file you need first.

**Navigation:** [Home](../README.md) · [Getting Started](./getting-started.md) · [Architecture](./simulator-architecture.md) · [Control + Onboarding](./control-and-robot-onboarding.md) · [Sensor Modeling](./sensor-modeling.md) · [Control Modeling](./control-modeling.md) · [Collaboration](./collaboration-playbook.md) · [Paper Summary](./paper-summary-hardman-2025.md)

## Quick setup

From repository root:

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

If OpenGL viewer behavior is unstable, prefer `mjpython` for interactive sessions.

## Most-used commands

```bash
# Main UI
python run/testing_ui/run_ui.py

# Sensor surrogate training / model validation
python run/model_validation/train_a2_surrogate.py

# Sanity checks (macOS/Linux)
bash src/scripts/check_sanity.sh

# Sanity checks (Windows PowerShell)
powershell -ExecutionPolicy Bypass -File src/scripts/check_sanity.ps1

# Direct pytest
python -m pytest src/tests -q

# Architecture dependency graph + report
python run/architecture/analyze_codebase_graph.py --repo-root . --roots src/robot_grasp run --output-dir data/plots/architecture
```

## Fast troubleshooting

When the UI does not start or behaves strangely:

1. Confirm your virtual environment is active.
2. Re-run sanity checks on macOS/Linux with `bash src/scripts/check_sanity.sh`.
3. Re-run sanity checks on Windows PowerShell with `powershell -ExecutionPolicy Bypass -File src/scripts/check_sanity.ps1`.
4. Run focused tests:

```bash
python -m pytest src/tests/test_shared_state_controller_io.py src/tests/test_robot_profile_defaults.py -q
```

5. If failure mentions XML includes or path resolution, inspect XML parser/builder behavior and active robot profile matching.
