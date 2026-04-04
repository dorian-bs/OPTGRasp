---
type: instruction
status: active
updated: 2026-04-04
version: 1.0
tags: [instruction, agentic, governance, toolkit]
description: "Use when editing agentic assets under .github to preserve registry, metadata, and mirror synchronization contracts."
name: "Agentic Toolkit Governance Convention"
applyTo: ".github/**/*.md"
---

# Agentic Toolkit Governance Convention

Apply this convention for all `.github` markdown assets.

## Goals

- Keep specialist agents, prompts, skills, instructions, hooks, and workflows coherent.
- Prevent index drift between `.github` and mirrored workflow docs.
- Preserve deterministic discovery for both humans and LLM agents.

## Required Checks Per Change

1. Metadata completeness:
   - Keep canonical frontmatter keys and type-specific required keys.
2. Registry synchronization:
   - Update `.github/agentic-assets-registry.md` and relevant sub-indexes in the same change.
3. Prompt wiring:
   - Prompt `agent` values must target existing active agent names.
   - Prompt `campaign` values should match campaign folder names.
   - Prompt paths should follow `.github/prompts/<usage>/<campaign>/` where `<usage>` is `agents` or `manual`.
4. Skill wiring:
   - Agent `default-skills` and `default-prompts` references must resolve to existing assets.
   - Agent registry references should use `.github/registry/agent-registry.md`.
5. Mirror synchronization:
   - Update `docs/reference/40_llm-workflow/agentic-assets-registry.md` and `docs/reference/40_llm-workflow/llm-workflow-index.md` when active surfaces change.
6. Change log:
   - Record structural updates in `.github/CHANGELOG.md`.
7. Behavioral change documentation:
   - If prompts or agents allow intentional regressions, keep the requirement explicit and validation-backed.

## Naming Rules

- Agent files: lowercase kebab-case + `.agent.md`
- Prompt files: lowercase kebab-case + `.prompt.md`
- Instruction files: lowercase kebab-case + `.instructions.md`
- Skill files: lowercase kebab-case + `.skill.md`

## Validation

Run governance checks after structural updates:

```bash
python -m pytest src/tests/test_agentic_markdown_governance_contract.py -q
```
