---
type: guide
status: active
updated: 2026-04-05
tags: [usage, llm, agents, tools]
---

# LLM Tools and Agents

Use this guide if you want to explore, modify, review, or document OPT with GitHub Copilot or another compatible LLM client. It is the usage-facing entry point for the repo's custom agent stack and the shortest path from simulator onboarding to safe, validated changes.

**Navigation:** [Home](../../README.md) · [Usage Index](./simulator-usage-docs.md) · [Getting Started](./getting-started.md) · [Collaboration](./collaboration-playbook.md) · [Reference LLM Index](../reference/40_llm-workflow/llm-workflow-index.md)

## What This Stack Contains

OPT's LLM workflow is split across four surfaces:

- custom agents in [../../.github/agents](../../.github/agents)
- reusable repo tools in [../../.github/skills](../../.github/skills)
- prompt packs in [../../.github/prompts](../../.github/prompts)
- searchable mirrors and workflow notes in [../reference/40_llm-workflow](../reference/40_llm-workflow)

Use this page as the operator manual.
Use [LLM Workflow Index](../reference/40_llm-workflow/llm-workflow-index.md) when you need the full reference map.

## Fast Start

1. Open the repository in VS Code.
2. Install the recommended extensions from [../../.vscode/extensions.json](../../.vscode/extensions.json).
3. Activate the repository virtual environment and confirm pytest discovery under `src/tests`.
4. Start with `AOPT` unless your task is clearly scoped to one subsystem.
5. Give the agent explicit file paths, the intended behavior change, and the validation depth you expect.
6. If your client does not expose repo agents directly, use the manual prompt flow in [../../.github/prompts/manual/governance/dispatch.prompt.md](../../.github/prompts/manual/governance/dispatch.prompt.md).

To verify the runtime still launches after setup:

```bash
python run/testing_ui/run_ui.py
```

## Recommended Editor Stack

The repo already configures these in [../../.vscode/settings.json](../../.vscode/settings.json) and [../../.vscode/extensions.json](../../.vscode/extensions.json):

- GitHub Copilot and GitHub Copilot Chat for agent entry, chat-driven editing, and review work.
- Python and Pylance for environment detection, symbol navigation, and diagnostics.
- Ruff for formatting and lint feedback on save.
- Error Lens for inline warnings and errors.
- Todo Tree for `REALISM`, `DETERMINISM`, `CONTRACT`, and `TEST` follow-up tags.

Optional but useful for maintainers:

- GitLens for change-history inspection around hotspot modules.
- Obsidian on `docs/reference` for code-map browsing and long-lived project memory.

## Choose the Right Agent

All repo-defined agents are user-invocable in compatible clients. Select them in your chat client's agent picker, or invoke them by name when your client supports repo agents directly.

| Agent | Use it for | Typical inputs |
|---|---|---|
| `AOPT` | mixed-scope implementation, onboarding, docs, review work, or unclear ownership | task goal, touched paths, realism/determinism constraints, validation depth |
| `Control` | PID/MPC behavior, force-intent semantics, output bounds, fallback policy | control module paths, expected force behavior change, acceptance criteria |
| `Runtime` | physics loop cadence, reset lifecycle, simulator stepping, runtime queue behavior | runtime or simulator paths, determinism risk, validation depth |
| `Sensor` | sensor realism, calibration, saturation, fallback-to-ideal behavior | sensor family names, empirical constraints, affected model paths |
| `UI` | dashboard behavior, SharedState contracts, persistence, thread boundaries | UI/shared-state paths, state schema impact, safety expectations |
| `Optimization` | headless optimization, reproducibility, sampling, and result artifacts | optimization paths, reproducibility requirements, artifact contract |

Choose a specialist only when the task is concentrated in that subsystem.
Keep `AOPT` as the default for cross-cutting work.

## Repo Tools (Skills)

In OPT, the reusable LLM tools are packaged as skills:

| Skill | What it does |
|---|---|
| `intent-guardrail-resolver` | maps touched files to intent contracts, risk tiers, guardrails, and direct collaborators |
| `focused-validation-router` | returns the smallest high-signal test commands for the touched subsystem |
| `runtime-log-contract-check` | audits runtime-critical changes for structured logging compliance |
| `sim-realism-risk-triage` | flags sim-to-real and determinism regressions before changes are finalized |
| `agentic-registry-sync` | keeps agent, prompt, skill, and workflow indexes synchronized when the toolkit changes |

Most specialist agents load a subset of these automatically.
If you are working manually, open the matching file under [../../.github/skills](../../.github/skills) and follow its contract.

## Prompt Packs and Manual Fallback

