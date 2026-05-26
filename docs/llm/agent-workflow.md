---
type: doc
status: active
updated: 2026-05-25
tags: [llm, workflow]
---

> **Nav:** [Home](../index.md) / [LLM Development](.)

# LLM Agent Workflow

Read `CLAUDE.md` first. The OPT project does not register a specialized subagent — work with the default Claude Code agent. `CLAUDE.md > Key Paths` plus `docs/design/module-map.md` provide the path → docs/sources map for on-demand context loading.

## Loop
1. Read `CLAUDE.md` for invariants.
2. Read the domain doc and ≤3 sources matching touched paths.
3. Make the smallest coherent change.
4. Run focused tests via `.github/skills/focused-validation-router.skill.md` (commands canonical in `CLAUDE.md > Test Commands`).
5. Update docs when behavior contracts change.

## Hooks

| Stage | Script | Purpose |
|---|---|---|
| PreToolUse | `.github/hooks/scripts/pre_tool_safety_gate.py` | Block destructive ops |
| PostToolUse | `.github/hooks/scripts/post_tool_gate.py` | Markdown governance + Python doc + focused tests |

Config: `.github/hooks/python-documentation-quality.json`. Gates fail-open on internal errors.

## Slash command
`/validate [domain]` runs the focused command set for `control | ui | sensor | optimization | governance | full` (see `.claude/commands/validate.md`).

## Prompt Library

- `.github/prompts/paper-result-plots.prompt.md` generates a small, non-redundant set of paper-ready plots from optimization result folders.

## Conventions
- Kebab-case file stems with explicit suffixes.
- All `.github/` markdown requires frontmatter: `type`, `status`, `updated`, `tags`.
- Active assets listed in `.github/agentic-assets-registry.md`.

## See also
- [Module Map](../design/module-map.md)
- [Test Organization](../testing/test-organization.md)
