# OPT - Manipulator Sensor Optimization

MuJoCo-based robotics platform for tactile sensing, force/position grasp control, and morphology + sensor co-design.

## Workflows

1. **Interactive UI** — runtime tuning via DearPyGui dashboard.
2. **Headless optimization** — evolutionary morphology/controller search.
3. **Surrogate training** — A2 sensor model training and validation.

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
| Architecture analysis | `python run/architecture/codebase_analysis/analyze_codebase_graph.py` |
| Full sanity gate | `bash src/scripts/check_sanity.sh` |
| Run tests | `python -m pytest src/tests -q` |

## Runtime Model

```text
UI loop (UIManager) <-> SharedState <-> Physics loop (PhysicsThread)

Control: force intent policy -> PID/MPC -> topology mapping -> clamp -> MuJoCo
Sensing: MuJoCo contacts -> sensor processor (ideal/P1/N1/A2) -> plots + control
```

## Documentation

All docs live in `docs/` with a full navigation index at **[docs/index.md](docs/index.md)**.

## Repository Layout

```text
run/                 executable entrypoints and scripts
src/robot_grasp/     runtime, control, sensing, optimization, UI modules
src/tests/           behavior/regression contract tests
docs/                categorized documentation (setup, design, reference, guides, testing, llm)
data/                XML assets, sensor data, plots, artifacts
.github/             agents, prompts, skills, hooks, CI
```

## LLM Agent Quickstart

- Repository contract: [CLAUDE.md](CLAUDE.md)
- Full LLM workflow guide: [docs/llm/agent-workflow.md](docs/llm/agent-workflow.md)
- Copilot instructions: [.github/copilot-instructions.md](.github/copilot-instructions.md)
