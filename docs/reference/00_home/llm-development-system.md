---
type: workflow
status: active
updated: 2026-04-04
tags: [llm, workflow, copilot, codex]
---

# LLM Development System

This system keeps LLM usage consistent across feature work, refactors, and validation runs.

## Loop

1. Capture intent in one note under 00_home or 20_programs.
2. Resolve active agentic assets and prompt surfaces from `.github/agentic-assets-registry.md`.
3. Resolve touched modules using `docs/reference/60_code-map/module-intent-registry.json` and generated module notes.
4. Ask the agent for a concrete plan with explicit file paths and tests.
5. Implement in small batches with tests after each batch.
6. Allow strong simplification decisions; do not preserve complexity-only compatibility.
7. If a major behavior-contract change is needed, ask the user for approval before merge.
8. Record what changed and why in a dated review note and [Vault Change Log](./VAULT-CHANGELOG.md).
9. Link new notes back to [INDEX](./opt-local-brain-home.md).

## Prompt Frames That Work Well

Planning prompt:

"Use the active plan note and produce a 5-step implementation plan with exact tests and acceptance checks."

Execution prompt:

"Implement only step 1. Run the listed tests. Stop and report diff plus risk notes."

Review prompt:

"Do a severity-ordered review. Focus on behavior regressions, hidden coupling, and missing tests."

## Compact Profile Refactor Pack

Use this pack when you want aggressive code compaction over backward compatibility.

- [Compact Refactor Campaign](../40_llm-workflow/compact-profile/campaign-compact-refactor.md)
- [Canonical Wave Prompt Pack](../40_llm-workflow/compact-profile/wave-prompts.md)

## Obsidian Map Automation

- [Obsidian Code Map Automation](../40_llm-workflow/obsidian-code-map-automation.md)
- [Agentic Development Operating System](../40_llm-workflow/agentic-development-operating-system.md)

## Knowledge Placement

- Stable technical references: 10_domains
- Ongoing refactor programs: 20_programs
- Time-stamped audits and outcomes: 30_reviews
- Agent process and productivity stack: 40_llm-workflow
- Reusable note templates: 90_templates
