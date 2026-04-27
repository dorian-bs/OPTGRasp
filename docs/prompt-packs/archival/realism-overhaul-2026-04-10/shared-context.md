---
type: prompt-pack-context
status: active
updated: 2026-04-10
tags: [realism, sim2real, domain-randomization, noise, fidelity, sensing, control]
---

# Realism Overhaul Prompt Pack — Shared Context

## Purpose

This prompt pack systematically closes every identified sim-to-real gap in
the tactile grasp simulation pipeline. The result: optimized configurations
that are robust to physical-world variation in sensor behavior, actuator
precision, material properties, object geometry, and observation timing.

## Current Realism Architecture (as of 2026-04-10)

### What Exists

| Subsystem | Location | Status |
|-----------|----------|--------|
| **Sensor models** (4 families) | `sensing/models.py` (664 lines) | Mature |
| **Sensor noise** (4 components) | `physics/mixins/sensor.py` (92-153) | Mature |
| **Material calibration** (5 profiles) | `sensing/constants.py`, `calibration.py` | Mature |
| **Contact analysis** | `simulator/contact_analysis.py` | Mature |
| **Force intent policy** | `control/force_intent.py` | Mature |
| **Force filtering** (3 methods) | `physics/mixins/sensor.py` (468-793) | Mature |
| **Fidelity profiles** (4 levels) | `physics/thread.py` (428-471) | Basic |
| **Fitness noise_quality term** | `optimization/core/fitness.py` (115-135) | Mature |
| **Object noise** | `state.py:197`, `env.py:80` | Stub |
| **P1 temperature** | `models.py:172-180` | Stub (identity) |

### What Is Missing

| Gap | Severity | Description | Impact on Transfer |
|-----|----------|-------------|-------------------|
| **G1: Domain Randomization** | CRITICAL | No per-episode physics parameter randomization | Trained policies overfit to nominal parameters |
| **G2: Observation Latency** | HIGH | Sensor readings applied same-timestep | Control loop ignores real communication delays |
| **G3: Actuator Noise** | HIGH | Only sensor noise modeled; actuators treated as ideal | Missing position/velocity noise, backlash, deadband |
| **G4: Thermal Dynamics** | HIGH | P1 temperature stub is identity-scaled | Compliance/stiffness temperature dependence ignored |
| **G5: Sim2Real Gap Metric** | CRITICAL | No quantitative gap measurement | Cannot bound or track transfer quality |
| **G6: Object Perturbation** | MEDIUM | `object_noise_scale` is a scalar stub | No structured pose/mass/geometry variation |
| **G7: Fidelity Cost** | MEDIUM | Profile trade-offs undocumented | Cannot reason about realism cost of speed gains |

## Sensor Noise Architecture (Reference for New Noise Pipelines)

The existing sensor noise pipeline in `sensor.py:92-153` is the design
template for actuator noise. Key patterns to replicate:

### Component Structure
```python
# Each noise component has:
# 1. Enable flag: master_enabled AND component_enabled
# 2. Scale parameter: [0.0, 3.0] with independent per-component control
# 3. Timing-aware scaling: sqrt_dt_ratio for spectral consistency
# 4. SharedState fields for UI toggle integration
# 5. "Lite" mode variant for optimization speed
```

### Timing System
```python
# _sensor_noise_timing() returns:
#   dt_eff:       effective sampling dt (clamped to 0.25x-4x nominal)
#   dt_nominal:   nominal dt from control rate
#   dt_ratio:     dt_eff / dt_nominal
#   sqrt_dt_ratio: sqrt(dt_ratio) — scales white/impulse for spectral density
```

### SharedState Field Pattern
```python
# sensor_noise_master_enabled: bool = False
# sensor_noise_{component}_enabled: bool = False
# sensor_noise_{component}_scale: float = 0.0
# where component in {white, pink, quantization, impulse}
```

## Material Calibration System (Reference)

Five tip material profiles in `sensing/constants.py:68-127`:

| Profile | Young (Pa) | Damping | Poisson | Use Case |
|---------|-----------|---------|---------|----------|
| balanced | 2.4e4 | 0.06 | 0.35 | Default |
| passive_structural | 3.2e4 | 0.07 | 0.34 | P1 default |
| force_tracking | 5.0e4 | 0.08 | 0.36 | Stiff tracking |
| soft_biomimetic | 1.0e4 | 0.09 | 0.42 | Soft/compliant |
| human_touch | 7.5e3 | 0.10 | 0.45 | Bio-inspired |

Four object material presets in `constants.py:78-111`: balanced,
grippy_soft, slippery_hard, human_touch.

`solref_solimp_from_material()` in `calibration.py:165-289` is the
canonical material → MuJoCo contact parameter conversion. It is
geometry-aware and timestep-aware.

## Fidelity Profile System (Reference)

| Profile | Noise Mode | Debug Dict | Description |
|---------|-----------|-----------|-------------|
| faithful | full (4 components) | enabled | Maximum realism |
| balanced | full | enabled | Default interactive |
| throughput | full | enabled | Performance focused |
| optimization | lite (white only) | disabled | Speed for CMA-ES |

Selected at `physics/thread.py:442-471`. Alias: `"realistic"` → `"faithful"`.

## Fitness Function Weights (Reference)

```
error:              1.0   (mean_abs_error)
ideal_input:        0.35  (mean_abs_ideal_input_gap)
overshoot:          0.60  (mean_overshoot)
stability:          0.20  (std_abs_error)
command_effort:     0.05  (mean_abs_command)
controller_compute: 0.0   (mean_controller_compute_ms)
noise_quality:      0.15  (mean_abs_consecutive_diff)
```

