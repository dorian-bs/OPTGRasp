---
type: prompt
status: active
updated: 2026-04-07
tags: [prompt, prompts, skills, stale-paths, examples, routing]
decision: 2B
---

# Prompt 2B — Fix Prompts and Skills

## Prompt Text

You are executing agentic optimization batch 2B.

Objective:
- Fix stale source paths in the review prompt.
- Replace inline test commands in the dispatch prompt with CLAUDE.md references.
- Add sensor + optimization routing to focused-validation-router skill.
- Add concrete input/output examples to all 4 skills.

Mandatory context:
- Read `prompt-packs/agentic-optimization-2026-04-07/shared-context.md` first.
- Read `CLAUDE.md` fully (for canonical test commands).
- Read `.github/prompts/dispatch.prompt.md` fully.
- Read `.github/prompts/review.prompt.md` fully.
- Read all 4 skill files fully:
  - `.github/skills/focused-validation-router.skill.md`
  - `.github/skills/intent-guardrail-resolver.skill.md`
  - `.github/skills/runtime-log-contract-check.skill.md`
  - `.github/skills/sim-realism-risk-triage.skill.md`

Primary scope (all MODIFY):
- `.github/prompts/dispatch.prompt.md`
- `.github/prompts/review.prompt.md`
- `.github/skills/focused-validation-router.skill.md`
- `.github/skills/intent-guardrail-resolver.skill.md`
- `.github/skills/runtime-log-contract-check.skill.md`
- `.github/skills/sim-realism-risk-triage.skill.md`

## Problem Analysis

### Stale paths in review.prompt.md
The domain reference table uses flat `src/*.py` paths that don't exist:
- `src/shared_state.py` (real: `src/robot_grasp/ui/runtime/shared/state.py`)
- `src/physics_thread.py` (real: `src/robot_grasp/ui/runtime/physics/thread.py`)
- `src/ui_manager.py` (real: `src/robot_grasp/ui/dashboard/manager.py`)
- `src/mpc_controller.py` (real: `src/robot_grasp/robotics/control/mpc.py`)
- `src/pid_controller.py` (real: `src/robot_grasp/robotics/control/pid.py`)
- `src/force_intent_policy.py` (real: `src/robot_grasp/robotics/control/force_intent.py`)
- `src/sensor_*.py` (real: `src/robot_grasp/robotics/sensing/models.py` etc.)
- `src/optimization_*.py` (real: `src/robot_grasp/optimization/core/evolution.py` etc.)
- `src/dashboard_*.py` (real: `src/robot_grasp/ui/dashboard/interaction/controls.py` etc.)

### Test command duplication in dispatch.prompt.md
The dispatch prompt inlines 6 test command blocks (lines 30-35 approximately)
that are identical to CLAUDE.md. This is the 4th duplicate surface.

### Missing routing in focused-validation-router
Only 4 routing rules exist (control, ui, xml, agentic). Sensor and optimization
edits fall through to no focused routing.

### No examples in skills
All 4 skills describe procedures but provide no concrete input/output examples.
This makes agent invocation unreliable.

## Implementation Plan

### Step 1: Fix review.prompt.md domain reference table

Replace the entire domain reference table with correct paths:

```markdown
| Domain | Docs to load | Key source modules | Validation commands |
|---|---|---|---|
| `architecture` | `docs/architecture.md` | `src/robot_grasp/ui/runtime/shared/state.py`, `src/robot_grasp/ui/runtime/physics/thread.py`, `src/robot_grasp/ui/dashboard/manager.py` | Full suite from `CLAUDE.md > Test Commands` |
| `codebase-quality` | `docs/architecture.md`, `docs/testing.md` | All `src/robot_grasp/` modules | Full suite from `CLAUDE.md > Test Commands` |
| `control-runtime-safety` | `docs/control.md`, `docs/architecture.md` | `src/robot_grasp/robotics/control/mpc.py`, `src/robot_grasp/robotics/control/pid.py`, `src/robot_grasp/robotics/control/force_intent.py`, `src/robot_grasp/ui/runtime/physics/thread.py` | Control/runtime from `CLAUDE.md > Test Commands` |
| `sensor-realism` | `docs/sensing.md`, `docs/n1-equations.md` | `src/robot_grasp/robotics/sensing/models.py`, `src/robot_grasp/robotics/sensing/factory.py`, `src/robot_grasp/robotics/sensing/presets.py` | Sensor from `CLAUDE.md > Test Commands` |
| `ui-shared-state` | `docs/architecture.md` | `src/robot_grasp/ui/runtime/shared/state.py`, `src/robot_grasp/ui/dashboard/manager.py`, `src/robot_grasp/ui/dashboard/interaction/controls.py` | UI/SharedState from `CLAUDE.md > Test Commands` |
| `optimization-validation` | `docs/optimization.md` | `src/robot_grasp/optimization/core/evolution.py`, `src/robot_grasp/optimization/headless_runner.py` | Optimization from `CLAUDE.md > Test Commands` |
| `runtime-performance` | `docs/architecture.md`, `docs/optimization.md` | `src/robot_grasp/ui/runtime/physics/thread.py`, `run/architecture/profilers/profile_parallel_optimization.py` | Control/runtime from `CLAUDE.md > Test Commands` |
```

