---
type: instruction
status: active
updated: 2026-04-07
version: 2.0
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
5. **Mirror**: update `docs/llm-workflow.md` when active surfaces change.

## Validation

```bash
python -m pytest src/tests/test_agentic_markdown_governance_contract.py -q
```