## File-Level Change Map

| Action | File | Prompt | Estimated Lines |
|--------|------|--------|-----------------|
| CREATE | `robotics/control/actuator_noise.py` | 3 | ~180 |
| CREATE | `config/domain_randomization.py` | 1 | ~200 |
| CREATE | `simulator/observation_delay.py` | 2 | ~100 |
| CREATE | `robotics/sensing/thermal.py` | 4 | ~120 |
| CREATE | `optimization/core/sim2real_metrics.py` | 5 | ~200 |
| CREATE | `simulator/object_perturbation.py` | 6 | ~130 |
| MODIFY | `ui/runtime/shared/state.py` | 1,2,3 | +60 |
| MODIFY | `ui/runtime/shared/constants.py` | 1,2,3 | +40 |
| MODIFY | `ui/runtime/shared/defaults.py` | 1,2,3 | +30 |
| MODIFY | `ui/runtime/physics/thread.py` | 1,2,3,7 | +80 |
| MODIFY | `ui/runtime/physics/mixins/sensor.py` | 2 | +40 |
| MODIFY | `ui/runtime/physics/mixins/env.py` | 6 | +30 |
| MODIFY | `robotics/sensing/models.py` | 4 | +40 |
| MODIFY | `optimization/core/fitness.py` | 5,7 | +50 |
| CREATE | `tests/test_domain_randomization.py` | 1 | ~150 |
| CREATE | `tests/test_observation_delay.py` | 2 | ~100 |
| CREATE | `tests/test_actuator_noise.py` | 3 | ~120 |
| CREATE | `tests/test_thermal_dynamics.py` | 4 | ~100 |
| CREATE | `tests/test_sim2real_metrics.py` | 5 | ~130 |
| CREATE | `tests/test_object_perturbation.py` | 6 | ~100 |
| MODIFY | `tests/test_sensor_physics_models.py` | 4 | +30 |
| CREATE | `tests/test_realism_regression.py` | 8 | ~170 |

**Estimated total: ~1,450 production + ~900 test lines**

## Dependency Order

```
Prompt 1 (Domain Rand)      ← no deps
Prompt 2 (Obs Latency)      ← no deps
Prompt 3 (Actuator Noise)   ← no deps
Prompt 4 (Thermal)          ← Prompt 1 (temp is a domain-randomizable param)
Prompt 5 (Sim2Real Metrics) ← Prompts 1, 2, 3 (metrics need all noise sources)
Prompt 6 (Object Perturb)   ← Prompt 1 (pose noise uses DR config system)
Prompt 7 (Fidelity Calib)   ← Prompts 2, 3, 5 (compares fidelity levels)
Prompt 8 (Validation)       ← All above
```

## Key Reference Files (Read Before Implementing)

| File | Why |
|------|-----|
| `src/robot_grasp/ui/runtime/physics/mixins/sensor.py` | Noise pipeline template (lines 29-180) |
| `src/robot_grasp/ui/runtime/shared/state.py` | SharedState field declarations |
| `src/robot_grasp/ui/runtime/shared/constants.py` | Noise constants + scale bounds |
| `src/robot_grasp/ui/runtime/shared/defaults.py` | Default value functions |
| `src/robot_grasp/ui/runtime/physics/thread.py` | Fidelity system (428-471), stepping loop |
| `src/robot_grasp/robotics/sensing/models.py` | Sensor models (P1 temp stub at 172-180) |
| `src/robot_grasp/robotics/sensing/constants.py` | Material profiles, calibration params |
| `src/robot_grasp/robotics/sensing/calibration.py` | Material → MuJoCo conversion (165-289) |
| `src/robot_grasp/robotics/control/force_intent.py` | Force intent policy |
| `src/robot_grasp/simulator/pinch_task.py` | Observation pipeline (631-950) |
| `src/robot_grasp/simulator/contact_analysis.py` | Contact routing |
| `src/robot_grasp/ui/runtime/physics/mixins/env.py` | Object noise stub (line 80) |
| `src/robot_grasp/optimization/core/fitness.py` | Fitness function |
| `src/robot_grasp/optimization/core/defaults.py` | Optimization defaults |
| `CLAUDE.md` | Behavioral directives and invariants |

## Invariants (From CLAUDE.md)

- Do NOT reduce sensing or control realism for speed gains.
- Do NOT catch bare `Exception` — catch narrowest applicable types.
- Do NOT let any single source file grow past 1,000 lines.
- Do NOT use `print()` — use `log_event()` from `robot_grasp.config.runtime_logging`.
- SharedState modifications require lock protection.
- Force-control outputs must be bounded with explicit fallback behavior.
- Deterministic scenario synchronization and reset lifecycle.
- New noise pipelines MUST follow the existing sensor noise architecture pattern.

## Design Principles for This Pack

1. **Mirror existing patterns**: New noise sources (actuator, object) must
   replicate the sensor noise component architecture — 4 components, master
   enable, per-component scale, timing-aware, UI-toggleable, lite mode.

2. **Composable randomization**: Domain randomization must be a separate
   module consumed by both interactive and headless paths — not baked into
   the physics thread.

3. **Quantifiable gap**: Every realism addition must contribute to a
   measurable sim-to-real gap metric that can be tracked across optimization
   runs.

4. **Backward compatible**: All new features default to OFF (disabled) so
   existing tests and configurations are unaffected.

5. **Fidelity-aware**: Each feature must define how it degrades across the
   four fidelity profiles (faithful → optimization).
