# Getting Started

If you just want OPT running quickly, this is the only file you need first.

## Quick setup

From repository root:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install -e .
python run/testing_ui/run_ui.py
```

If OpenGL viewer behavior is unstable, prefer `mjpython` for interactive sessions.

## Most-used commands

```bash
# Main UI
python run/testing_ui/run_ui.py

# Sensor surrogate training / model validation
python run/model_validation/train_a2_surrogate.py

# Sanity checks
bash src/scripts/check_sanity.sh
python -m pytest src/tests -q

# Architecture dependency graph + report
python run/architecture/analyze_codebase_graph.py --repo-root . --roots src/robot_grasp run --output-dir data/plots/architecture
```

## What to read next

- Runtime mental model: [Simulator Architecture](./simulator-architecture.md)
- Control tuning and onboarding: [Control and Robot Onboarding](./control-and-robot-onboarding.md)
- Sensor model behavior and calibration direction: [Sensor Modeling](./sensor-modeling.md)
- Research context and benchmark facts: [Paper Summary - Hardman et al. (2025)](./paper-summary-hardman-2025.md)

## Fast troubleshooting

When the UI does not start or behaves strangely:

1. Confirm your virtual environment is active.
2. Re-run `bash src/scripts/check_sanity.sh`.
3. Run focused tests:

```bash
python -m pytest src/tests/test_shared_state_controller_io.py src/tests/test_robot_profile_defaults.py -q
```

4. If failure mentions XML includes or path resolution, inspect XML parser/builder behavior and active robot profile matching.
