---
type: skill
status: active
updated: 2026-04-09
version: 1.0
tags: [skill, debugging, root-cause, methodology]
name: "Systematic Debugging"
description: "Four-phase root-cause analysis: investigate, pattern analysis, hypothesis testing, implementation."
inputs: [symptom_description, affected_paths]
outputs: [root_cause_analysis, fix_plan, verification_commands]
trigger-patterns: ["debug", "root cause", "failing test", "regression", "broken", "crash"]
---

Structured root-cause methodology — no trial-and-error fixes.

## Phases

1. **Investigate** — reproduce the symptom. Read `docs/reference/troubleshooting.md`
   for known failure modes. Instrument suspect paths with `log_event()` (never `print()`).
2. **Pattern analysis** — find similar past failures in troubleshooting docs.
   Identify common factors (timing, state shape, input domain).
3. **Hypothesis testing** — form exactly one hypothesis. Write a minimal reproducer
   test. Predict the outcome before running. If prediction fails, return to phase 2.
4. **Implementation** — fix the root cause, not the symptom. Invoke
   `focused-validation-router` for regression tests. Confirm the reproducer now passes.

## Rules

- Always use `log_event()` from `robot_grasp.config.runtime_logging` for diagnostics.
- Change one variable at a time — never modify multiple suspects simultaneously.
- A fix requires a failing-then-passing test as proof.
- If three fix attempts fail, question the architecture and discuss with the user.

## Example

Input:
- symptom: "MPC controller returns stale solution after horizon change"
- affected_paths: ["src/robot_grasp/robotics/control/mpc.py"]

Output:
- root_cause: "Warm-start cache not invalidated on horizon parameter change"
- confidence: high
- verification: ["python -m pytest src/tests/test_mpc_controller.py ... -q"]

## Output Contract

Return: root_cause (str), confidence (low | medium | high), fix_plan (str),
verification_commands (list from `CLAUDE.md > Test Commands`).
