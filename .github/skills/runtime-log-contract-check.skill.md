---
type: skill
status: active
updated: 2026-04-07
version: 1.0
tags: [skill, logging, runtime, observability]
name: "Runtime Log Contract Check"
description: "Audit runtime-critical changes for structured logging contract compliance and explicit event semantics."
inputs: [changed_runtime_paths]
outputs: [logging_findings, required_events]
trigger-patterns: ["runtime", "physics thread", "control loop", "observability"]
---

Verify runtime observability is machine-readable and deterministic.

## Steps

1. Confirm logging bootstrap uses `robot_grasp.config.runtime_logging.configure_runtime_logging`.
2. Confirm runtime-critical paths emit structured events via `robot_grasp.config.runtime_logging.log_event`.
3. Flag print-style diagnostics in control, sensing, physics-thread, and headless optimization paths.
4. Ensure event keys are stable and payload fields are explicit.
5. Report missing event instrumentation as blocking for runtime-critical changes.

## Example

Input:
- changed_runtime_paths: ["src/robot_grasp/ui/runtime/physics/mixins/loop.py"]

Output:
- logging_findings:
  - OK: uses log_event() for step timing
  - WARN: missing event for controller cadence skip
- required_events: ["control_cadence_skip"]
