# OPT - Tactile Grasp Simulation

MuJoCo-based robotics platform for tactile sensing, force and position grasp
control, model validation, and morphology plus sensor co-design.

## Primary Workflows

| Workflow | Command | Read First |
|---|---|---|
| Interactive UI | `python run/testing_ui/run_ui.py` | [docs/setup/first-run.md](docs/setup/first-run.md), [docs/design/runtime-architecture.md](docs/design/runtime-architecture.md), [docs/design/ui-subsystem.md](docs/design/ui-subsystem.md) |
| Headless optimization | `python run/optimization/run_headless_optimization.py --config <json> --xml <path>` | [docs/design/optimization-engine.md](docs/design/optimization-engine.md), [docs/guides/micro-profile-iterative-optimization.md](docs/guides/micro-profile-iterative-optimization.md), [docs/reference/parameter-ranges.md](docs/reference/parameter-ranges.md) |
| Force-response validation | `python run/model_validation/compare_force_response.py --sensor <family> --orientation <mode>` | [docs/guides/force-response-validation.md](docs/guides/force-response-validation.md), [docs/design/sensor-modeling.md](docs/design/sensor-modeling.md) |
| Fingertip characterization | `python run/model_validation/indentation_sim.py` | [docs/guides/fingertip-characterization.md](docs/guides/fingertip-characterization.md), [docs/design/sensor-modeling.md](docs/design/sensor-modeling.md) |
| A2 surrogate training | `python run/model_validation/train_a2_surrogate.py` | [docs/guides/force-response-validation.md](docs/guides/force-response-validation.md), [docs/design/sensor-modeling.md](docs/design/sensor-modeling.md) |
| Architecture and profiling | `python run/architecture/codebase_analysis/analyze_codebase_graph.py` | [run/README.md](run/README.md), [docs/guides/micro-profile-iterative-optimization.md](docs/guides/micro-profile-iterative-optimization.md) |

## Quick Start

This assumes the environment is already installed. For prerequisites, platform
notes, and bootstrap details, start with [docs/setup/installation.md](docs/setup/installation.md).

```bash
# Bootstrap (macOS/Linux)
bash src/scripts/bootstrap.sh

# Launch the interactive UI
python run/testing_ui/run_ui.py
```

If OpenGL is unstable, use `mjpython` instead of `python`.

## Documentation Map

| Area | Open |
|---|---|
| Master index | [docs/index.md](docs/index.md) |
| Setup and first run | [docs/setup/installation.md](docs/setup/installation.md), [docs/setup/first-run.md](docs/setup/first-run.md) |
| Executable entry points | [run/README.md](run/README.md) |
| Runtime and architecture | [docs/design/runtime-architecture.md](docs/design/runtime-architecture.md), [docs/design/module-map.md](docs/design/module-map.md) |
| Control and tuning | [docs/design/control-system.md](docs/design/control-system.md), [docs/guides/tuning-controllers.md](docs/guides/tuning-controllers.md), [docs/reference/parameter-ranges.md](docs/reference/parameter-ranges.md) |
| Sensors and validation | [docs/design/sensor-modeling.md](docs/design/sensor-modeling.md), [docs/guides/adding-sensor-families.md](docs/guides/adding-sensor-families.md), [docs/guides/force-response-validation.md](docs/guides/force-response-validation.md), [docs/reference/manufacturing-cost-model.md](docs/reference/manufacturing-cost-model.md) |
| Optimization and profiling | [docs/design/optimization-engine.md](docs/design/optimization-engine.md), [docs/design/gpu-acceleration.md](docs/design/gpu-acceleration.md), [docs/guides/micro-profile-iterative-optimization.md](docs/guides/micro-profile-iterative-optimization.md) |
| Troubleshooting and tests | [docs/reference/troubleshooting.md](docs/reference/troubleshooting.md), [docs/testing/test-commands.md](docs/testing/test-commands.md), [docs/testing/test-organization.md](docs/testing/test-organization.md) |
| Contributor and agent surfaces | [CLAUDE.md](CLAUDE.md), [docs/llm/agent-workflow.md](docs/llm/agent-workflow.md), [.github/copilot-instructions.md](.github/copilot-instructions.md) |

## Runtime Model

```text
UI loop (UIManager) <-> SharedState <-> Physics loop (PhysicsThread)

Control: force intent policy -> PID/MPC -> topology mapping -> clamp -> MuJoCo
Sensing: MuJoCo contacts -> sensor processor -> filtered force -> plots + control
Optimization: headless runner -> SharedState -> PhysicsThread -> fitness
```

## Common Entry Points

| Task | Command |
|---|---|
| Interactive UI | `python run/testing_ui/run_ui.py` |
| Headless optimization | `python run/optimization/run_headless_optimization.py --config <json> --xml <path>` |
| A2 surrogate training | `python run/model_validation/train_a2_surrogate.py` |
| Force-response validation | `python run/model_validation/compare_force_response.py --sensor <family> --orientation <mode>` |
| Full test suite | `python -m pytest src/tests -q` |

## Repository Layout

```text
run/                 executable entry points, validation scripts, profiling tools
src/robot_grasp/     runtime, control, sensing, optimization, and UI modules
src/tests/           behavior and regression tests
docs/                setup, design, guides, reference, reports, testing, llm
data/                XML assets, control profiles, scenarios, sensor data, plots
.github/             instructions, prompts, hooks, CI, agent assets
```
