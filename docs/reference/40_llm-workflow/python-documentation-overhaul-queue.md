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
13. [6-scripts-and-entrypoints] run/architecture/export_obsidian_module_map.py
14. [1-config-and-constants] src/robot_grasp/__init__.py
15. [1-config-and-constants] src/robot_grasp/config/paths.py
16. [1-config-and-constants] src/robot_grasp/config/scenarios/models.py
17. [6-scripts-and-entrypoints] src/robot_grasp/robotics/__init__.py
18. [3-runtime-control-and-simulator] src/robot_grasp/robotics/control/defaults.py
19. [2-core-models-and-utils] src/robot_grasp/robotics/sensing/__init__.py
20. [2-core-models-and-utils] src/robot_grasp/robotics/sensing/defaults.py
21. [2-core-models-and-utils] src/robot_grasp/ui/dashboard/helpers/__init__.py
22. [2-core-models-and-utils] src/robot_grasp/ui/dashboard/helpers/bounds.py
23. [2-core-models-and-utils] src/robot_grasp/ui/dashboard/helpers/layout_geometry.py
24. [2-core-models-and-utils] src/robot_grasp/ui/dashboard/helpers/mapping.py
25. [2-core-models-and-utils] src/robot_grasp/ui/dashboard/helpers/normalization.py
26. [5-ui-runtime-and-dashboard] src/robot_grasp/ui/dashboard/interaction/camera.py
27. [5-ui-runtime-and-dashboard] src/robot_grasp/ui/runtime/__init__.py
28. [3-runtime-control-and-simulator] src/robot_grasp/ui/runtime/shared/camera.py
29. [7-tests] src/tests/test_python_documentation_convention_contract.py
30. [1-config-and-constants] src/robot_grasp/config/__init__.py
31. [1-config-and-constants] src/robot_grasp/config/runtime_logging.py
32. [1-config-and-constants] src/robot_grasp/config/xml/parser.py
33. [2-core-models-and-utils] src/robot_grasp/robotics/sensing/models.py
34. [2-core-models-and-utils] src/robot_grasp/robotics/sensing/tip_xml_library.py
35. [2-core-models-and-utils] src/robot_grasp/robotics/sensing/utils.py
36. [3-runtime-control-and-simulator] src/robot_grasp/ui/runtime/shared/defaults.py
37. [2-core-models-and-utils] src/robot_grasp/ui/dashboard/helpers/persistence_payloads.py
38. [6-scripts-and-entrypoints] run/model_validation/train_a2_surrogate.py
39. [1-config-and-constants] src/robot_grasp/config/xml/controls.py
40. [3-runtime-control-and-simulator] src/robot_grasp/robotics/control/inference/topology.py
41. [3-runtime-control-and-simulator] src/robot_grasp/robotics/robots/profiles.py
42. [2-core-models-and-utils] src/robot_grasp/robotics/sensing/factory.py
43. [7-tests] src/tests/test_sensor_channel_bounds.py
44. [1-config-and-constants] src/robot_grasp/config/xml/tip_injection.py
45. [2-core-models-and-utils] src/robot_grasp/optimization/variables/registry.py
46. [5-ui-runtime-and-dashboard] src/robot_grasp/ui/dashboard/analysis/plotting.py
47. [3-runtime-control-and-simulator] src/robot_grasp/ui/runtime/physics/mixins/loop.py
48. [3-runtime-control-and-simulator] src/robot_grasp/ui/runtime/physics/mixins/sensor.py
49. [3-runtime-control-and-simulator] src/robot_grasp/ui/runtime/shared/state.py
50. [5-ui-runtime-and-dashboard] src/robot_grasp/ui/dashboard/analysis/persistence.py
51. [7-tests] src/tests/test_dashboard_helpers.py
52. [3-runtime-control-and-simulator] src/robot_grasp/ui/runtime/physics/mixins/actuation.py
53. [1-config-and-constants] src/robot_grasp/config/scenarios/catalog.py
54. [3-runtime-control-and-simulator] src/robot_grasp/robotics/robots/control_plugins.py
55. [2-core-models-and-utils] src/robot_grasp/robotics/sensing/presets.py
56. [7-tests] src/tests/test_robot_profile_defaults.py
57. [3-runtime-control-and-simulator] src/robot_grasp/simulator/pinch_task.py
58. [7-tests] src/tests/test_sensor_physics_models.py
59. [1-config-and-constants] src/robot_grasp/config/xml/builder.py
60. [4-optimization-pipeline] src/robot_grasp/optimization/core/evolution.py
61. [2-core-models-and-utils] src/robot_grasp/optimization/variables/__init__.py
62. [7-tests] src/tests/test_dashboard_debug_panel.py
63. [7-tests] src/tests/test_optimization_evolution_moving_average.py
64. [7-tests] src/tests/test_scenario_force_target_sync.py
65. [3-runtime-control-and-simulator] src/robot_grasp/ui/runtime/shared/__init__.py
66. [1-config-and-constants] src/robot_grasp/config/scenarios/runtime.py
67. [3-runtime-control-and-simulator] src/robot_grasp/robotics/robots/__init__.py
68. [3-runtime-control-and-simulator] src/robot_grasp/ui/runtime/physics/mixins/bootstrap.py
69. [7-tests] src/tests/test_robot_control_plugins.py
70. [3-runtime-control-and-simulator] src/robot_grasp/ui/runtime/physics/sensor_config.py
71. [7-tests] src/tests/test_sensor_presets.py
72. [3-runtime-control-and-simulator] src/robot_grasp/simulator/__init__.py
73. [7-tests] src/tests/test_pinch_task_xml_paths.py
74. [1-config-and-constants] src/robot_grasp/config/xml/__init__.py
75. [7-tests] src/tests/test_xml_builder.py
76. [4-optimization-pipeline] src/robot_grasp/optimization/core/__init__.py
77. [7-tests] src/tests/test_shared_state_controller_io.py
78. [1-config-and-constants] src/robot_grasp/config/scenarios/__init__.py
79. [7-tests] src/tests/test_scenario_registry.py
80. [7-tests] src/tests/test_sensor_global_toggles.py
81. [5-ui-runtime-and-dashboard] src/robot_grasp/ui/dashboard/interaction/layout.py
82. [5-ui-runtime-and-dashboard] src/robot_grasp/ui/dashboard/analysis/optimization.py
83. [5-ui-runtime-and-dashboard] src/robot_grasp/ui/dashboard/interaction/runtime.py
84. [3-runtime-control-and-simulator] src/robot_grasp/ui/runtime/physics/mixins/env.py
85. [7-tests] src/tests/test_sensor_sign_inference.py
86. [7-tests] src/tests/test_optimization_evolution_plot_data.py
87. [7-tests] src/tests/test_optimization_family_selector.py
88. [7-tests] src/tests/test_optimization_fitness_components.py
89. [7-tests] src/tests/test_optimization_scale_normalization.py
90. [7-tests] src/tests/test_optimization_scenario_sampling.py
91. [7-tests] src/tests/test_runtime_sample_queue.py
92. [7-tests] src/tests/test_ui_previous_run_time_alignment.py
93. [6-scripts-and-entrypoints] run/architecture/profile_mpc_rate_horizon_speed.py
94. [6-scripts-and-entrypoints] run/architecture/profile_runtime_pipeline.py
95. [6-scripts-and-entrypoints] run/architecture/profile_runtime_ui_coupling.py
96. [6-scripts-and-entrypoints] run/optimization/run_headless_optimization.py
97. [6-scripts-and-entrypoints] run/testing_ui/run_ui.py
98. [4-optimization-pipeline] src/robot_grasp/optimization/__init__.py
99. [4-optimization-pipeline] src/robot_grasp/optimization/headless_runner.py
100. [3-runtime-control-and-simulator] src/robot_grasp/robotics/control/__init__.py
101. [3-runtime-control-and-simulator] src/robot_grasp/robotics/control/force_intent.py
102. [3-runtime-control-and-simulator] src/robot_grasp/robotics/control/inference/__init__.py
103. [3-runtime-control-and-simulator] src/robot_grasp/robotics/control/inference/actuator_limits.py
104. [3-runtime-control-and-simulator] src/robot_grasp/robotics/control/mpc.py
105. [3-runtime-control-and-simulator] src/robot_grasp/robotics/control/pid.py
106. [5-ui-runtime-and-dashboard] src/robot_grasp/ui/__init__.py
107. [5-ui-runtime-and-dashboard] src/robot_grasp/ui/dashboard/__init__.py
108. [5-ui-runtime-and-dashboard] src/robot_grasp/ui/dashboard/manager.py
109. [5-ui-runtime-and-dashboard] src/robot_grasp/ui/dashboard/interaction/__init__.py
110. [5-ui-runtime-and-dashboard] src/robot_grasp/ui/dashboard/interaction/controls.py
111. [5-ui-runtime-and-dashboard] src/robot_grasp/ui/runtime/app.py
112. [3-runtime-control-and-simulator] src/robot_grasp/ui/runtime/physics/__init__.py
113. [3-runtime-control-and-simulator] src/robot_grasp/ui/runtime/physics/mixins/__init__.py
114. [3-runtime-control-and-simulator] src/robot_grasp/ui/runtime/physics/mixins/control_lifecycle.py
115. [3-runtime-control-and-simulator] src/robot_grasp/ui/runtime/physics/thread.py
116. [7-tests] src/tests/test_controller_lifecycle_mpc_horizon_refresh.py
117. [7-tests] src/tests/test_dashboard_mixin_characterization.py
118. [7-tests] src/tests/test_defaults_modules.py
119. [7-tests] src/tests/test_mpc_controller.py
120. [7-tests] src/tests/test_optimization_runtime_speed_scale.py
121. [7-tests] src/tests/test_physics_thread_gripper_mapping.py
122. [7-tests] src/tests/test_pid_controller.py
123. [7-tests] src/tests/test_ui_previous_run_pin.py
124. [7-tests] src/tests/test_ui_sensor_override_updates.py
125. [6-scripts-and-entrypoints] .github/hooks/scripts/post_tool_markdown_governance_gate.py
126. [7-tests] src/tests/test_agentic_markdown_governance_contract.py
127. [6-scripts-and-entrypoints] .github/hooks/scripts/post_tool_agentic_asset_integrity_gate.py
128. [5-ui-runtime-and-dashboard] src/robot_grasp/ui/dashboard/analysis/__init__.py
129. [7-tests] src/tests/test_hook_markdown_and_agentic_integrity_gates.py
130. [7-tests] src/tests/test_hook_python_doc_gate.py
131. [7-tests] src/tests/test_hook_pipeline_contract.py
132. [4-optimization-pipeline] src/robot_grasp/optimization/fitness_accumulator.py
133. [7-tests] src/tests/test_contact_prefilter_fast_obs.py
134. [7-tests] src/tests/test_force_intent_policy.py
135. [7-tests] src/tests/test_optimization_event_driven_eval.py
136. [7-tests] src/tests/test_optimization_parallel_worker_runtime.py
137. [6-scripts-and-entrypoints] run/architecture/profile_parallel_optimization.py
