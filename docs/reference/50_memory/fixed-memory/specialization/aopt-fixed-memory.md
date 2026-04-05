---
type: memory
memory-class: fixed
specialization: aopt
status: active
updated: 2026-04-05
stability: consolidated
backing-evidence: AGENTS.md,.github/copilot-instructions.md,.github/agents/opt.agent.md
tags: [memory, fixed, aopt, orchestration]
---

# AOPT Fixed Memory

## Canonical Guidance

- Load repository rules, code-map context, and shared memory context before editing.
- Use the smallest coherent change set that fully resolves the task.
- Delegate to a specialist only when ownership is concentrated in one high-risk subsystem.
- Structural changes in `.github` or `docs/reference` must update registries, mirrors, and vault indexes in the same change.
- Cross-domain understanding should be promoted from evolving memory into fixed memory only after validation or repeated successful use.
- `AOPT` owns the active-memory capture architecture, including generated ledgers, operational queues, and the legacy repo-memory manifest.

## Update Triggers

- startup context order changes
- specialist ownership boundaries change
- registry and mirror synchronization requirements change

## Validation Backing

- `.github/agents/opt.agent.md`
- `.github/agentic-assets-registry.md`
- `src/tests/test_agentic_markdown_governance_contract.py`

## Data And Storage Implications

- `AOPT` owns the cross-cutting memory index and should keep specialization memory links current when the vault structure changes.
- `AOPT` should keep `/memories/repo` represented through the active-memory import catalog instead of treating it as a first-class canonical vault layer.