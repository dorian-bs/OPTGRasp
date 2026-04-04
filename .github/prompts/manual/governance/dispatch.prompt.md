---
type: prompt
status: active
updated: 2026-04-04
version: 1.0
tags: [prompt, governance, routing, dispatch, simplified]
name: "Dispatch Agent"
description: "Route a task to the best AOPT-stack agent and emit focused validation commands based on touched paths and risk signals."
argument-hint: "Task text, optional file paths, and expected depth."
agent: "AOPT"
campaign: "governance"
phase: "dispatch"
---

Route an OPT development task to the best specialist agent and produce the exact test route.

Input:

{{input}}

Execution requirements:

1. Extract explicit file paths from input when available.
2. If paths are missing, infer likely subsystem from keywords and known module names.
3. Score each specialist agent using path-prefix and keyword evidence:
   - `Control`
   - `Runtime`
   - `Sensor`
   - `UI`
   - `Optimization`
   - `AOPT`
4. Choose one primary agent. If scope spans multiple high-risk surfaces, emit an ordered split plan with secondary specialists.
5. Emit focused validation commands aligned to detected surfaces:
   - Control: `python -m pytest src/tests/test_mpc_controller.py src/tests/test_pid_controller.py src/tests/test_controller_lifecycle_mpc_horizon_refresh.py -q`
   - Runtime: `python -m pytest src/tests/test_controller_lifecycle_mpc_horizon_refresh.py src/tests/test_runtime_sample_queue.py src/tests/test_physics_thread_gripper_mapping.py -q`
   - UI/shared-state: `python -m pytest src/tests/test_shared_state_controller_io.py src/tests/test_dashboard_helpers.py src/tests/test_dashboard_mixin_characterization.py -q`
   - Sensor/modeling: `python -m pytest src/tests/test_sensor_presets.py src/tests/test_sensor_physics_models.py src/tests/test_sensor_channel_bounds.py src/tests/test_sensor_sign_inference.py src/tests/test_pinch_task_xml_paths.py -q`
   - Optimization/validation: `python -m pytest src/tests/test_optimization_runtime_speed_scale.py src/tests/test_optimization_scale_normalization.py src/tests/test_optimization_fitness_components.py src/tests/test_optimization_scenario_sampling.py src/tests/test_optimization_evolution_plot_data.py -q`
   - Governance/indexing: `python -m pytest src/tests/test_agentic_markdown_governance_contract.py src/tests/test_hook_markdown_and_agentic_integrity_gates.py -q`
6. Surface realism/determinism blockers when task intent appears to weaken bounded outputs, fallback clarity, or thread safety.

Output format:

1. Primary agent recommendation.
2. Confidence score (0.00-1.00) and evidence.
3. Optional split execution order for secondary specialists.
4. Focused validation commands.
5. Risk blockers and assumptions.
