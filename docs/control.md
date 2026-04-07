# Control System

Force control stack for robust grasp tracking across contact regimes.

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

SQP+qpOASES solver with IPOPT fallback. Fallback behavior is always explicit and bounded.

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

## Tuning Sequence

1. Choose XML and scenario.
2. Validate inferred profile/sign/topology in debug output.
3. Set safe output/rate limits first.
4. Tune PID or MPC gains second.
5. Validate across `manual_hold`, `squeeze_hold`, and `grip_pulses`.
6. Save profile + setup recipe and confirm reload.

## Quality Gates

Every control change must preserve bounded output guarantees, deterministic fallback semantics, and controller/UI synchronization.

```bash
python -m pytest \
  src/tests/test_mpc_controller.py \
  src/tests/test_pid_controller.py \
  src/tests/test_force_intent_policy.py \
  src/tests/test_controller_lifecycle_mpc_horizon_refresh.py \
  src/tests/test_physics_thread_gripper_mapping.py \
  src/tests/test_shared_state_controller_io.py -q
```

Recommended behavior metrics: force RMSE, overshoot percentage, settling time, mode-switch frequency (fixed seed), solver fallback activation rate.

## Design Principles

1. One proven control path per feature.
2. Adaptation localized to MPC internals.
3. Fallback explicit and bounded.
4. Controller refresh deterministic on lifecycle changes.
5. User-facing tuning parameters stable and documented.
