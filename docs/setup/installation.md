---
type: doc
status: active
updated: 2026-04-09
tags: [setup, installation, bootstrap]
---

> **Nav:** [Home](../index.md) / [Setup](.)
>
> **Installation** | [First Run](first-run.md)

# Installation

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

## See Also

> See [First Run](first-run.md) for launching the UI and verifying your setup.
> See [Runtime Architecture](../design/runtime-architecture.md) for the system design overview.
> See [Troubleshooting](../reference/troubleshooting.md) for setup failure modes and fixes.
