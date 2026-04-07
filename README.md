# OPT - Manipulator Sensor Optimization

MuJoCo-based robotics platform for tactile sensing, force/position grasp control, and morphology + sensor co-design.

## Workflows

1. **Interactive UI** - runtime tuning via DearPyGui dashboard.
2. **Headless optimization** - evolutionary morphology/controller search.
3. **Surrogate training** - A2 sensor model training and validation.

## Quick Start

```bash
# Bootstrap (macOS/Linux)
bash src/scripts/bootstrap.sh

# Run interactive UI
python run/testing_ui/run_ui.py
```

If OpenGL is unstable, use `mjpython` instead of `python`.

## Entry Points

| Workflow | Command |
|----------|---------|
| Interactive UI | `python run/testing_ui/run_ui.py` |
| Headless optimization | `python run/optimization/run_headless_optimization.py --config <json> --xml <path>` |
| A2 surrogate training | `python run/model_validation/train_a2_surrogate.py` |
| Architecture analysis | `python run/architecture/analyze_codebase_graph.py` |
| Full sanity gate | `bash src/scripts/check_sanity.sh` |
| Run tests | `python -m pytest src/tests -q` |

## Runtime Model

```text
UI loop (UIManager) <-> SharedState <-> Physics loop (PhysicsThread)

Control: force intent policy -> PID/MPC -> topology mapping -> clamp -> MuJoCo
Sensing: MuJoCo contacts -> sensor processor (ideal/P1/N1/A2) -> plots + control
```

## Documentation

| Doc | Content |
|-----|---------|
| [Getting Started](docs/getting-started.md) | Setup, bootstrap, first run |
| [Architecture](docs/architecture.md) | Runtime topology, SharedState, boot sequence, module map |
| [Control](docs/control.md) | PID/MPC, force-intent policy, input filtering, tuning |
| [Sensing](docs/sensing.md) | Sensor families, pipeline, tip materials, calibration |
| [Optimization](docs/optimization.md) | Headless CLI, profiling tools, metrics glossary |
| [Robot Onboarding](docs/robot-onboarding.md) | Adding new XMLs, profile inference, verification |
| [Testing](docs/testing.md) | Test coverage map, focused commands, merge checklist |
| [N1 Equations](docs/n1-equations.md) | N1 analytical model mathematical reference |
| [LLM Workflow](docs/llm-workflow.md) | Agent stack, skills, prompts, governance |
| [Paper Summary](docs/paper-hardman-2025.md) | Hardman 2025 fingertip benchmarking |

## Repository Layout

```text
run/                 executable entrypoints and scripts
src/robot_grasp/     runtime, control, sensing, optimization, UI modules
src/tests/           behavior/regression contract tests
docs/                all documentation (flat, single source of truth)
data/                XML assets, sensor data, plots, artifacts
.github/             agents, prompts, skills, hooks, CI
```

## LLM Agent Quickstart

- Repository contract: [AGENTS.md](AGENTS.md)
- Full LLM workflow guide: [docs/llm-workflow.md](docs/llm-workflow.md)
- Copilot instructions: [.github/copilot-instructions.md](.github/copilot-instructions.md)

Logging for machine-readable traces:

```bash
export OPT_LOG_LEVEL=INFO
export OPT_LOG_FORMAT=json
export OPT_LOG_FILE=data/plots/runtime_logs/latest.jsonl
```
