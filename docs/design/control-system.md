---
type: doc
status: active
updated: 2026-05-03
tags: [control, pid, mpc, force-intent]
---

> **Nav:** [Home](../index.md) / [Design](.)
>
> [Runtime](runtime-architecture.md) | [Module Map](module-map.md) | **Control** | [Sensors](sensor-modeling.md) | [UI](ui-subsystem.md) | [Optimization](optimization-engine.md)

# Control System

Force control stack for robust grasp tracking across contact regimes.

If you are here to tune controller behavior rather than extend the internals,
start with [Tuning Controllers](../guides/tuning-controllers.md) and use this
page as the design reference.

## Control Path

```text
Force intent policy -> PID/MPC -> topology mapping -> runtime clamp -> MuJoCo ctrl
```

## Force-Intent Policy

`ForceIntentPolicy` is the shared high-level phase logic used by both controllers.

**Phases:**

| Phase | Behavior |
|-------|----------|
| `PRECONTACT` | Approaching. Low positive targets apply a minimum close output. |
| `TRACK` | Closed-loop regulation. Output remains nonneg for non-release targets. |
| `RELEASE` | Opening. Zero-target uses near-neutral open command. |

Key behaviors:
- Zero-target barely-open: release phase applies very small open command instead of contact-seeking closure.
- Release contact gating: filtered, hysteresis-aware debounce robust to sensor noise.
- Low positive pre-contact floor: minimum close output so first-contact onset doesn't require unrealistically high force.
- One-sided non-release tracking: controller output nonnegative to avoid reverse-opening chatter.

## Controllers

### PID

Stable low-complexity baseline. Parameters: `pid_kp`, `pid_ki`, `pid_kd`. Includes slew rate limiting, measurement filtering, and force-intent phase awareness.

### MPC (RobustGraspMPC)

Mode-aware constrained control using CasADi QP. Features disturbance observer, soft-contact detection with hysteresis, reference-based stiffness linearization. Parameters: `mpc_q`, `mpc_r`, `mpc_lf`, `mpc_ld`, `mpc_horizon`.

Contact modes: `NO_CONTACT`, `RIGID`, `SOFT_ELASTIC`. Mode switching driven by measured force-rise behavior (hysteresis-aware), not command-only proxies.

Two-tier solver architecture:
1. **Primary — Compiled QP fast-path:** Calls qpOASES directly via `ca.conic()`, bypassing the SQP NLP layer entirely. Eliminates iterative overhead for 8–100x speedup. Numerically equivalent to the Opti path.
2. **Fallback — SQP+qpOASES or IPOPT:** Used when the compiled QP build fails (e.g. horizon change mid-run). Fallback behavior is always explicit and bounded.

### MPC Performance Note

The direct compiled-QP path was introduced because the old Opti-based solve path
became a bottleneck during optimization batches, especially at larger horizons.
The current fast path reduces solve cost by roughly 8.6x to 102x across the
measured horizon sweep while keeping the bounded fallback path available.

Use the [MPC runtime cost report](../reports/mpc-optimization-runtime-cost-2026-04-08.md)
for the benchmark table and design rationale.

## Controller Input Filtering (Smart Force)

Controllers consume a filtered smart-force signal, not raw tactile aggregate. Unstable filter settings create artificial overshoot even when core math is correct.

### Filter methods

| Method | Description |
|--------|-------------|
| `lpf` | Single-state exponential smoothing using `alpha`. |
| `abg` | Alpha-beta-gamma state estimator (force + slope + curvature). |
| `robust_lpf` | Bounded-innovation and slew-limited low-pass. Designed for optimization search stability. |

### ABG safety constraints

- Physically anchored force envelope from target/scenario/current state.
- Bounded innovation with smooth `tanh` saturation.
- Adaptive beta/gamma damping on large innovation.
- Per-step filtered-force movement cap.
- Aggressive momentum drain near zero contact.

**CMA-ES recommendation:** Include `robust_lpf` in the filter method set for broad parameter search. It stays stable under noisy outliers and extreme candidates.

## Topology and Actuation

Controller produces scalar intent. Runtime maps it across robot topology and actuator directions before writing bounded control values into MuJoCo. This keeps morphology-specific routing outside controller math.

Generic limits: `out_limit`, `max_vel`. Topology: `topology_prox_weight`, `topology_dist_weight`, `topology_balance_gain`, `topology_cross_coupling`.

## Lifecycle and Cadence

`PhysicsThreadControlLifecycleMixin` manages:
- Controller instantiation.
- UI/shared-state tuning sync into live controller.
- Refresh after sampling-rate or horizon changes.
- One coherent control snapshot per runtime tick.

## Controller Base Class

Both PID and MPC inherit from `ControllerBase` (`robotics/control/base.py`), which defines 22 explicit force-intent attributes (replacing prior dynamic injection). Shared logic includes `_sync_intent_policy()` and `_update_release_contact_state()`.

## Design Principles

1. One proven control path per feature.
2. Adaptation localized to MPC internals.
3. Fallback explicit and bounded.
4. Controller refresh deterministic on lifecycle changes.
5. User-facing tuning parameters stable and documented.

> See [Test Commands](../testing/test-commands.md) for control-domain validation commands.
> See [Parameter Ranges](../reference/parameter-ranges.md) for tunable parameter bounds.
> See [Troubleshooting](../reference/troubleshooting.md) for common failure modes and fixes.
> See [Tuning Controllers](../guides/tuning-controllers.md) for step-by-step tuning workflow.
