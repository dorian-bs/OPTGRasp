---
type: program
status: active
updated: 2026-04-02
tags: [llm, codex, refactor, compact-profile]
---

# Compact Profile Refactor Campaign

## Goal

Move the codebase from compatibility-first to compact-and-functional.
Behavior changes are allowed when they reduce complexity and are justified.
For major behavior-contract changes, stop and ask the user for approval before merge.

## Hard Rules

1. Prefer deletion over abstraction.
2. Prefer strict input contracts over alias and fallback coercion.
3. Remove duplicate helper layers and one-off wrappers.
4. Keep only safety-critical invariants.
5. Rewrite tests to validate the new compact contract.
6. Track removed behaviors explicitly in every wave.

## Safety Invariants To Keep

- Worker threads must not call DearPyGui item APIs directly.
- Runtime reset and debug synchronization must remain event-driven.
- Controller outputs remain bounded in safety-critical flows.
- Core scenario force synchronization remains functional for supported scenarios.

## Refactor Waves

- [Canonical Wave Prompt Pack](./wave-prompts.md)
- [Wave A](./wave-prompts.md#wave-a---redundancy-removal)
- [Wave B](./wave-prompts.md#wave-b---compatibility-purge)
- [Wave C](./wave-prompts.md#wave-c---schema-narrowing)
- [Wave D](./wave-prompts.md#wave-d---orchestration-compaction)
- [Wave E](./wave-prompts.md#wave-e---test-reset)

## Legacy Removal Ledger

For each pull request, append one row.

| Removed behavior | Why removed | New behavior | User impact | Verification |
|---|---|---|---|---|
| Example: scenario alias bench_lift | Drops alias map complexity | Only lift_cycle accepted | Old saved IDs fail fast | test_scenario_registry strict mode |

## Stop And Go Rules

Stop immediately when:

- Thread safety or event synchronization invariants fail.
- Bounded control output checks fail.
- Runtime reset cannot complete deterministically.

Continue when:

- Behavior loss is intentional and documented in the ledger.
- Focused tests pass for retained contract.
- File size and branch complexity decrease measurably.

## Verification Runbook

1. Run focused tests for the touched wave.
2. Run architecture graph analysis:

python run/architecture/analyze_codebase_graph.py --repo-root . --roots src/robot_grasp run --output-dir data/plots/architecture

3. Confirm no accidental new cycle and no safety-invariant regression.
4. Record before and after metrics: lines changed, functions removed, branches removed.

## Suggested Execution Cadence

- One wave per pull request.
- Keep each diff reviewable.
- Do not merge the next wave until safety invariants pass on the current wave.
