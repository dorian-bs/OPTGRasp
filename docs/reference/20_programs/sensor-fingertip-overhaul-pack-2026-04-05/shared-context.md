---
type: reference
status: active
updated: 2026-04-05
tags: [llm, workflow, sensor, fingertip, sensing, context]
---

# Shared Context For Sensor & Fingertip Overhaul Batches

Use this context block in every standalone batch window.

## Mandatory Reads Before Editing

1. AGENTS.md
2. .github/copilot-instructions.md
3. .github/instructions/python-documentation-convention.instructions.md
4. docs/reference/60_code-map/module-intent-registry.json
5. docs/reference/60_code-map/app-development-code-map.md
6. docs/simulator-usage/sensor-modeling.md
7. docs/simulator-usage/paper-summary-hardman-2025.md
8. docs/simulator-usage/test-coverage-map.md

## Mandatory Repo Memory Reads

Read this memory file before editing — it contains the full audit findings with exact line references:

- /memories/repo/sensor_fingertip_deep_audit_2026_04_05.md

## Primary Source Files

### Sensing Models & Factory (core target)
- src/robot_grasp/robotics/sensing/models.py (~470 lines — BaseSensor, IdealSensor, PassiveMechanicalSensor, AnalyticalPneumaticSensor, SurrogateSensor)
- src/robot_grasp/robotics/sensing/factory.py (~330 lines — build_sensor_processor, inference helpers, artifact resolution)
- src/robot_grasp/robotics/sensing/defaults.py (~730 lines — constants, family taxonomy, material profiles, contact impedance calibration)
- src/robot_grasp/robotics/sensing/presets.py (~130 lines — preset construction, auto-override, recommended model)

### Tip XML & Injection
- src/robot_grasp/robotics/sensing/tip_xml_library.py (~690 lines — XML template rendering, parametric geometry, material-to-MuJoCo mapping)
- src/robot_grasp/config/xml/tip_injection.py (~180 lines — XML anchor injection, modeled-tip capability detection)

### Runtime Integration
- src/robot_grasp/simulator/pinch_task.py (sensor sections ~500 lines — contact context, surface projection, force routing, _get_observations)
- src/robot_grasp/ui/runtime/physics/mixins/sensor.py (~700 lines — noise injection, force filter, force observation pipeline, surrogate ratio proxy)
- src/robot_grasp/ui/runtime/physics/sensor_config.py (~170 lines — build active sensor config, triple-layer override chain)
- src/robot_grasp/robotics/sensing/utils.py (~130 lines — observation helpers, torque/tactile channel utilities)

### Tests (read before modifying to avoid regressions)
- src/tests/test_sensor_physics_models.py — factory routing, model behavior, strict mode, inference helpers
- src/tests/test_sensor_presets.py — preset construction, material-to-contact calibration
- src/tests/test_sensor_channel_bounds.py — ideal sensor passthrough
- src/tests/test_sensor_sign_inference.py — torque sign behavior
- src/tests/test_sensor_global_toggles.py — config build family preservation
- src/tests/test_ui_sensor_override_updates.py — UI sync and override behavior
- src/tests/test_optimization_family_selector.py — optimization sensor family selection

## Architecture Summary

### Sensor Signal Flow (Runtime)
```
MuJoCo sensordata
    → pinch_task._get_observations()
        → _build_contact_context()        [contact metrics, surface XY, depth]
        → sensor_processors[name].read()  [model-specific: ideal/P1/N1/A2]
        → obs dict with __sensor_signals__, __contact_context__, __ideal_forces__
    → sensor mixin._compute_force_observation()
        → _apply_sensor_measurement_noise()  [white/pink/quantization/impulse]
        → _tactile_force_from_adc()          [sign + infer_force via processor]
        → _aggregate_tactile_force()         [mean of positive forces]
        → _stabilize_smart_force()           [ABG or LPF filter]
    → controller receives filtered force
```

### Sensor Config Flow
```
UI state.sensor_model_overrides
    → sensor_config.build_active_sensor_config()
        → test_config (base)
        → auto_overrides (XML auto-detection via presets)
        → sensor_model_overrides (explicit user, wins)
        → backfill (defaults for missing channels)
    → active_config dict
    → passed to PinchTask constructor
    → build_sensor_processor() per sensor
    → sensor_processors dict stored on PinchTask
```

### Tip XML Injection Flow
```
sensor_config per side
    → tip_injection._family_and_cfg_for_side()
    → tip_injection._inject_side_tip()
        → tip_xml_library.render_tip_xml_fragment()
            → _default_params() + _template_and_params_overrides()
            → _apply_material_profile_defaults()
            → _apply_contact_from_material() [solref/solimp from Young/damping/Poisson]
            → _apply_parametric_geometry() [derived Z positions, radii]
            → format_map with _SafeFormatDict
        → parsed into ET.Elements and injected into anchor body
```

### Current Sensor Families
| Family | Processor Class | Model Type | Physical Basis |
|--------|----------------|------------|----------------|
| ideal | IdealSensor | Pass-through | None (raw MuJoCo force) |
| P1 | PassiveMechanicalSensor | Pass-through (broken) | Passive mechanical (no differentiation) |
| N1 | AnalyticalPneumaticSensor | Analytical polynomial | V = c0 + c1*d + c2*d² |
| A2 | SurrogateSensor | MLP forward model | NPZ artifact with weights/biases |

### Key Invariants
- Fallback-to-ideal is explicit and observable (warning or strict-mode error).
- Sensor family routing is normalized through canonical_sensor_model_name().
- Material profiles map to MuJoCo solref/solimp through calibrated piecewise curves.
- Contact context flows force + XY + depth to sensor read() calls.
- Right-side tips have canonicalized surface XY (mirrored sign).

## Global Sensor Guardrails

1. Do not reduce sensing realism for superficial convenience.
2. Keep fallback-to-ideal behavior explicit and logged.
3. Preserve deterministic behavior under fixed seed + fixed scenario.
4. Keep sensor output bounds and saturation semantics explicit.
5. Keep UI/physics thread boundary safe (sensor noise states are physics-thread-only).
6. Preserve lock-safe SharedState access for sensor_model_overrides.
