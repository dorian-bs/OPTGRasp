---
type: doc
status: active
updated: 2026-04-09
tags: [setup, first-run, commands]
---

> **Nav:** [Home](../index.md) / [Setup](.)
>
> [Installation](installation.md) | **First Run**

# First Run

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
python run/architecture/codebase_analysis/analyze_codebase_graph.py \
  --repo-root . \
  --roots src/robot_grasp run \
  --output-dir .artifacts/architecture
```

## Next Steps

- [Runtime Architecture](../design/runtime-architecture.md) — system design and threading model
- [Control System](../design/control-system.md) — force control and tuning
- [Sensor Modeling](../design/sensor-modeling.md) — sensor families and pipeline
- [Optimization Engine](../design/optimization-engine.md) — headless optimization and profiling
- [Robot Onboarding](../guides/robot-onboarding.md) — adding new robot XMLs
