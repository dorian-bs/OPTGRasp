---
type: doc
status: active
updated: 2026-04-09
tags: [guide, control, tuning, pid, mpc]
---

> **Nav:** [Home](../index.md) / [Guides](.)
>
> [Robot Onboarding](robot-onboarding.md) | **Tuning Controllers** | [Adding Sensors](adding-sensor-families.md)

# Tuning Controllers

Step-by-step workflow for tuning PID and MPC controllers.

## Prerequisites

- XML loaded and profile inferred correctly (see [Robot Onboarding](robot-onboarding.md))
- Force direction validated in both Force and Position modes
- Sensor channels active and producing expected readings

## Tuning Sequence

1. **Choose XML and scenario.** Start with `manual_hold` for steady-state, then validate across scenarios.
2. **Validate inferred profile/sign/topology** in the debug output panel. Confirm force sign, sensor signs, and topology weights look correct before tuning.
3. **Set safe output/rate limits first.** `out_limit` and `max_vel` bound all controller output. Start conservative and widen as needed.
4. **Tune PID or MPC gains.**
   - **PID:** Start with `pid_kp` alone (ki=0, kd=0). Increase kp until tracking is responsive but stable. Add ki for steady-state error, kd for damping.
   - **MPC:** Start with moderate `mpc_q` (tracking weight) and conservative `mpc_r` (effort weight). Increase q/r ratio for tighter tracking.
5. **Validate across multiple scenarios:** `manual_hold`, `squeeze_hold`, and `grip_pulses` at minimum.
6. **Save profile + setup recipe** and confirm reload preserves settings.

## Recommended Behavior Metrics

| Metric | Target |
|--------|--------|
| Force RMSE | Minimized per scenario |
| Overshoot percentage | < 20% of target force |
| Settling time | < 0.5s for step inputs |
| Mode-switch frequency | Stable (low jitter in fixed-seed runs) |
| Solver fallback activation rate | < 5% for MPC |

## Input Filtering Tips

- If you see oscillation at contact onset, reduce `smart_force_alpha` or switch to `robust_lpf`.
- For CMA-ES optimization runs, include `robust_lpf` in the filter method set — it handles extreme candidates gracefully.
- The ABG filter provides better state estimation but is more sensitive to tuning.

## MPC-Specific Notes

- Watch `mpc_horizon` vs speed scale: larger horizons at high speed scales cause solver timeouts.
- Always trigger a controller reset after changing `mpc_horizon`, `sampling_rate`, or `speed_scale` mid-run.
- The SQP+qpOASES solver falls back to IPOPT — if fallback rate is high, reduce horizon or check contact mode detection.

## Quality Gate

> See [Test Commands](../testing/test-commands.md) for control-domain validation commands.

Every control change must preserve:
- Bounded output guarantees
- Deterministic fallback semantics
- Controller/UI synchronization
