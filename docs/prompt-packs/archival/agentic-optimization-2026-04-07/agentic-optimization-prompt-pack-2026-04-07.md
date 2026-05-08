---
type: program-pack
status: active
created: 2026-04-07
updated: 2026-04-07
tags: [refactor, agentic, infrastructure, context-optimization, safety-hooks, governance]
scope: agentic-infrastructure
---

# Agentic Infrastructure Optimization — Prompt Pack 2026-04-07

## Goal

Address all 29 gaps identified in a full-codebase agentic infrastructure audit.
Make the LLM development setup safer, more context-efficient, and self-consistent
across all surfaces (agents, skills, prompts, hooks, docs, tests, settings).

**Product intent**: Transform a mature but inconsistent agentic stack into a
tight, self-validating development environment where agents operate with minimal
context waste, destructive operations are prevented, and cross-surface drift is
caught automatically.

## Problem Statement

### Current State

The agentic setup is mature (6 agents, 4 skills, 2 prompts, 2 instructions,
1 unified quality gate, 5 governance tests, 10 docs). However:

| Category | Gap Count | Impact |
|----------|-----------|--------|
| Infrastructure missing (settings, pre-tool hook, MCP) | 4 | Safety + friction |
| CLAUDE.md structure (directives, layering, pitfalls) | 5 | Context efficiency |
| Agent definitions (hand-off, failure modes, budget) | 4 | Repeat mistakes |
| Quality gate trigger coverage | 1 | Silent governance bypass |
| Prompts/skills (stale paths, missing routing, no examples) | 4 | Broken workflows |
| Documentation gaps (UI doc, skill usage, workflow) | 3 | Agent disorientation |
| Test coverage (context budget, cross-surface consistency) | 3 | Silent drift |
| Memory/registry (duplication, missing session learnings) | 3 | Context waste |
| CI version mismatch + config naming | 2 | CI failures |
| **Total** | **29** | |

### Why This Matters

Every gap is a failure mode for autonomous agents: missing pre-tool hooks allow
destructive operations; stale paths in prompts send agents to non-existent files;
test command duplication across 5 surfaces drifts silently; no context budget
lets agents waste their window reading irrelevant files.

## Execution Order

**Prompts 1A through 1D are fully independent and should run as 4 parallel agents.**
Prompts 2A-2C are parallel (after Phase 1). Prompts 3A-3B are parallel (after
Phase 2). Prompt 4A runs last after all others complete.

```
        +-- 1A (project config)    --+
        |                             |
        +-- 1B (pre-tool hook + CI)  +-- 2A (agents)  --+
START --+                             |                   |
        +-- 1C (post-tool expand)    +-- 2B (prompts)   +-- 3A (new tests)  --+
        |                             |                   |                     +-- 4A (sweep) -- DONE
        +-- 1D (CLAUDE.md)          +-- 2C (docs)      +-- 3B (registry)   --+
```

| Order | Prompt | Parallel Group | Title | Key Deliverable |
|-------|--------|---------------|-------|-----------------|
| 1 | [1A](prompt-1a-create-claude-project-config.prompt.md) | **Group 1** | Create `.claude/` Project Config | Project permissions + slash commands |
| 1 | [1B](prompt-1b-add-pre-tool-hook-fix-ci.prompt.md) | **Group 1** | Add PreToolUse Hook + Fix CI | Destructive-op prevention + Python 3.13 CI |
| 1 | [1C](prompt-1c-expand-post-tool-agentic-triggers.prompt.md) | **Group 1** | Expand Post-Tool Agentic Triggers | Full `.github/` governance coverage |
| 1 | [1D](prompt-1d-restructure-claude-md.prompt.md) | **Group 1** | Restructure CLAUDE.md | Behavioral directives + layered loading |
| 2 | [2A](prompt-2a-enhance-agent-definitions.prompt.md) | **Group 2** (after 1) | Enhance Agent Definitions | Hand-off + failure modes + context budget |
| 2 | [2B](prompt-2b-fix-prompts-and-skills.prompt.md) | **Group 2** (after 1) | Fix Prompts and Skills | Stale paths fixed + examples added |
| 2 | [2C](prompt-2c-update-docs-and-instructions.prompt.md) | **Group 2** (after 1) | Update Docs + Instructions | New `docs/ui.md` + expanded workflow |
| 3 | [3A](prompt-3a-add-infrastructure-quality-tests.prompt.md) | **Group 3** (after 2) | Add Infrastructure Quality Tests | Context budget + cross-surface tests |
| 3 | [3B](prompt-3b-update-registry-and-memory.prompt.md) | **Group 3** (after 2) | Update Registry + Memory | Registry synced + memory restructured |
| 4 | [4A](prompt-4a-final-validation-sweep.prompt.md) | **Group 4** (after all) | Final Validation Sweep | Full green + completion report |

