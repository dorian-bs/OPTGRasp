---
type: instruction
status: active
updated: 2026-04-08
version: 4.0
tags: [instruction, agentic, governance]
description: "Convention for editing agentic assets under .github/."
name: "Agentic Toolkit Governance Convention"
applyTo: ".github/**/*.md"
---

# Agentic Toolkit Governance Convention

Apply when editing `.github/` markdown assets.

## Required Checks

1. **Frontmatter**: keep `type`, `status`, `updated`, `tags` plus type-specific keys.
2. **Registry**: update `.github/agentic-assets-registry.md` when adding/removing assets.
3. **Naming**: kebab-case stems with suffixes: `.agent.md`, `.prompt.md`, `.instructions.md`, `.skill.md`.
4. **Prompts**: `agent` field must reference an active agent name.
5. **Mirror**: update `docs/llm/agent-workflow.md` when active surfaces change.
6. **Agent sections**: agent files must include Hand-Off Protocol, Known Failure Modes, and Context Budget sections.
7. **CLAUDE.md reference**: agent Validation sections must reference `CLAUDE.md > Test Commands` instead of inlining commands.

## Evolving Governance

Governance files (agents, instructions, hooks, CLAUDE.md) are living documents.
Changes that improve accuracy, reflect codebase evolution, or fix stale information are
welcome. The bar is: the change must be justified, tested, and must not weaken safety
invariants. Frozen references (paper, equations) follow the same principle — update when
genuinely necessary, not casually.

## Validation

```bash
python -m pytest src/tests/test_agentic_markdown_governance_contract.py src/tests/test_hook_markdown_and_agentic_integrity_gates.py -q
```
