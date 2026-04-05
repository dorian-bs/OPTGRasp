---
type: workflow
status: active
updated: 2026-04-05
tags: [llm, workflow, agents, skills, governance]
---

# Specialized Agentic Toolkit

This is the canonical architecture for OPT's specialist LLM development stack.

## Layer 0: Shared Reference Memory

Shared memory surfaces:

- `.github/instructions/reference-memory-governance.instructions.md`
- `docs/reference/50_memory/memory-system-index.md`
- `docs/reference/50_memory/active-memory/`
- `docs/reference/50_memory/evolving-memory/`
- `docs/reference/50_memory/fixed-memory/`

This layer gives every specialist a shared memory-formation contract while preserving domain ownership through specialization notes.
`active-memory/` is the operational ingest plane, while evolving and fixed memory remain curated layers.

## Layer 1: Specialist Agents

Active specialist agents in `.github/agents`:

1. `AOPT` (default orchestrator and fallback)
2. `Control`
3. `Runtime`
4. `Sensor`
5. `UI`
6. `Optimization`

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

- `agents/control`
- `agents/runtime`
- `agents/sensor`
- `agents/ui`
- `agents/optimization`
- `manual/governance`
- `manual/periodic-reviews`
- `manual/python-documentation`

Legacy `manual/sensor-controller-overhaul` remains archived for historical context.

## Layer 4: Hooks And Contract Tests

Post-tool hooks now enforce four gate classes:

1. Markdown governance:
   - metadata, naming, index registration, link validity
2. Agentic asset linkage integrity:
   - prompt agent linkage
   - usage-folder and campaign-folder alignment
   - agent default skill/prompt resolution
3. Python documentation and focused validation routing:
   - docstring contract checks
   - focused control/runtime/UI/sensor/optimization/governance test routing
4. Reference-memory capture:
   - active-memory ledger refresh
   - operational queue refresh
   - legacy repo-memory import catalog refresh

Primary contract test:

- `src/tests/test_agentic_markdown_governance_contract.py`

## Dispatch Guidance

Use this route for high signal-to-noise execution:

1. Mixed scope or uncertain ownership:
   - start with `AOPT`
2. Control-loop behavior and fallback semantics:
   - `Control`
3. Runtime cadence, reset lifecycle, and simulator integration:
   - `Runtime`
4. Sensor-family modeling, calibration, saturation:
   - `Sensor`
5. Dashboard/shared-state/thread safety:
   - `UI`
6. Optimization reproducibility and validation artifacts:
   - `Optimization`

Behavior-change policy:

- Intentional behavior changes, including regressions, are allowed only when explicit, directionally aligned with realism-first goals, and validated.

Fast route helper prompt:

- `.github/prompts/manual/governance/dispatch.prompt.md`

## Maintenance Contract

Any structural update to agentic assets must synchronize:

1. `.github/agentic-assets-registry.md`
2. relevant sub-indexes (`agents`, `prompts`, `instructions`, `skills`)
3. `docs/reference/40_llm-workflow/agentic-assets-registry.md`
4. `docs/reference/50_memory/memory-system-index.md` and affected specialization memory notes when ownership or memory structure changes
5. `.github/CHANGELOG.md`

Run governance validation after structural updates:

```bash
python -m pytest src/tests/test_agentic_markdown_governance_contract.py -q
```