### Optimal Agent Execution Plan

For maximum parallelism in Claude Code with the Agent tool:

```
Phase 1 — Launch 4 agents simultaneously:
  Agent A: prompt-1a (creates: .claude/settings.json, .claude/commands/*)
  Agent B: prompt-1b (creates: pre_tool_safety_gate.py; modifies: hook config, CI, pipeline test)
  Agent C: prompt-1c (modifies: post_tool_gate.py, integrity test)
  Agent D: prompt-1d (modifies: CLAUDE.md)

Phase 2 — After all Phase 1 agents complete:
  Agent E: prompt-2a (modifies: all 6 .github/agents/*.agent.md)
  Agent F: prompt-2b (modifies: 2 prompts + 4 skills)
  Agent G: prompt-2c (creates: docs/ui.md; modifies: 2 instructions + docs/llm-workflow.md)

Phase 3 — After all Phase 2 agents complete:
  Agent H: prompt-3a (creates: 2 new test files)
  Agent I: prompt-3b (modifies: registry + MEMORY.md)

Phase 4 — After ALL agents complete:
  Agent J: prompt-4a (read-only validation sweep)
```

**No file conflicts exist between agents in the same group** — each touches a
completely disjoint set of files.

## Shared Context

All prompts must read [shared-context.md](shared-context.md) before starting.

## Key Files Touched

- `.claude/settings.json` — new project permissions
- `.claude/commands/validate.md`, `.claude/commands/dispatch.md` — new slash commands
- `.github/hooks/scripts/pre_tool_safety_gate.py` — new PreToolUse gate
- `.github/hooks/python-documentation-quality.json` — hook config expanded
- `.github/hooks/scripts/post_tool_gate.py` — agentic trigger expansion
- `.github/workflows/sanity.yml` — Python version fix
- `CLAUDE.md` — restructured for context efficiency
- `.github/agents/*.agent.md` (6 files) — enhanced with hand-off, failure modes, budgets
- `.github/prompts/*.prompt.md` (2 files) — stale paths fixed, deduplication
- `.github/skills/*.skill.md` (4 files) — examples + routing added
- `.github/instructions/*.instructions.md` (2 files) — updated governance checks
- `docs/ui.md` — new UI subsystem doc
- `docs/llm-workflow.md` — expanded with slash commands + safety hooks
- `src/tests/test_agentic_context_budget.py` — new context budget tests
- `src/tests/test_agentic_cross_surface_consistency.py` — new cross-surface tests
- `src/tests/test_hook_pipeline_contract.py` — PreToolUse pipeline tests
- `src/tests/test_hook_markdown_and_agentic_integrity_gates.py` — new trigger tests
- `.github/agentic-assets-registry.md` — synced with new assets

## Dependencies

No new external dependencies required.

## Intentional Behavior Changes

**None.** All changes target the agentic infrastructure layer. No simulation
runtime code is modified. Sensor routing, controller outputs, physics stepping,
and optimization evaluation are completely unchanged.

## Validation Strategy

Each prompt includes focused validation commands. After all prompts complete:

```bash
# Full test suite — must match or exceed pre-refactor pass count (430+)
python -m pytest src/tests/ -q --tb=short

# All governance + infrastructure tests
python -m pytest \
  src/tests/test_agentic_markdown_governance_contract.py \
  src/tests/test_hook_markdown_and_agentic_integrity_gates.py \
  src/tests/test_hook_pipeline_contract.py \
  src/tests/test_agentic_context_budget.py \
  src/tests/test_agentic_cross_surface_consistency.py -q

# Import smoke test — all packages must resolve
python -c "
import importlib, pkgutil, robot_grasp
for importer, modname, ispkg in pkgutil.walk_packages(
    robot_grasp.__path__, prefix='robot_grasp.'
):
    try:
        importlib.import_module(modname)
    except Exception as e:
        print(f'FAIL: {modname}: {e}')
"
```

Pre-existing failures (4 in `test_optimization_fitness_components.py`) are
known and unrelated to this refactor.
