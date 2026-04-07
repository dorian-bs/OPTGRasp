---
type: prompt
status: active
updated: 2026-04-07
tags: [prompt, agents, hand-off, failure-modes, context-budget]
decision: 2A
---

# Prompt 2A — Enhance Agent Definitions

## Prompt Text

You are executing agentic optimization batch 2A.

Objective:
- Add hand-off protocol, known failure modes, and context budget directives to all 6 agent definitions.
- Replace inline test commands with references to `CLAUDE.md > Test Commands (Canonical Source)`.
- Keep each agent under 65 lines total.

Mandatory context:
- Read `prompt-packs/agentic-optimization-2026-04-07/shared-context.md` first.
- Read `CLAUDE.md` fully (to verify Test Commands section exists as canonical source).
- Read all 6 agent files fully:
  - `.github/agents/opt.agent.md`
  - `.github/agents/control.agent.md`
  - `.github/agents/runtime.agent.md`
  - `.github/agents/sensor.agent.md`
  - `.github/agents/ui.agent.md`
  - `.github/agents/optimization.agent.md`

Primary scope (all MODIFY):
- `.github/agents/opt.agent.md`
- `.github/agents/control.agent.md`
- `.github/agents/runtime.agent.md`
- `.github/agents/sensor.agent.md`
- `.github/agents/ui.agent.md`
- `.github/agents/optimization.agent.md`

## Problem Analysis

Current agent files (41-49 lines) lack:
1. **Hand-off protocol** — when an agent discovers cross-domain impact, there's no
   documented protocol for delegation. Agents either over-extend or stop too early.
2. **Known failure modes** — domain-specific mistakes repeat across sessions because
   agents don't know what went wrong before.
3. **Context budget** — agents speculatively read 10+ files before starting, wasting
   context window on background reading.
4. **Test command duplication** — each agent inlines test commands that duplicate
   CLAUDE.md, creating 5-way synchronization burden.

## Implementation Plan

For each of the 6 agents, apply these additions. Keep total size under 65 lines.

### Addition 1: Hand-Off Protocol (~4 lines per agent)

Add after the "Rules" section:

**AOPT** (`opt.agent.md`):
```markdown
## Hand-Off Protocol
Hand off when scope narrows to a single high-risk domain and the specialist
mental model would prevent errors. Format: "State: [done], [remaining],
[files touched], [test status]."
```

**Control** (`control.agent.md`):
```markdown
## Hand-Off Protocol
Hand off to Runtime when changes affect physics loop timing.
Hand off to UI when changes require new dashboard controls or bindings.
```

**Runtime** (`runtime.agent.md`):
```markdown
## Hand-Off Protocol
Hand off to Control when force-loop semantics need review.
Hand off to UI when SharedState schema changes affect dashboard rendering.
```

**Sensor** (`sensor.agent.md`):
```markdown
## Hand-Off Protocol
Hand off to Runtime when sensor mixin behavior changes affect stepping.
Hand off to UI when new sensor controls or overrides are needed.
```

**UI** (`ui.agent.md`):
```markdown
## Hand-Off Protocol
Hand off to Runtime when SharedState mutations affect physics loop invariants.
Hand off to Optimization when UI-coupled worker behavior changes.
```

**Optimization** (`optimization.agent.md`):
```markdown
## Hand-Off Protocol
Hand off to Runtime when evaluation loop changes affect physics stepping.
Hand off to UI when result schema or optimization UI surface changes.
```

### Addition 2: Known Failure Modes (~4-6 lines per agent)

Add after Hand-Off Protocol:

**AOPT**:
```markdown
## Known Failure Modes
- Over-reading context before implementing (>5 files before first edit).
- Delegating too late after already making domain-specific changes.
- Forgetting to update docs when behavior contracts change.
```

**Control**:
```markdown
## Known Failure Modes
- Unbounded force output in RELEASE phase when fallback is not explicit.
- Divergent PID/MPC force-intent semantics from parallel edits.
- Adding a control parameter without wiring all 4 surfaces: defaults, runtime sync, UI, optimization bounds.
```

**Runtime**:
```markdown
## Known Failure Modes
- Deadlock from nested SharedState lock acquisition.
- Calling DearPyGui APIs from physics thread (crashes silently on some platforms).
- Reset lifecycle not consuming intent atomically (race between UI and physics).
```

**Sensor**:
```markdown
## Known Failure Modes
- Silent sign inversion in inference paths between model families.
- Saturation bounds not applied before clipping (values leak outside physical range).
- Missing strict-mode fallback when surrogate artifact fails to load.
```

**UI**:
```markdown
## Known Failure Modes
- DPG item-tag rename breaking persistence without explicit migration.
- Callback side-effects outside lock boundary causing non-deterministic state.
- Reset-sensitive changes not triggering `_request_full_env_reset`.
```

**Optimization**:
```markdown
## Known Failure Modes
- Stale CasADi solver state after horizon parameter change mid-optimization.
- Non-deterministic sampling under threading when seed is not propagated per-worker.
- Schema drift between UI result payloads and headless result format.
```

### Addition 3: Context Budget (~2 lines per agent)

Add after Known Failure Modes:

```markdown
## Context Budget
Read `CLAUDE.md` + domain doc + at most 3 source files before starting.
Load additional files on demand as the task unfolds.
```

### Addition 4: Replace inline test commands

For all agents except AOPT, replace the Validation section's inline pytest
commands with a reference:

```markdown
## Validation
Run the [domain] test commands from `CLAUDE.md > Test Commands (Canonical Source)`.
```

For AOPT, keep the full-suite reference:
```markdown
## Validation
For cross-cutting changes, run the full suite from `CLAUDE.md > Test Commands (Canonical Source)`.
For domain-specific changes, run the focused domain commands from that section.
```

### Addition 5: Update frontmatter

Set `updated: 2026-04-07` on all 6 files (already current, but confirm).

## Validation

```bash
python -m pytest src/tests/test_agentic_markdown_governance_contract.py -q

# Verify each agent has new sections and is under budget
python -c "
from pathlib import Path
for f in sorted(Path('.github/agents').glob('*.agent.md')):
    text = f.read_text()
    lines = len(text.splitlines())
    for section in ['Hand-Off', 'Known Failure Modes', 'Context Budget']:
        assert section in text, f'{f.name}: missing {section}'
    assert lines <= 65, f'{f.name}: {lines} lines (max 65)'
    print(f'{f.name}: {lines} lines, all sections present')
"
```

## Deliverables

1-6. All 6 `.github/agents/*.agent.md` files enhanced with hand-off, failure modes, context budget.

## Checkpoint Summary Format

Report:
- Per-agent line counts (before/after).
- Sections added to each agent.
- Governance test results.
- Confirm all agents under 65-line budget.
