---
type: doc
status: active
updated: 2026-04-09
tags: [llm, workflow, agents, skills, hooks]
---

> **Nav:** [Home](../index.md) / [LLM Development](.)
>
> **Agent Workflow**

# LLM Agent Workflow

Guide for using LLM agents to explore, modify, and validate OPT.

## Entry Point

Read `CLAUDE.md` first — it contains the project contract, architecture, invariants, and test commands.

## Agent Stack

| Agent | Scope | When to use |
|-------|-------|-------------|
| AOPT | Orchestrator | Default for cross-cutting or unclear ownership |
| Control | PID/MPC, force-intent, output bounds | Control module changes |
| Runtime | Physics loop, reset lifecycle, stepping | Runtime/simulator changes |
| Sensor | Sensor realism, calibration, fallback | Sensor family changes |
| UI | Dashboard, SharedState, persistence | UI/state changes |
| Optimization | Headless optimization, sampling | Optimization changes |

Agent definitions: `.github/agents/*.agent.md`

## Skills

| Skill | Purpose |
|-------|---------|
| intent-guardrail-resolver | Maps files to intent contracts and risk tiers |
| focused-validation-router | Returns minimal test commands for touched subsystem |
| runtime-log-contract-check | Audits logging compliance |
| sim-realism-risk-triage | Flags sim-to-real regressions |
| verification-gate | Blocks completion claims without fresh test evidence |
| systematic-debugging | 4-phase root-cause analysis methodology |

Skill definitions: `.github/skills/*.skill.md`

## Prompts

Two prompts in `.github/prompts/`:
- `dispatch.prompt.md` — route tasks to the best specialist agent with test commands
- `review.prompt.md` — generate domain-specific architecture/quality reviews

## Safe Modification Loop

1. Read `CLAUDE.md` for invariants.
2. Understand touched modules before editing.
3. Make the smallest coherent change preserving realism and determinism.
4. Run focused tests (see [Test Commands](../testing/test-commands.md)).
5. Update docs when behavior contracts change.

## Runtime Logging

Use `robot_grasp.config.runtime_logging`:
```bash
export OPT_LOG_LEVEL=INFO
export OPT_LOG_FORMAT=json
```

## Quality Gates

A single PostToolUse hook (`.github/hooks/scripts/post_tool_gate.py`) enforces:
- Markdown frontmatter and governance on `.github/` and `docs/` files
- Agentic asset integrity (prompt-agent linkage, skill resolution)
- Python docstring conventions on changed `.py` files
- Focused pytest routing by domain
- Expanded agentic triggers: editing any file under `.github/agents/`, `.github/prompts/`,
  `.github/skills/`, or `.github/instructions/` now triggers governance tests.

## Slash Commands

Two slash commands are available in Claude Code sessions:

| Command | Usage | Purpose |
|---------|-------|---------|
| `/validate [domain]` | `/validate control` | Run focused tests for a domain |
| `/dispatch [task]` | `/dispatch "fix PID gain"` | Route task to specialist agent |

Domains for `/validate`: `control`, `ui`, `sensor`, `optimization`, `governance`, `full`.

## Skill Invocation

Skills are invoked by agents during task execution. Typical workflow:

1. Agent receives task.
2. Invokes **intent-guardrail-resolver** to map touched files to risk tiers and guardrails.
3. Agent implements changes.
4. Invokes **focused-validation-router** to get minimal test commands.
5. Agent runs tests and reports.
6. If runtime paths were touched, invokes **runtime-log-contract-check**.
7. If behavior changes were proposed, invokes **sim-realism-risk-triage**.

Each skill definition includes a concrete input/output example.

## Workflow Phases

The agent lifecycle, from task intake to verification:

1. **Pre-flight** — invoke `intent-guardrail-resolver` to map risk tiers.
   Invoke `sim-realism-risk-triage` if behavior changes are proposed.
2. **Development** — implement changes. Use `systematic-debugging` when
   fixing failures. Use `runtime-log-contract-check` when touching runtime paths.
3. **Verification** — invoke `verification-gate` before claiming completion.
   This internally uses `focused-validation-router` for test selection.

## Safety Hooks

Two hook stages protect every Claude Code session:

| Stage | Script | Timeout | Purpose |
|-------|--------|---------|---------|
| PreToolUse | `pre_tool_safety_gate.py` | 10s | Block destructive operations (rm -rf, force push, hard reset) |
| PostToolUse | `post_tool_gate.py` | 300s | Validate markdown governance, Python docs, run focused tests |

Config: `.github/hooks/python-documentation-quality.json`

The PreToolUse gate exits 2 (blocks) on destructive patterns. Both gates
fail-open on internal errors (exit 0).

## Conventions

- **Naming**: kebab-case file stems with explicit suffixes (`.agent.md`, `.prompt.md`, `.skill.md`, `.instructions.md`)
- **Frontmatter**: all `.github/` markdown requires `type`, `status`, `updated`, `tags`
- **Registry**: active assets listed in `.github/agentic-assets-registry.md`

## See Also

> See [Module Map](../design/module-map.md) for the code layout agents navigate.
> See [Test Organization](../testing/test-organization.md) for test coverage by domain.
