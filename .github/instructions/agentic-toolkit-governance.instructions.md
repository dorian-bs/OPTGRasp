---
type: instruction
status: active
updated: 2026-04-25
version: 5.0
tags: [instruction, agentic, governance]
description: "Convention for editing agentic assets under .github/."
name: "Agentic Toolkit Governance Convention"
applyTo: ".github/**/*.md"
---

# Agentic Toolkit Governance

## Required

1. Frontmatter keys: `type`, `status`, `updated`, `tags` plus type-specific keys (see hook validator).
2. Filename suffixes: `.agent.md`, `.prompt.md`, `.instructions.md`, `.skill.md`, kebab-case stems.
3. Active assets must appear in `.github/agentic-assets-registry.md` by full repo path.
4. Update `docs/llm/agent-workflow.md` when active surfaces change.
5. Frontmatter `agent` field on prompts must reference an active agent name.

## Validation

```bash
python -m pytest src/tests/test_agentic_markdown_governance_contract.py src/tests/test_hook_markdown_and_agentic_integrity_gates.py -q
```
