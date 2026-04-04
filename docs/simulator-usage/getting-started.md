---
type: guide
status: active
updated: 2026-04-05
tags: [usage, getting-started]
---

# Getting Started

If you only read one doc before running OPT, read this one.

**Navigation:** [Home](../../README.md) · [Usage Index](./simulator-usage-docs.md) · [LLM Tools + Agents](./llm-tools-and-agents.md) · [Architecture](./simulator-architecture.md) · [Control + Onboarding](./control-and-robot-onboarding.md) · [Sensor Modeling](./sensor-modeling.md) · [Control Modeling](./control-modeling.md) · [Optimization + Validation](./optimization-and-validation.md) · [Test Coverage Map](./test-coverage-map.md)

## 1) Environment Setup

From repository root:

```bash
# Windows (PowerShell)
powershell -ExecutionPolicy Bypass -File src/scripts/bootstrap.ps1

# macOS/Linux
bash src/scripts/bootstrap.sh
```

Manual fallback setup:

```bash
python -m venv .venv

# Windows (PowerShell)
.\.venv\Scripts\Activate.ps1

# macOS/Linux
source .venv/bin/activate

python -m pip install --upgrade pip setuptools wheel
python -m pip install -r requirements.txt
```

## 2) Run the Interactive UI

```bash
python run/testing_ui/run_ui.py
```

Startup behavior:

1. Loads last profile and last XML when available.
2. Applies persisted plot and sensor preferences.
3. Starts physics thread and dashboard manager.

If OpenGL is unstable on your system, prefer `mjpython` for interactive viewer sessions.

## 3) Core Commands

```bash
# Full sanity gate (compile + py_compile + pytest)
bash src/scripts/check_sanity.sh

# Windows equivalent
powershell -ExecutionPolicy Bypass -File src/scripts/check_sanity.ps1

# Train/export A2 surrogate artifact + report
python run/model_validation/train_a2_surrogate.py

# Architecture graph artifacts
python run/architecture/analyze_codebase_graph.py \
	--repo-root . \
	--roots src/robot_grasp run \
	--output-dir .artifacts/architecture

# Headless optimization on specific XML(s)
python run/optimization/run_headless_optimization.py \
	--config data/plots/optimization/example_config.json \
	--xml pincer/two_finger/scene.xml

# Headless optimization across all supported XMLs
python run/optimization/run_headless_optimization.py \
	--config data/plots/optimization/example_config.json \
	--all-xml
```

## 4) LLM Tools and Agents

If you plan to modify OPT with GitHub Copilot or another compatible LLM client, read [LLM Tools and Agents](./llm-tools-and-agents.md) before editing.

Start with `AOPT` for mixed-scope work.
Switch to `Control`, `Runtime`, `Sensor`, `UI`, or `Optimization` only when the task is concentrated in that subsystem.
If your client does not surface the repo agents directly, use [LLM Workflow Index](../reference/40_llm-workflow/llm-workflow-index.md) and the governance dispatch prompt in `.github/prompts/manual/governance/dispatch.prompt.md`.

Install or confirm the recommended editor stack from `.vscode/extensions.json` so Copilot Chat, Pylance, Ruff, Error Lens, and Todo Tree are available.

## 5) Fast Troubleshooting

When UI startup or runtime behavior looks wrong:

1. Confirm virtual environment activation.
2. Run sanity gate (`check_sanity.sh` or `check_sanity.ps1`).
3. Run focused regression tests:

```bash
python -m pytest \
	src/tests/test_shared_state_controller_io.py \
	src/tests/test_robot_profile_defaults.py \
	src/tests/test_pinch_task_xml_paths.py -q
```

4. If control updates look stale, verify controller lifecycle tests:

```bash
python -m pytest \
	src/tests/test_controller_lifecycle_mpc_horizon_refresh.py \
	src/tests/test_mpc_controller.py \
	src/tests/test_pid_controller.py -q
```

5. If sensor channels/overrides look wrong, run sensor/UI sync tests:

```bash
python -m pytest \
	src/tests/test_sensor_presets.py \
	src/tests/test_sensor_physics_models.py \
	src/tests/test_ui_sensor_override_updates.py -q
```

## 6) What to Read Next

- LLM-assisted development workflow: [llm-tools-and-agents.md](./llm-tools-and-agents.md)
- Runtime contracts and thread boundaries: [simulator-architecture.md](./simulator-architecture.md)
- Tuning and robot XML onboarding: [control-and-robot-onboarding.md](./control-and-robot-onboarding.md)
- Optimization and validation workflow: [optimization-and-validation.md](./optimization-and-validation.md)
- Test suite purpose map: [test-coverage-map.md](./test-coverage-map.md)
