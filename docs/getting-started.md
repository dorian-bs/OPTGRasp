# Getting Started

## Prerequisites

- Python 3.13+
- MuJoCo 3.x

### Optional Dependencies

- **CasADi** (`casadi>=3.6`): Required for MPC controller. PID works without it.
- **DearPyGui** (`dearpygui>=1.9`): Required for interactive UI. Headless optimization works without it.
- **cvxpy**: Used for convex optimization utilities.

Install optional groups:

```bash
pip install -e .[dev]     # Development (pytest, ruff, mypy)
pip install -e .[test]    # Testing only
pip install -e .[docs]    # Documentation building
```

## Bootstrap

```bash
# macOS/Linux
bash src/scripts/bootstrap.sh

# Windows (PowerShell)
powershell -ExecutionPolicy Bypass -File src/scripts/bootstrap.ps1
```

This creates the virtual environment and installs the package in editable mode.

## Run the Interactive UI

```bash
python run/testing_ui/run_ui.py
```

If OpenGL is unstable, use `mjpython` instead of `python`.

## Most Used Commands

```bash
# Main UI
python run/testing_ui/run_ui.py

# Full sanity gate (compile + tests)
bash src/scripts/check_sanity.sh

# Run tests
python -m pytest src/tests -q

# Train/export A2 surrogate
python run/model_validation/train_a2_surrogate.py

# Headless optimization (single XML)
python run/optimization/run_headless_optimization.py \
  --config data/plots/optimization/example_config.json \
  --xml pincer/two_finger/scene.xml

# Headless optimization (all XMLs)
python run/optimization/run_headless_optimization.py \
  --config data/plots/optimization/example_config.json \
  --all-xml

# Architecture dependency graph
python run/architecture/analyze_codebase_graph.py \
  --repo-root . \
  --roots src/robot_grasp run \
  --output-dir .artifacts/architecture
```

## Troubleshooting

- **OpenGL crashes:** Use `mjpython run/testing_ui/run_ui.py`.
- **Missing dependencies:** Run `pip install -e .[dev]` from repo root.
- **XML load failures:** Check `data/assets/` paths and include references.
- **Test failures:** Run `python -m pytest src/tests -q` to see which contract is broken.
- **CasADi import errors:** Install CasADi separately: `pip install casadi>=3.6`.

## Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `OPT_DATA_ROOT` | `data/` | Root directory for all data assets |
| `OPT_ASSETS_DIR` | `data/assets/` | MuJoCo XML scene assets |
| `OPT_PERSISTENCE_DIR` | `data/persistence/` | JSON persistence storage |
| `OPT_RESULTS_DIR` | `data/plots/optimization/results/` | Optimization result output |
| `OPT_LOG_LEVEL` | `INFO` | Logging level (DEBUG, INFO, WARNING, ERROR) |
| `OPT_LOG_FORMAT` | `text` | Log output format (`text` or `json`) |
| `OPT_LOG_FILE` | _(none)_ | Optional file path for log output |
| `OPT_RUN_ID` | _(auto)_ | Run identifier for structured logging |

## Data Directory Layout

```
data/
  assets/          # MuJoCo XML scenes and includes
  persistence/     # Saved UI state and controller profiles (JSON)
  scenarios/       # Scenario keyframe definitions (JSON)
  sensor_models/   # A2 surrogate NPZ artifacts
  plots/           # Visualization output
    optimization/
      results/     # Headless optimization result payloads
```

## Next Steps

- [Architecture](architecture.md) - Runtime model and system design
- [Control](control.md) - Force control tuning
- [Sensing](sensing.md) - Sensor families
- [Optimization](optimization.md) - Headless optimization and profiling
- [Robot Onboarding](robot-onboarding.md) - Adding new robot XMLs
