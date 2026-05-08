---
type: doc
status: active
updated: 2026-04-09
tags: [reference, troubleshooting, debugging]
---

> **Nav:** [Home](../index.md) / [Reference](.)
>
> [Parameter Ranges](parameter-ranges.md) | **Troubleshooting** | [N1 Equations](n1-equation-sheet.md) | [Hardman 2025](paper-hardman-2025.md)

# Troubleshooting

Consolidated failure modes and fixes across all domains.

## Setup and Environment

| Symptom | Fix |
|---------|-----|
| OpenGL crashes on launch | Use `mjpython run/testing_ui/run_ui.py` instead of `python` |
| Missing dependencies | Run `pip install -e .[dev]` from repo root |
| XML load failures | Check `data/assets/` paths and include references |
| Test failures | Run `python -m pytest src/tests -q` to see which contract is broken |
| CasADi import errors | Install CasADi separately: `pip install casadi>=3.6` |

## Control System

| Symptom | Likely Cause | Fix |
|---------|-------------|-----|
| Oscillation at contact onset | Filter alpha too aggressive | Reduce `smart_force_alpha` or switch to `robust_lpf` |
| MPC returns stale solution | Horizon changed mid-run | Trigger controller reset via lifecycle mixin |
| Force overshoot after mode switch | PID integral windup | Check `pid_ki` bounds and slew rate limit |
| Zero output despite force target | Phase stuck in RELEASE | Verify release contact gating thresholds |
| CasADi solver timeout | Horizon too large for speed scale | Reduce `mpc_horizon` or increase speed scale |

### CasADi Stale-Solution Warning

The CasADi QP solver may return stale solutions when horizon parameters change mid-run. Always trigger a controller reset (via the lifecycle mixin) when modifying `mpc_horizon`, `sampling_rate`, or `speed_scale` during a live run. The headless optimizer handles this automatically during generation resets.

## Robot Onboarding

| Symptom | Likely Cause | Fix |
|---------|-------------|-----|
| Fallback profile selected | Weak XML naming | Use explicit tokens in actuator/sensor names (see [Robot Onboarding](../guides/robot-onboarding.md)) |
| Stale persistence after schema update | Schema version not bumped | Bump schema version in persistence service |
| Include/path mismatch | XML assets moved | Update include references in XML files |
| Missing surrogate artifact | A2 model not trained for this XML | Run `python run/model_validation/train_a2_surrogate.py` |

## Sensor Modeling

| Symptom | Likely Cause | Fix |
|---------|-------------|-----|
| Silent control inversion | Incorrect force sign | Check `robotics/sensing/sign_inference.py` and XML custom numerics |
| Sensor falls back to ideal | Unknown model name | Verify model name is recognized in sensing defaults |
| N1 output clamped unexpectedly | Voltage range too narrow | Check `V_min`/`V_max` clamp settings |

## UI and Dashboard

| Symptom | Likely Cause | Fix |
|---------|-------------|-----|
| Persistence load fails silently | DPG tag renamed without migration | Restore tag name or add explicit migration |
| Cross-mixin reference broken | Layout tag changed | DPG item tags are API contracts — never rename without migration |
| Thread safety violation | SharedState mutation without lock | All cross-thread mutations must acquire the lock |

## See Also

> See [Installation](../setup/installation.md) for environment setup.
> See [First Run](../setup/first-run.md) for common commands and quick fixes.
> See [Robot Onboarding](../guides/robot-onboarding.md) for onboarding-specific troubleshooting.
