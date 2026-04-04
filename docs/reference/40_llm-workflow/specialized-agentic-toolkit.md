---
type: workflow
status: active
updated: 2026-04-04
tags: [llm, workflow, agents, skills, governance]
---

# Specialized Agentic Toolkit

This is the canonical architecture for OPT's specialist LLM development stack.

## Layer 1: Specialist Agents

Active specialist agents in `.github/agents`:

1. `Control Runtime Safety Specialist`
2. `Sensor Realism Specialist`
3. `UI Shared-State Specialist`
4. `Optimization Validation Specialist`
5. `Agentic Governance Architect`
6. `Python Documentation Overhaul`
7. `OPT Development Generalist` (default orchestrator and fallback)

## Layer 2: Reusable Skills

Reusable skill contracts in `.github/skills`:

- `intent-guardrail-resolver.skill.md`
- `focused-validation-router.skill.md`
- `runtime-log-contract-check.skill.md`
- `sim-realism-risk-triage.skill.md`
- `agentic-registry-sync.skill.md`

Skills hold repeatable execution logic so agent files stay concise and composable.

## Layer 3: Campaign Prompt Packs

Campaign prompt packs in `.github/prompts`:

- `control-runtime-safety`
- `sensor-realism`
- `ui-shared-state`
- `optimization-validation`
- `agentic-governance`
- `python-documentation`

Legacy `sensor-controller-overhaul` remains archived for historical context.

## Layer 4: Hooks And Contract Tests

Post-tool hooks now enforce three gate classes:

1. Markdown governance:
   - metadata, naming, index registration, link validity
2. Agentic asset linkage integrity:
   - prompt agent linkage
   - campaign-folder alignment
   - agent default skill/prompt resolution
3. Python documentation and focused validation routing:
   - docstring contract checks
   - focused runtime/UI/sensor/optimization/agentic test routing

Primary contract test:

- `src/tests/test_agentic_markdown_governance_contract.py`

## Dispatch Guidance

Use this route for high signal-to-noise execution:

1. Mixed scope or uncertain ownership:
   - start with `OPT Development Generalist`
2. Control-loop, fallback semantics, runtime cadence:
   - `Control Runtime Safety Specialist`
3. Sensor-family modeling, calibration, saturation:
   - `Sensor Realism Specialist`
4. Dashboard/shared-state/thread safety:
   - `UI Shared-State Specialist`
5. Optimization reproducibility and validation artifacts:
   - `Optimization Validation Specialist`
6. `.github` governance and workflow registry edits:
   - `Agentic Governance Architect`

Fast route helper prompt:

- `.github/prompts/agentic-governance/dispatch.prompt.md`

## Maintenance Contract

Any structural update to agentic assets must synchronize:

1. `.github/agentic-assets-registry.md`
2. relevant sub-indexes (`agents`, `prompts`, `instructions`, `skills`)
3. `docs/reference/40_llm-workflow/agentic-assets-registry.md`
4. `.github/CHANGELOG.md`

Run governance validation after structural updates:

```bash
python -m pytest src/tests/test_agentic_markdown_governance_contract.py -q
```
