# OPT - Manipulator Sensor Optimization

OPT is a MuJoCo-based robotics platform for tactile sensing, force/position grasp control, and morphology plus sensor co-design workflows.

This repository now supports three production workflows:

1. Interactive runtime tuning via DearPyGui UI.
2. Headless optimization batches for morphology/controller search.
3. Sensor surrogate training and model-validation reporting.

**Navigation:** [Simulator Usage Docs](docs/simulator-usage/simulator-usage-docs.md) · [Getting Started](docs/simulator-usage/getting-started.md) · [LLM Tools + Agents](docs/simulator-usage/llm-tools-and-agents.md) · [Architecture](docs/simulator-usage/simulator-architecture.md) · [Control + Onboarding](docs/simulator-usage/control-and-robot-onboarding.md) · [Sensor Modeling](docs/simulator-usage/sensor-modeling.md) · [Control Modeling](docs/simulator-usage/control-modeling.md) · [Optimization + Validation](docs/simulator-usage/optimization-and-validation.md) · [Test Coverage Map](docs/simulator-usage/test-coverage-map.md) · [Collaboration](docs/simulator-usage/collaboration-playbook.md) · [Paper Summary](docs/simulator-usage/paper-summary-hardman-2025.md)

## Quick Start

From repository root, bootstrap once:

```bash
# Windows (PowerShell)
powershell -ExecutionPolicy Bypass -File src/scripts/bootstrap.ps1

# macOS/Linux
bash src/scripts/bootstrap.sh
```

Then run the interactive UI:

```bash
python run/testing_ui/run_ui.py
```

If your OpenGL session is unstable, prefer `mjpython` for interactive viewer execution.

## Primary Entry Points

```text
run/testing_ui/run_ui.py
	-> run_interactive_ui()
	-> SharedState + PhysicsThread + UIManager

run/optimization/run_headless_optimization.py
	-> discover_optimizable_xmls()
	-> run_headless_optimization_batch()

run/model_validation/train_a2_surrogate.py
	-> trains and exports A2 surrogate artifact + validation report

run/architecture/analyze_codebase_graph.py
	-> import/call graph + coupling hotspot report
```

## Runtime Model in One Screen

```text
UI loop (UIManager) <-> SharedState <-> Physics loop (PhysicsThread)

Control path:
force intent policy -> PID/MPC -> topology mapping -> runtime clamp -> MuJoCo controls

Sensor path:
MuJoCo contacts/sensordata -> sensor family processor (ideal/P1/N1/A2)
-> force/tactile channels -> plots + controller feedback
```

## Most Used Commands

```bash
# Main UI
python run/testing_ui/run_ui.py

# Full sanity gate (compile + tests)
bash src/scripts/check_sanity.sh

# Train/export A2 surrogate
python run/model_validation/train_a2_surrogate.py

# Headless optimization (single XML)
python run/optimization/run_headless_optimization.py \
	--config data/plots/optimization/example_config.json \
	--xml pincer/two_finger/scene.xml

# Headless optimization (all supported XMLs)
python run/optimization/run_headless_optimization.py \
	--config data/plots/optimization/example_config.json \
	--all-xml

# Run tests directly
python -m pytest src/tests -q

# Architecture dependency graph + report
python run/architecture/analyze_codebase_graph.py \
	--repo-root . \
	--roots src/robot_grasp run \
	--output-dir .artifacts/architecture

# Regenerate Obsidian module relationship map (imports + calls)
bash src/scripts/generate_obsidian_map.sh
```

## LLM Tools and Agent Quickstart

If you are using an autonomous coding agent in this repository, start here:

