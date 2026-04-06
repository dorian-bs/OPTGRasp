---
type: log
status: active
updated: 2026-04-04
tags: [python, documentation, queue, workflow]
---

# Python Documentation Queue

Status: completed (non-archived scope)
Generated: 2026-04-04
Source: import-graph topological order with deterministic cycle fallback
Completion: 2026-04-04
Scope note: Archived code under data/zarchival is excluded per user request.
Progress: 121/121 non-archived Python files updated to the canonical convention.

## Ordering Method

1. Parse internal imports for every Python file in the repository.
2. Compute dependency-first topological rank (dependencies before dependents).
3. Append cycle members in deterministic lexical order when SCCs prevent full topological ordering.
4. Annotate each file with overhaul phase labels for batching and review windows.

- Total files: 131
- Cycle fallback members: 32

## Phase Counts

- 1-config-and-constants: 13 files
- 2-core-models-and-utils: 15 files
- 3-runtime-control-and-simulator: 27 files
- 4-optimization-pipeline: 4 files
- 5-ui-runtime-and-dashboard: 14 files
- 6-scripts-and-entrypoints: 22 files
- 7-tests: 36 files

## Canonical One-by-One Processing Queue

1. [6-scripts-and-entrypoints] .github/hooks/scripts/post_tool_python_doc_gate.py
2. [6-scripts-and-entrypoints] data/zarchival/experiments/llm_test_files/plot_mpc.py
3. [6-scripts-and-entrypoints] data/zarchival/experiments/llm_test_files/scratch.py
4. [6-scripts-and-entrypoints] data/zarchival/experiments/llm_test_files/test_mpc_run.py
5. [6-scripts-and-entrypoints] data/zarchival/experiments/llm_test_files/test_pid_run.py
6. [6-scripts-and-entrypoints] data/zarchival/experiments/mujotest.py
7. [6-scripts-and-entrypoints] data/zarchival/experiments/optimize.py
8. [6-scripts-and-entrypoints] data/zarchival/experiments/optimize_pid.py
9. [6-scripts-and-entrypoints] data/zarchival/experiments/pincer_test.py
10. [6-scripts-and-entrypoints] data/zarchival/experiments/visualize.py
11. [6-scripts-and-entrypoints] data/zarchival/src/sensor_data_extract.py
12. [6-scripts-and-entrypoints] run/architecture/analyze_codebase_graph.py
13. [6-scripts-and-entrypoints] run/architecture/diagnose_timescale_cpu.py
14. [6-scripts-and-entrypoints] run/architecture/export_obsidian_module_map.py
15. [6-scripts-and-entrypoints] run/architecture/generate_flamegraph_report.py
16. [6-scripts-and-entrypoints] run/architecture/profile_unified.py
17. [1-config-and-constants] src/robot_grasp/__init__.py
18. [1-config-and-constants] src/robot_grasp/config/paths.py
19. [1-config-and-constants] src/robot_grasp/config/scenarios/models.py
20. [6-scripts-and-entrypoints] src/robot_grasp/robotics/__init__.py
21. [3-runtime-control-and-simulator] src/robot_grasp/robotics/control/defaults.py
22. [2-core-models-and-utils] src/robot_grasp/robotics/sensing/__init__.py
23. [2-core-models-and-utils] src/robot_grasp/robotics/sensing/defaults.py
24. [2-core-models-and-utils] src/robot_grasp/ui/dashboard/helpers/__init__.py
25. [2-core-models-and-utils] src/robot_grasp/ui/dashboard/helpers/bounds.py
26. [2-core-models-and-utils] src/robot_grasp/ui/dashboard/helpers/layout_geometry.py
27. [2-core-models-and-utils] src/robot_grasp/ui/dashboard/helpers/mapping.py
28. [2-core-models-and-utils] src/robot_grasp/ui/dashboard/helpers/normalization.py
29. [5-ui-runtime-and-dashboard] src/robot_grasp/ui/dashboard/interaction/camera.py
30. [5-ui-runtime-and-dashboard] src/robot_grasp/ui/runtime/__init__.py
31. [3-runtime-control-and-simulator] src/robot_grasp/ui/runtime/shared/camera.py
32. [7-tests] src/tests/test_python_documentation_convention_contract.py
33. [1-config-and-constants] src/robot_grasp/config/__init__.py
34. [1-config-and-constants] src/robot_grasp/config/runtime_logging.py
35. [1-config-and-constants] src/robot_grasp/config/xml/parser.py
36. [2-core-models-and-utils] src/robot_grasp/robotics/sensing/models.py
37. [2-core-models-and-utils] src/robot_grasp/robotics/sensing/tip_xml_library.py
38. [2-core-models-and-utils] src/robot_grasp/robotics/sensing/utils.py
39. [3-runtime-control-and-simulator] src/robot_grasp/ui/runtime/shared/defaults.py
40. [2-core-models-and-utils] src/robot_grasp/ui/dashboard/helpers/persistence_payloads.py
41. [6-scripts-and-entrypoints] run/model_validation/train_a2_surrogate.py
42. [1-config-and-constants] src/robot_grasp/config/xml/controls.py
43. [3-runtime-control-and-simulator] src/robot_grasp/robotics/control/inference/topology.py
44. [3-runtime-control-and-simulator] src/robot_grasp/robotics/robots/profiles.py
45. [2-core-models-and-utils] src/robot_grasp/robotics/sensing/factory.py
46. [7-tests] src/tests/test_sensor_channel_bounds.py
47. [1-config-and-constants] src/robot_grasp/config/xml/tip_injection.py
48. [2-core-models-and-utils] src/robot_grasp/optimization/variables/registry.py
49. [5-ui-runtime-and-dashboard] src/robot_grasp/ui/dashboard/analysis/plotting.py
50. [3-runtime-control-and-simulator] src/robot_grasp/ui/runtime/physics/mixins/loop.py
51. [3-runtime-control-and-simulator] src/robot_grasp/ui/runtime/physics/mixins/sensor.py
52. [3-runtime-control-and-simulator] src/robot_grasp/ui/runtime/shared/state.py
53. [5-ui-runtime-and-dashboard] src/robot_grasp/ui/dashboard/analysis/persistence.py
54. [7-tests] src/tests/test_dashboard_helpers.py
55. [3-runtime-control-and-simulator] src/robot_grasp/ui/runtime/physics/mixins/actuation.py
56. [1-config-and-constants] src/robot_grasp/config/scenarios/catalog.py
57. [3-runtime-control-and-simulator] src/robot_grasp/robotics/robots/control_plugins.py
58. [2-core-models-and-utils] src/robot_grasp/robotics/sensing/presets.py
59. [7-tests] src/tests/test_robot_profile_defaults.py
60. [3-runtime-control-and-simulator] src/robot_grasp/simulator/pinch_task.py
61. [7-tests] src/tests/test_sensor_physics_models.py
62. [1-config-and-constants] src/robot_grasp/config/xml/builder.py
63. [4-optimization-pipeline] src/robot_grasp/optimization/core/evolution.py
64. [2-core-models-and-utils] src/robot_grasp/optimization/variables/__init__.py
65. [7-tests] src/tests/test_dashboard_debug_panel.py
66. [7-tests] src/tests/test_optimization_evolution_moving_average.py
67. [7-tests] src/tests/test_scenario_force_target_sync.py
68. [3-runtime-control-and-simulator] src/robot_grasp/ui/runtime/shared/__init__.py
69. [1-config-and-constants] src/robot_grasp/config/scenarios/runtime.py
70. [3-runtime-control-and-simulator] src/robot_grasp/robotics/robots/__init__.py
71. [3-runtime-control-and-simulator] src/robot_grasp/ui/runtime/physics/mixins/bootstrap.py
72. [7-tests] src/tests/test_robot_control_plugins.py
73. [3-runtime-control-and-simulator] src/robot_grasp/ui/runtime/physics/sensor_config.py
74. [7-tests] src/tests/test_sensor_presets.py
75. [3-runtime-control-and-simulator] src/robot_grasp/simulator/__init__.py
76. [7-tests] src/tests/test_pinch_task_xml_paths.py
77. [1-config-and-constants] src/robot_grasp/config/xml/__init__.py
78. [7-tests] src/tests/test_xml_builder.py
79. [4-optimization-pipeline] src/robot_grasp/optimization/core/__init__.py
80. [7-tests] src/tests/test_shared_state_controller_io.py
81. [1-config-and-constants] src/robot_grasp/config/scenarios/__init__.py
82. [7-tests] src/tests/test_scenario_registry.py
83. [7-tests] src/tests/test_sensor_global_toggles.py
84. [5-ui-runtime-and-dashboard] src/robot_grasp/ui/dashboard/interaction/layout.py
85. [5-ui-runtime-and-dashboard] src/robot_grasp/ui/dashboard/analysis/optimization.py
86. [5-ui-runtime-and-dashboard] src/robot_grasp/ui/dashboard/interaction/runtime.py
87. [3-runtime-control-and-simulator] src/robot_grasp/ui/runtime/physics/mixins/env.py
88. [7-tests] src/tests/test_sensor_sign_inference.py
89. [7-tests] src/tests/test_optimization_evolution_plot_data.py
90. [7-tests] src/tests/test_optimization_family_selector.py
91. [7-tests] src/tests/test_optimization_fitness_components.py
92. [7-tests] src/tests/test_optimization_scale_normalization.py
93. [7-tests] src/tests/test_optimization_scenario_sampling.py
94. [7-tests] src/tests/test_runtime_sample_queue.py
95. [7-tests] src/tests/test_ui_previous_run_time_alignment.py
96. [6-scripts-and-entrypoints] run/architecture/profile_mpc_rate_horizon_speed.py
97. [6-scripts-and-entrypoints] run/architecture/profile_runtime_pipeline.py
98. [6-scripts-and-entrypoints] run/architecture/profile_runtime_ui_coupling.py
99. [6-scripts-and-entrypoints] run/optimization/run_headless_optimization.py
100. [6-scripts-and-entrypoints] run/testing_ui/run_ui.py
101. [4-optimization-pipeline] src/robot_grasp/optimization/__init__.py
102. [4-optimization-pipeline] src/robot_grasp/optimization/headless_runner.py
103. [3-runtime-control-and-simulator] src/robot_grasp/robotics/control/__init__.py
104. [3-runtime-control-and-simulator] src/robot_grasp/robotics/control/force_intent.py
105. [3-runtime-control-and-simulator] src/robot_grasp/robotics/control/inference/__init__.py
106. [3-runtime-control-and-simulator] src/robot_grasp/robotics/control/inference/actuator_limits.py
107. [3-runtime-control-and-simulator] src/robot_grasp/robotics/control/mpc.py
108. [3-runtime-control-and-simulator] src/robot_grasp/robotics/control/pid.py
109. [5-ui-runtime-and-dashboard] src/robot_grasp/ui/__init__.py
110. [5-ui-runtime-and-dashboard] src/robot_grasp/ui/dashboard/__init__.py
111. [5-ui-runtime-and-dashboard] src/robot_grasp/ui/dashboard/manager.py
112. [5-ui-runtime-and-dashboard] src/robot_grasp/ui/dashboard/interaction/__init__.py
113. [5-ui-runtime-and-dashboard] src/robot_grasp/ui/dashboard/interaction/controls.py
114. [5-ui-runtime-and-dashboard] src/robot_grasp/ui/runtime/app.py
115. [3-runtime-control-and-simulator] src/robot_grasp/ui/runtime/physics/__init__.py
116. [3-runtime-control-and-simulator] src/robot_grasp/ui/runtime/physics/mixins/__init__.py
117. [3-runtime-control-and-simulator] src/robot_grasp/ui/runtime/physics/mixins/control_lifecycle.py
118. [3-runtime-control-and-simulator] src/robot_grasp/ui/runtime/physics/thread.py
119. [7-tests] src/tests/test_controller_lifecycle_mpc_horizon_refresh.py
120. [7-tests] src/tests/test_dashboard_mixin_characterization.py
121. [7-tests] src/tests/test_defaults_modules.py
122. [7-tests] src/tests/test_mpc_controller.py
123. [7-tests] src/tests/test_optimization_runtime_speed_scale.py
124. [7-tests] src/tests/test_physics_thread_gripper_mapping.py
125. [7-tests] src/tests/test_pid_controller.py
126. [7-tests] src/tests/test_ui_previous_run_pin.py
127. [7-tests] src/tests/test_ui_sensor_override_updates.py
128. [6-scripts-and-entrypoints] .github/hooks/scripts/post_tool_markdown_governance_gate.py
129. [7-tests] src/tests/test_agentic_markdown_governance_contract.py
130. [6-scripts-and-entrypoints] .github/hooks/scripts/post_tool_agentic_asset_integrity_gate.py
131. [5-ui-runtime-and-dashboard] src/robot_grasp/ui/dashboard/analysis/__init__.py
132. [7-tests] src/tests/test_hook_markdown_and_agentic_integrity_gates.py
133. [7-tests] src/tests/test_hook_python_doc_gate.py
134. [7-tests] src/tests/test_hook_pipeline_contract.py
135. [4-optimization-pipeline] src/robot_grasp/optimization/fitness_accumulator.py
136. [7-tests] src/tests/test_contact_prefilter_fast_obs.py
137. [7-tests] src/tests/test_force_intent_policy.py
138. [7-tests] src/tests/test_optimization_event_driven_eval.py
139. [7-tests] src/tests/test_optimization_parallel_worker_runtime.py
140. [6-scripts-and-entrypoints] run/architecture/profile_parallel_optimization.py
