---
type: prompt
status: active
updated: 2026-04-07
tags: [prompt, infrastructure, permissions, commands]
decision: 1A
---

# Prompt 1A — Create `.claude/` Project Infrastructure

## Prompt Text

You are executing agentic optimization batch 1A.

Objective:
- Create Claude Code project-level configuration with permission boundaries.
- Create reusable slash commands for validation and task dispatch.

Mandatory context:
- Read `prompt-packs/agentic-optimization-2026-04-07/shared-context.md` first.
- Read `CLAUDE.md` fully (for test commands to embed in slash commands).
- Read `.github/prompts/dispatch.prompt.md` (for routing logic to replicate).

Primary scope:
- `.claude/settings.json` (CREATE)
- `.claude/commands/validate.md` (CREATE)
- `.claude/commands/dispatch.md` (CREATE)

## Problem Analysis

No `.claude/` directory exists. This means:
- No project-level permission allow/deny lists — every `pytest` run triggers a permission prompt.
- No slash commands — agents must construct test commands from memory or read CLAUDE.md.
- No deny-list for destructive operations at the settings level.

## Implementation Plan

### Step 1: Create `.claude/settings.json`

```json
{
  "permissions": {
    "allow": [
      "Bash(python -m pytest*)",
      "Bash(python -c*)",
      "Bash(git status*)",
      "Bash(git diff*)",
      "Bash(git log*)",
      "Bash(ls *)",
      "Bash(wc *)"
    ],
    "deny": [
      "Bash(rm -rf *)",
      "Bash(git push --force*)",
      "Bash(git push -f*)",
      "Bash(git reset --hard*)",
      "Bash(git clean -fd*)",
      "Bash(git checkout -- .)",
      "Bash(git branch -D *)"
    ]
  }
}
```

### Step 2: Create `.claude/commands/validate.md`

This slash command accepts an optional domain argument and emits the test command.
Content:

```markdown
Run focused validation tests for the OPT project.

Argument: $ARGUMENTS (optional domain: control, ui, sensor, optimization, governance, full)

Instructions:
1. If no argument or "full" is given, run: `python -m pytest src/tests -q`
2. If "control" is given, run: `python -m pytest src/tests/test_mpc_controller.py src/tests/test_pid_controller.py src/tests/test_controller_lifecycle_mpc_horizon_refresh.py src/tests/test_runtime_sample_queue.py -q`
3. If "ui" is given, run: `python -m pytest src/tests/test_shared_state_controller_io.py src/tests/test_dashboard_helpers.py src/tests/test_dashboard_mixin_characterization.py -q`
4. If "sensor" is given, run: `python -m pytest src/tests/test_sensor_presets.py src/tests/test_sensor_physics_models.py src/tests/test_sensor_channel_bounds.py src/tests/test_sensor_sign_inference.py -q`
5. If "optimization" is given, run: `python -m pytest src/tests/test_optimization_runtime_speed_scale.py src/tests/test_optimization_fitness_components.py src/tests/test_optimization_scenario_sampling.py -q`
6. If "governance" is given, run: `python -m pytest src/tests/test_agentic_markdown_governance_contract.py src/tests/test_hook_markdown_and_agentic_integrity_gates.py -q`

Report the test results concisely: total passed, failed, and any failure details.
```

### Step 3: Create `.claude/commands/dispatch.md`

This slash command accepts a task description and routes to the best agent.
Content:

```markdown
Route a development task to the best OPT specialist agent.

Task: $ARGUMENTS

Instructions:
1. Read `CLAUDE.md` for the agent specialization table.
2. Extract file paths from the task description when available.
3. Score each specialist using path-prefix and keyword evidence:
   - Control: `src/robot_grasp/robotics/control/`, keywords: PID, MPC, force, bounds, gains
   - Runtime: `src/robot_grasp/ui/runtime/physics/`, keywords: physics, reset, thread, stepping
   - Sensor: `src/robot_grasp/robotics/sensing/`, keywords: sensor, calibration, realism, fallback
   - UI: `src/robot_grasp/ui/dashboard/`, `src/robot_grasp/ui/runtime/shared/`, keywords: dashboard, SharedState, persistence, DPG
   - Optimization: `src/robot_grasp/optimization/`, keywords: evolution, CMA-ES, fitness, headless
   - AOPT: default when scope spans multiple domains or is unclear
4. Recommend the primary agent with confidence score.
5. If scope spans multiple high-risk surfaces, suggest an ordered split plan.
6. Emit the focused validation commands from `CLAUDE.md > Test Commands` for the detected domain.
7. Flag any realism/determinism risks.
```

## Validation

```bash
# Verify files exist and settings.json is valid JSON
python -c "import json; json.load(open('.claude/settings.json')); print('settings.json valid')"
ls -la .claude/commands/validate.md .claude/commands/dispatch.md
```

## Deliverables

1. `.claude/settings.json` — project permissions (allow/deny)
2. `.claude/commands/validate.md` — validation slash command
3. `.claude/commands/dispatch.md` — dispatch slash command

## Checkpoint Summary Format

Report:
- Files created with line counts.
- Confirm JSON validity of settings.json.
- Confirm slash commands contain all 6 domain test command mappings.
