---
type: registry
status: active
updated: 2026-04-04
tags: [agents, registry, governance]
---

# Agent Registry

## Active Agents

| Agent | File | Purpose |
|---|---|---|
| OPT Development Generalist | `.github/agents/opt-development-generalist.agent.md` | General feature work, bug fixes, refactors, tests, and reviews across OPT with intent-aware guardrails. |
| Control Runtime Safety Specialist | `.github/agents/control-runtime-safety-specialist.agent.md` | Runtime and control-loop updates where bounded outputs, fallback visibility, and deterministic cadence are critical. |
| Sensor Realism Specialist | `.github/agents/sensor-realism-specialist.agent.md` | Sensor-family realism, calibration, saturation, fallback, and sim-to-real fidelity changes. |
| UI Shared-State Specialist | `.github/agents/ui-shared-state-specialist.agent.md` | Dashboard/shared-state updates requiring lock-safe threading and persistence integrity. |
| Optimization Validation Specialist | `.github/agents/optimization-validation-specialist.agent.md` | Optimization, scenario sampling, and validation-pipeline reproducibility changes. |
| Agentic Governance Architect | `.github/agents/agentic-governance-architect.agent.md` | Governance updates for agents, prompts, skills, hooks, registries, and mirrored docs. |
| Python Documentation Overhaul | `.github/agents/python-documentation-overhaul.agent.md` | Long-run Python documentation refactors with convention enforcement and checkpointed execution. |

## Dispatch Rule

Use `OPT Development Generalist` for mixed scope or unclear ownership.

Prefer specialists when scope is concentrated:

1. `Control Runtime Safety Specialist`: control loops, runtime physics cadence, fallback semantics.
2. `Sensor Realism Specialist`: sensor families, calibration, saturation, modeled sensing behavior.
3. `UI Shared-State Specialist`: dashboard state, shared-state locking, persistence wiring.
4. `Optimization Validation Specialist`: optimization/search behavior, scenario sampling, validation artifacts.
5. `Agentic Governance Architect`: `.github` governance stack and workflow mirror synchronization.
6. `Python Documentation Overhaul`: queue-driven repo-wide Python documentation work.