- Operator manual for users and maintainers: [docs/simulator-usage/llm-tools-and-agents.md](docs/simulator-usage/llm-tools-and-agents.md)
- Repository agent contract: [AGENTS.md](AGENTS.md)
- Copilot repo instructions: [.github/copilot-instructions.md](.github/copilot-instructions.md)
- Agentic assets registry: [.github/agentic-assets-registry.md](.github/agentic-assets-registry.md)
- Agentic operating system: [docs/reference/40_llm-workflow/agentic-development-operating-system.md](docs/reference/40_llm-workflow/agentic-development-operating-system.md)
- Copilot acceleration stack: [docs/reference/40_llm-workflow/copilot-acceleration-stack.md](docs/reference/40_llm-workflow/copilot-acceleration-stack.md)
- Copilot acceleration stack for agents: [docs/reference/40_llm-workflow/copilot-acceleration-stack-agent-guide.md](docs/reference/40_llm-workflow/copilot-acceleration-stack-agent-guide.md)
- Module intent registry: [docs/reference/60_code-map/module-intent-registry.json](docs/reference/60_code-map/module-intent-registry.json)
- Generated module notes: [docs/reference/60_code-map/app-development-code-map.md](docs/reference/60_code-map/app-development-code-map.md)
- Runtime observability contract: [docs/reference/10_domains/architecture/runtime-observability-contract.md](docs/reference/10_domains/architecture/runtime-observability-contract.md)

Recommended logging environment for machine-readable traces:

```bash
export OPT_LOG_LEVEL=INFO
export OPT_LOG_FORMAT=json
export OPT_LOG_FILE=data/plots/runtime_logs/latest.jsonl
```

## Repository Layout

```text
run/                 executable entrypoints and scripts
src/robot_grasp/     runtime, control, sensing, optimization, UI modules
src/tests/           behavior/regression contract tests
docs/                operational guides and architecture references
data/                XML assets, sensor data, plots, and artifacts
```

## Documentation Map

- Simulator usage docs root: [docs/simulator-usage/simulator-usage-docs.md](docs/simulator-usage/simulator-usage-docs.md)
- Setup and troubleshooting: [docs/simulator-usage/getting-started.md](docs/simulator-usage/getting-started.md)
- LLM operator manual for using and modifying OPT with agents: [docs/simulator-usage/llm-tools-and-agents.md](docs/simulator-usage/llm-tools-and-agents.md)
- Runtime architecture and thread contract: [docs/simulator-usage/simulator-architecture.md](docs/simulator-usage/simulator-architecture.md)
- Controller tuning and robot/XML onboarding: [docs/simulator-usage/control-and-robot-onboarding.md](docs/simulator-usage/control-and-robot-onboarding.md)
- Sensor families and calibration roadmap: [docs/simulator-usage/sensor-modeling.md](docs/simulator-usage/sensor-modeling.md)
- MPC/PID behavior guardrails and acceptance metrics: [docs/simulator-usage/control-modeling.md](docs/simulator-usage/control-modeling.md)
- Optimization and model-validation workflows: [docs/simulator-usage/optimization-and-validation.md](docs/simulator-usage/optimization-and-validation.md)
- Test suites and behavior contracts: [docs/simulator-usage/test-coverage-map.md](docs/simulator-usage/test-coverage-map.md)
- Collaboration and merge quality gates: [docs/simulator-usage/collaboration-playbook.md](docs/simulator-usage/collaboration-playbook.md)

Reference material:

- Reference brain home: [docs/reference/00_home/opt-local-brain-home.md](docs/reference/00_home/opt-local-brain-home.md)
- Auto-generated code relationship map: [docs/reference/60_code-map/app-development-code-map.md](docs/reference/60_code-map/app-development-code-map.md)
- Architecture graph generation: [docs/reference/30_reviews/architecture/codebase-graph-analysis.md](docs/reference/30_reviews/architecture/codebase-graph-analysis.md)
- Defaults surface by subsystem: [docs/reference/10_domains/platform/defaults-surface.md](docs/reference/10_domains/platform/defaults-surface.md)
- N1 equation sheet: [docs/reference/10_domains/sensing/n1-equation-sheet.md](docs/reference/10_domains/sensing/n1-equation-sheet.md)
- Modularization program: [docs/reference/20_programs/modularization/program.md](docs/reference/20_programs/modularization/program.md)

## Scope

- force and position grasp control under scenario playback
- sensor-model experimentation with modeled and ideal families
- morphology/controller optimization in UI and headless modes
- reproducible validation with saved profiles, recipes, and results