### Step 2: Deduplicate dispatch.prompt.md test commands

Replace step 5 in the execution requirements (the 6 inline test command blocks)
with:

```markdown
5. Emit focused validation commands from `CLAUDE.md > Test Commands (Canonical Source)` for the detected surfaces. Map domains as follows:
   - Control → Control/runtime commands
   - Runtime → Control/runtime commands
   - UI/shared-state → UI/SharedState commands
   - Sensor/modeling → Sensor commands
   - Optimization/validation → Optimization commands
   - Governance/indexing → Governance commands
```

### Step 3: Expand focused-validation-router with sensor + optimization routing

Add after rule 4:

```markdown
5. Sensor/sensing edits (`src/robot_grasp/robotics/sensing/`):
   - Run sensor tests from `CLAUDE.md > Test Commands (Canonical Source)`.
6. Optimization/evolution edits (`src/robot_grasp/optimization/`):
   - Run optimization tests from `CLAUDE.md > Test Commands (Canonical Source)`.
```

### Step 4: Add examples to all 4 skills

**focused-validation-router.skill.md** — add after routing rules:
```markdown
## Example

Input:
- touched_paths: ["src/robot_grasp/robotics/control/pid.py"]
- change_type: "bug fix"

Output:
- commands: ["python -m pytest src/tests/test_mpc_controller.py src/tests/test_pid_controller.py src/tests/test_controller_lifecycle_mpc_horizon_refresh.py src/tests/test_runtime_sample_queue.py -q"]
- rationale: ["PID controller change requires full control regression suite"]
```

**intent-guardrail-resolver.skill.md** — add after steps:
```markdown
## Example

Input:
- task_goal: "Add hysteresis to N1 sensor model"
- touched_paths: ["src/robot_grasp/robotics/sensing/models.py"]

Output:
- touched_module_map:
  - path: sensing/models.py
  - realism_impact: HIGH
  - change_risk: HIGH
  - guardrails: [saturation bounds, fallback-to-ideal, sign convention]
  - collaborators: [sensing/defaults.py, sensing/factory.py, ui/runtime/physics/mixins/sensor.py]
```

**runtime-log-contract-check.skill.md** — add after steps:
```markdown
## Example

Input:
- changed_runtime_paths: ["src/robot_grasp/ui/runtime/physics/mixins/loop.py"]

Output:
- logging_findings:
  - OK: uses log_event() for step timing
  - WARN: missing event for controller cadence skip
- required_events: ["control_cadence_skip"]
```

**sim-realism-risk-triage.skill.md** — add after decision contract:
```markdown
## Example

Input:
- proposed_behavior_changes: ["Reduce sensor sampling rate from 1kHz to 500Hz for speed"]

Output:
- risk_matrix: [{finding: "Sensor sampling rate reduction", severity: CRITICAL, category: realism}]
- blockers: ["Halving sensor rate degrades sim-to-real transfer fidelity"]
- required_tests: ["python -m pytest src/tests/test_sensor_physics_models.py -q"]
```

### Step 5: Update frontmatter

Set `updated: 2026-04-07` on all 6 modified files.

## Validation

```bash
python -m pytest src/tests/test_agentic_markdown_governance_contract.py -q

# Verify no stale flat paths remain in review prompt
python -c "
text = open('.github/prompts/review.prompt.md').read()
stale = ['src/shared_state.py', 'src/physics_thread.py', 'src/ui_manager.py',
         'src/mpc_controller.py', 'src/pid_controller.py', 'src/force_intent_policy.py']
for s in stale:
    assert s not in text, f'Stale path still present: {s}'
print('No stale paths found in review prompt')
"

# Verify skills have examples
python -c "
from pathlib import Path
for f in sorted(Path('.github/skills').glob('*.skill.md')):
    text = f.read_text()
    assert '## Example' in text, f'{f.name}: missing Example section'
    print(f'{f.name}: Example section present')
"
```

## Deliverables

1. `.github/prompts/review.prompt.md` — stale paths fixed
2. `.github/prompts/dispatch.prompt.md` — test commands deduplicated
3. `.github/skills/focused-validation-router.skill.md` — sensor + optimization routing + example
4. `.github/skills/intent-guardrail-resolver.skill.md` — example added
5. `.github/skills/runtime-log-contract-check.skill.md` — example added
6. `.github/skills/sim-realism-risk-triage.skill.md` — example added

## Checkpoint Summary Format

Report:
- Files modified with line counts (before/after).
- Stale paths replaced (count).
- Test commands deduplicated (confirm dispatch no longer inlines pytest commands).
- Governance test results.
