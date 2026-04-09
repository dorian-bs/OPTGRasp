---
type: skill
status: active
updated: 2026-04-09
version: 1.0
tags: [skill, verification, completion, quality-gate]
name: "Verification Gate"
description: "Block completion claims without fresh, passing test evidence."
inputs: [touched_paths, change_summary]
outputs: [verification_evidence, pass_fail_verdict]
trigger-patterns: ["done", "complete", "finished", "ready for review", "ship it"]
---

Block completion claims without fresh test evidence.

## Gate Protocol

1. **Identify** all files touched during the current task.
2. **Route** touched paths through `focused-validation-router` to get test commands.
3. **Run** every returned command and capture full output.
4. **Read** results — every command must report zero failures.
5. **Emit** an evidence block: commands run, pass counts, wall time, verdict.

## Rejection Criteria

- Results older than the most recent edit (stale evidence).
- Partial run — some routed commands were skipped.
- New code paths with no covering test.
- Hedging language ("should work", "probably fine") without evidence.

## Example

Input:
- touched_paths: ["src/robot_grasp/robotics/control/pid.py"]
- change_summary: "Fix integral windup in PID controller"

Output:
- commands: ["python -m pytest src/tests/test_pid_controller.py ... -q"]
- passed: 42, failed: 0, wall_time: "3.1s"
- verdict: PASS

## Output Contract

Return a machine-readable evidence block: commands (list), pass_count (int),
fail_count (int), wall_time (str), verdict (PASS | FAIL). Include one-line
rationale per command from `focused-validation-router`.
