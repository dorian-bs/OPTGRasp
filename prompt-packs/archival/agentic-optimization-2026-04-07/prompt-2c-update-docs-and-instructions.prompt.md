---
type: prompt
status: active
updated: 2026-04-07
tags: [prompt, docs, instructions, ui, workflow]
decision: 2C
---

# Prompt 2C — Update Docs and Instructions

## Prompt Text

You are executing agentic optimization batch 2C.

Objective:
- Create the missing `docs/ui.md` documenting the UI subsystem.
- Expand `docs/llm-workflow.md` with slash commands, skill usage, and safety hooks.
- Update governance instruction to reflect new agent section requirements.
- Minor update to Python doc convention instruction.

Mandatory context:
- Read `prompt-packs/agentic-optimization-2026-04-07/shared-context.md` first.
- Read `CLAUDE.md` fully.
- Read `docs/architecture.md` fully (for UI subsystem context).
- Read `docs/llm-workflow.md` fully.
- Read `.github/instructions/agentic-toolkit-governance.instructions.md` fully.
- Read `.github/instructions/python-documentation-convention.instructions.md` fully.
- Read `src/robot_grasp/ui/dashboard/manager.py` lines 1-50 (for UI structure).
- Read `src/robot_grasp/ui/runtime/shared/state.py` lines 1-50.
- Read `src/robot_grasp/ui/runtime/physics/thread.py` lines 1-50.

Primary scope:
- `docs/ui.md` (CREATE)
- `docs/llm-workflow.md` (MODIFY)
- `.github/instructions/agentic-toolkit-governance.instructions.md` (MODIFY)
- `.github/instructions/python-documentation-convention.instructions.md` (MODIFY)

## Problem Analysis

### No UI documentation
The UI is the most complex subsystem — 7 dashboard mixins, 6 physics thread
mixins, SharedState with ~1800 lines. No dedicated doc exists. Agents working
on UI code must piece together understanding from `docs/architecture.md` and
source code, wasting significant context.

### Incomplete LLM workflow doc
`docs/llm-workflow.md` describes the agent/skill/prompt inventory but doesn't
explain: how to use slash commands, how to compose skills in a workflow, or
how safety hooks work.

### Governance instruction gaps
The governance instruction doesn't require agents to have hand-off protocol,
known failure modes, or context budget sections (which will exist after prompt 2A).

## Implementation Plan

### Step 1: Create `docs/ui.md`

Create approximately 80-100 lines covering:

```markdown
---
type: doc
status: active
updated: 2026-04-07
tags: [ui, dashboard, shared-state, dpg]
---

# UI Subsystem

Guide for LLM agents working on the dashboard, SharedState, and UI-runtime interaction.

## Architecture

The UI subsystem bridges the interactive dashboard and the physics simulation
through a lock-protected SharedState object.

```
UIManager (DearPyGui) <-> SharedState (lock-protected) <-> PhysicsThread (MuJoCo)
```

## Dashboard Manager

`src/robot_grasp/ui/dashboard/manager.py` composes 7 feature mixins:

| Mixin | Module | Responsibility |
|-------|--------|---------------|
| Layout | `interaction/layout.py` | Two-column build: camera + controls (left), plots (right) |
| Controls | `interaction/controls.py` | Settings tabs: Simulation, Controller, Optimization, Advanced |
| Runtime | `interaction/runtime.py` | Runtime control buttons, status indicators |
| Callbacks | `interaction/callbacks.py` | `_set_var` / `_normalize_callback_value` / side-effects pipeline |
| Plotting | `analysis/plotting.py` | Graph surfaces: force, ADC, torque, diagnostics, optimization |
| Persistence | `analysis/persistence.py` | Profile save/load, recipe management |
| Optimization | `analysis/optimization.py` | UI-coupled optimization controls and result display |

### Callback Pipeline

```
User input -> _set_var -> _normalize_callback_value -> lock(SharedState) -> write -> _apply_var_side_effects
```

Reset-sensitive changes trigger `_request_full_env_reset`, which sets the
SharedState reset intent for the physics thread to consume.

### DPG Item-Tag Contract

DearPyGui item tags are **API contracts**. Renaming a tag breaks:
- Persistence schemas (saved profiles reference tags by name)
- Cross-mixin references (plotting reads layout tags)
- Test assertions

Never rename tags without explicit migration.

## Physics Thread

`src/robot_grasp/ui/runtime/physics/thread.py` composes 6 step mixins:

| Mixin | Module | Responsibility |
|-------|--------|---------------|
| Loop | `mixins/loop.py` | Main stepping loop, cadence quantization |
| Env | `mixins/env.py` | MuJoCo environment bootstrap and rebuild |
| ControlLifecycle | `mixins/control_lifecycle.py` | Controller scheduling, parameter sync |
| Sensor | `mixins/sensor.py` | Sensor pipeline, dynamic effects |
| Actuation | `mixins/actuation.py` | Topology-mapped actuator routing |
| Bootstrap | `mixins/bootstrap.py` | Thread startup, signal handling |

## SharedState Thread Boundary

`src/robot_grasp/ui/runtime/shared/state.py` (~1800 lines) mediates all
UI-physics communication. Key contracts:

- **Lock all cross-thread mutations.** Physics thread reads/writes and UI
  reads/writes must both acquire the lock.
- **UI thread owns DPG calls.** Physics thread must never call DearPyGui APIs.
- **Queue-based sample transfer.** Physics thread publishes samples to a bounded
  queue; UI thread drains and plots.
- **Reset lifecycle.** UI sets reset intent → physics thread consumes it atomically →
  rebuilds env/controller → emits reset-sync event.

## Invariants

1. Never call DearPyGui item APIs from worker threads.
2. Lock all cross-thread SharedState mutations.
3. Preserve DPG item-tag stability (treat as API contracts).
4. Callback side-effects must be deterministic and bounded.
5. Reset-sensitive changes must trigger `_request_full_env_reset`.

## Quality Gate

UI/SharedState tests:
```bash
python -m pytest src/tests/test_shared_state_controller_io.py src/tests/test_dashboard_helpers.py src/tests/test_dashboard_mixin_characterization.py -q
```
```

