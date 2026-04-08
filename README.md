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

Full index: [docs/README.md](docs/README.md)

| Section | Key Docs |
|---------|----------|
| Setup | [Installation](docs/setup/installation.md), [First Run](docs/setup/first-run.md) |
| Design | [Runtime Architecture](docs/design/runtime-architecture.md), [Control](docs/design/control-system.md), [Sensors](docs/design/sensor-modeling.md), [UI](docs/design/ui-subsystem.md), [Optimization](docs/design/optimization-engine.md) |
| Reference | [N1 Equations](docs/reference/n1-equation-sheet.md), [Parameters](docs/reference/parameter-ranges.md), [Troubleshooting](docs/reference/troubleshooting.md), [Paper](docs/reference/paper-hardman-2025.md) |
| Guides | [Robot Onboarding](docs/guides/robot-onboarding.md), [Tuning](docs/guides/tuning-controllers.md), [New Sensors](docs/guides/adding-sensor-families.md) |
| Testing | [Organization](docs/testing/test-organization.md), [Commands](docs/testing/test-commands.md) |
| LLM | [Agent Workflow](docs/llm/agent-workflow.md) |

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

- Repository contract: [CLAUDE.md](CLAUDE.md)
- Full LLM workflow guide: [docs/llm/agent-workflow.md](docs/llm/agent-workflow.md)
- Copilot instructions: [.github/copilot-instructions.md](.github/copilot-instructions.md)

Logging for machine-readable traces:

```bash
export OPT_LOG_LEVEL=INFO
export OPT_LOG_FORMAT=json
export OPT_LOG_FILE=data/plots/runtime_logs/latest.jsonl
```
