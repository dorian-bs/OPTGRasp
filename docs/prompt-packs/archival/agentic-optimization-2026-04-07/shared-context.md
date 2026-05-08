---
type: reference
status: active
updated: 2026-04-07
tags: [agentic, infrastructure, optimization, context]
---

# Shared Context For Agentic Optimization Prompt Pack

Use this context block in every standalone batch window.

## Mandatory Reads Before Editing

1. `CLAUDE.md`
2. `.github/agentic-assets-registry.md`
3. The specific files listed in each prompt's "Files to MODIFY/CREATE" section

## Background

A full-codebase audit identified 29 gaps in the agentic LLM development
infrastructure across safety, context efficiency, cross-surface consistency,
documentation, and test coverage.

### Current Infrastructure Inventory

| Category | Count | Location |
|----------|-------|----------|
| Domain agents | 6 | `.github/agents/*.agent.md` |
| Prompts | 2 | `.github/prompts/*.prompt.md` |
| Skills | 4 | `.github/skills/*.skill.md` |
| Instructions | 2 | `.github/instructions/*.instructions.md` |
| Hooks | 1 PostToolUse | `.github/hooks/` |
| Governance tests | 5 | `src/tests/test_agentic_*.py`, `src/tests/test_hook_*.py` |
| Docs | 10 | `docs/*.md` |
| Project config | None | `.claude/` does not exist |

### Gap Categories Being Addressed

1. **Infrastructure** (#1-4): No `.claude/settings.json`, no PreToolUse hook, no slash commands
2. **CLAUDE.md** (#5-9): No behavioral directives, no layering, test cmd duplication
3. **Agents** (#10-13): No hand-off protocol, no failure modes, no context budget
4. **Quality gate** (#14): Agentic triggers only cover `.github/hooks/`, not full `.github/`
5. **Prompts/skills** (#15-20): Stale paths, missing routing, no examples, CI version wrong
6. **Docs** (#21-23): No `docs/ui.md`, incomplete `llm-workflow.md`
7. **Memory/registry** (#24-26): MEMORY.md duplicates CLAUDE.md content
8. **Tests** (#27-29): No context budget or cross-surface consistency tests

## Product Mission Context

OPT is a realism-first robotics simulator for sim-to-real transfer of tactile
grasp control. This prompt pack targets only the agentic infrastructure layer —
no simulation code is modified.

## Key Source Files

### Hook Infrastructure
- `.github/hooks/python-documentation-quality.json` — hook pipeline config (PostToolUse only, needs PreToolUse)
- `.github/hooks/scripts/post_tool_gate.py` (447 lines) — unified quality gate
- Lines 68-71: agentic test suite triggers (currently only `.github/hooks/`)

### Agent Definitions (6 files, 41-49 lines each)
- `.github/agents/opt.agent.md` — AOPT orchestrator
- `.github/agents/control.agent.md` — Control specialist
- `.github/agents/runtime.agent.md` — Runtime specialist
- `.github/agents/sensor.agent.md` — Sensor specialist
- `.github/agents/ui.agent.md` — UI specialist
- `.github/agents/optimization.agent.md` — Optimization specialist

### Prompts and Skills
- `.github/prompts/dispatch.prompt.md` — task routing (duplicates test commands)
- `.github/prompts/review.prompt.md` — domain review (has stale `src/*.py` flat paths)
- `.github/skills/focused-validation-router.skill.md` — missing sensor + optimization routing
- `.github/skills/intent-guardrail-resolver.skill.md` — no concrete example
- `.github/skills/runtime-log-contract-check.skill.md` — no concrete example
- `.github/skills/sim-realism-risk-triage.skill.md` — no concrete example

### CI and Config
- `.github/workflows/sanity.yml` — uses Python 3.11 (should be 3.13)
- `CLAUDE.md` (116 lines) — needs restructuring

### Test Files (governance)
- `src/tests/test_agentic_markdown_governance_contract.py`
- `src/tests/test_hook_markdown_and_agentic_integrity_gates.py`
- `src/tests/test_hook_pipeline_contract.py`
- `src/tests/test_python_documentation_convention_contract.py`
- `src/tests/test_hook_python_doc_gate.py` (redirect stub)

## Global Guardrails

1. **No runtime behavior changes** to the simulation — all changes target agentic infrastructure only.
2. **Governance tests must pass** after every prompt.
3. **No new external dependencies**.
4. **Follow existing conventions** — frontmatter schemas, kebab-case naming, module docstring sections.
5. **Minimize diff size** — targeted edits, not full-file rewrites.
6. **Update `updated` frontmatter** on every modified `.github/` markdown file.
7. **Keep agent files under 65 lines** — reference docs instead of inlining content.
8. **CLAUDE.md under 150 lines** — delegate detail to domain docs and agent files.

## Validation Command Sets

Full test suite:
```bash
python -m pytest src/tests/ -q --tb=short
```

Governance tests:
```bash
python -m pytest \
  src/tests/test_agentic_markdown_governance_contract.py \
  src/tests/test_hook_markdown_and_agentic_integrity_gates.py -q
```

Hook pipeline tests:
```bash
python -m pytest src/tests/test_hook_pipeline_contract.py -q
```

All infrastructure tests (after Phase 3):
```bash
python -m pytest \
  src/tests/test_agentic_markdown_governance_contract.py \
  src/tests/test_hook_markdown_and_agentic_integrity_gates.py \
  src/tests/test_hook_pipeline_contract.py \
  src/tests/test_agentic_context_budget.py \
  src/tests/test_agentic_cross_surface_consistency.py -q
```