### Step 2: Expand `docs/llm-workflow.md`

Add 3 new sections after the "Quality Gates" section:

```markdown
## Slash Commands

Two slash commands are available in Claude Code sessions:

| Command | Usage | Purpose |
|---------|-------|---------|
| `/validate [domain]` | `/validate control` | Run focused tests for a domain |
| `/dispatch [task]` | `/dispatch "fix PID gain"` | Route task to specialist agent |

Domains for `/validate`: `control`, `ui`, `sensor`, `optimization`, `governance`, `full`.

## Skill Invocation

Skills are invoked by agents during task execution. Typical workflow:

1. Agent receives task.
2. Invokes **intent-guardrail-resolver** to map touched files to risk tiers and guardrails.
3. Agent implements changes.
4. Invokes **focused-validation-router** to get minimal test commands.
5. Agent runs tests and reports.
6. If runtime paths were touched, invokes **runtime-log-contract-check**.
7. If behavior changes were proposed, invokes **sim-realism-risk-triage**.

Each skill definition includes a concrete input/output example.

## Safety Hooks

Two hook stages protect every Claude Code session:

| Stage | Script | Timeout | Purpose |
|-------|--------|---------|---------|
| PreToolUse | `pre_tool_safety_gate.py` | 10s | Block destructive operations (rm -rf, force push, hard reset) |
| PostToolUse | `post_tool_gate.py` | 300s | Validate markdown governance, Python docs, run focused tests |

Config: `.github/hooks/python-documentation-quality.json`

The PreToolUse gate exits 2 (blocks) on destructive patterns. Both gates
fail-open on internal errors (exit 0).
```

Also update the "Quality Gates" section to mention the expanded agentic triggers:

Add after the existing bullets:
```markdown
- Expanded agentic triggers: editing any file under `.github/agents/`, `.github/prompts/`,
  `.github/skills/`, or `.github/instructions/` now triggers governance tests.
```

### Step 3: Update governance instruction

In `.github/instructions/agentic-toolkit-governance.instructions.md`, add to
Required Checks:

```markdown
6. **Agent sections**: agent files must include Hand-Off Protocol, Known Failure Modes, and Context Budget sections.
7. **CLAUDE.md reference**: agent Validation sections must reference `CLAUDE.md > Test Commands` instead of inlining commands.
```

Update the validation command:
```markdown
## Validation

```bash
python -m pytest src/tests/test_agentic_markdown_governance_contract.py src/tests/test_hook_markdown_and_agentic_integrity_gates.py -q
```
```

Set `updated: 2026-04-07` and `version: 3.0`.

### Step 4: Minor update to Python doc convention instruction

In `.github/instructions/python-documentation-convention.instructions.md`,
add to the "Editing Rhythm" section:

```markdown
6. The hook pipeline validates docs via both PreToolUse (safety) and PostToolUse (conventions) gates.
```

Set `updated: 2026-04-07`.

## Validation

```bash
python -m pytest src/tests/test_agentic_markdown_governance_contract.py -q

python -c "
from pathlib import Path
assert Path('docs/ui.md').exists(), 'docs/ui.md not created'
text = Path('docs/llm-workflow.md').read_text()
for section in ['Slash Commands', 'Skill Invocation', 'Safety Hooks']:
    assert section in text, f'Missing section in llm-workflow.md: {section}'
print('All doc updates verified')
"
```

## Deliverables

1. `docs/ui.md` — new UI subsystem documentation (~80-100 lines)
2. `docs/llm-workflow.md` — expanded with 3 new sections
3. `.github/instructions/agentic-toolkit-governance.instructions.md` — 2 new required checks
4. `.github/instructions/python-documentation-convention.instructions.md` — minor hook reference

## Checkpoint Summary Format

Report:
- Files created/modified with line counts.
- New sections added to each file.
- Governance test results.
- Confirm `docs/ui.md` covers all 7 dashboard mixins and 6 physics thread mixins.
