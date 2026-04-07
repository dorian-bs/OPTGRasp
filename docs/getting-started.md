# Getting Started

## Prerequisites

- Python 3.13+
- MuJoCo 3.x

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

## Next Steps

- [Architecture](architecture.md) - Runtime model and system design
- [Control](control.md) - Force control tuning
- [Sensing](sensing.md) - Sensor families
- [Optimization](optimization.md) - Headless optimization and profiling
- [Robot Onboarding](robot-onboarding.md) - Adding new robot XMLs