Prompt packs live in [../../.github/prompts](../../.github/prompts).

Use these entry points:

- [../../.github/prompts/manual/governance/dispatch.prompt.md](../../.github/prompts/manual/governance/dispatch.prompt.md) to route a task to the right agent and the right tests.
- [../../.github/prompts/agents](../../.github/prompts/agents) when you already know the work belongs to control, runtime, sensor, UI, or optimization.
- [../../.github/prompts/manual/periodic-reviews](../../.github/prompts/manual/periodic-reviews) for architecture, runtime, control, UI, sensor, and optimization review passes.
- [../../.github/prompts/manual/python-documentation](../../.github/prompts/manual/python-documentation) for documentation cleanup campaigns.

If your LLM client does not load repo agents automatically, copy a prompt file into chat, add your task context, and follow the suggested agent, paths, and tests.

## Safe Modification Loop

Use this loop whenever you change OPT with an LLM:

1. Read [../../AGENTS.md](../../AGENTS.md), [../../.github/copilot-instructions.md](../../.github/copilot-instructions.md), and this manual.
2. Resolve touched modules through [../reference/60_code-map/module-intent-registry.json](../reference/60_code-map/module-intent-registry.json) and the generated module notes in [../reference/60_code-map/modules](../reference/60_code-map/modules).
3. Make the smallest coherent change that preserves realism, determinism, and explicit fallback behavior.
4. Run the focused tests for the touched subsystem before broadening scope.
5. Update docs in the same change set when behavior or workflow expectations changed.
6. Regenerate the Obsidian code map only when architecture relationships changed.

## Validation Cheatsheet

Common validation routes used by the OPT agent stack:

```bash
# Control and runtime
python -m pytest \
  src/tests/test_mpc_controller.py \
  src/tests/test_pid_controller.py \
  src/tests/test_controller_lifecycle_mpc_horizon_refresh.py \
  src/tests/test_runtime_sample_queue.py -q

# UI and shared state
python -m pytest \
  src/tests/test_shared_state_controller_io.py \
  src/tests/test_dashboard_helpers.py \
  src/tests/test_dashboard_mixin_characterization.py -q

# Sensor modeling
python -m pytest \
  src/tests/test_sensor_presets.py \
  src/tests/test_sensor_physics_models.py \
  src/tests/test_sensor_channel_bounds.py \
  src/tests/test_sensor_sign_inference.py \
  src/tests/test_pinch_task_xml_paths.py -q

# Optimization
python -m pytest \
  src/tests/test_optimization_runtime_speed_scale.py \
  src/tests/test_optimization_scale_normalization.py \
  src/tests/test_optimization_fitness_components.py \
  src/tests/test_optimization_scenario_sampling.py \
  src/tests/test_optimization_evolution_plot_data.py -q

# Agentic governance and index integrity
python -m pytest \
  src/tests/test_agentic_markdown_governance_contract.py \
  src/tests/test_hook_markdown_and_agentic_integrity_gates.py -q
```

## When You Change the Toolkit Itself

Treat agentic-toolkit edits as governed changes, not as ordinary docs edits.

You must keep these surfaces synchronized:

- [../../.github/agentic-assets-registry.md](../../.github/agentic-assets-registry.md)
- [../../.github/registry/agent-registry.md](../../.github/registry/agent-registry.md)
- [../../.github/prompts/prompt-registry.md](../../.github/prompts/prompt-registry.md)
- [../../.github/instructions/instruction-registry.md](../../.github/instructions/instruction-registry.md)
- [../../.github/skills/skill-registry.md](../../.github/skills/skill-registry.md)
- [../reference/40_llm-workflow/llm-workflow-index.md](../reference/40_llm-workflow/llm-workflow-index.md)
- [../reference/40_llm-workflow/agentic-assets-registry.md](../reference/40_llm-workflow/agentic-assets-registry.md)
- [../../.github/CHANGELOG.md](../../.github/CHANGELOG.md)

Use `agentic-registry-sync` and run the governance test bundle after any structural toolkit change.

## Canonical References

- Usage-facing manual: this page
- Reference index: [LLM Workflow Index](../reference/40_llm-workflow/llm-workflow-index.md)
- Source registry: [../../.github/agentic-assets-registry.md](../../.github/agentic-assets-registry.md)
- Agent registry: [../../.github/registry/agent-registry.md](../../.github/registry/agent-registry.md)
- Code map: [../reference/60_code-map/app-development-code-map.md](../reference/60_code-map/app-development-code-map.md)
- Collaboration contract: [Collaboration Playbook](./collaboration-playbook.md)