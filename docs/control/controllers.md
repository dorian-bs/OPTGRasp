# Controllers

**Navigation:** [Project README](../../README.md) · [Quickstart](../getting-started/quickstart.md) · [Architecture](../runtime/architecture.md) · [Controllers](../control/controllers.md) · [Configuration](../configuration/configuration.md) · [New Robot Onboarding](../configuration/new_robot_onboarding.md)

## Implementations

- PID: `PIDController` in `src/robot_grasp/control/feedback/pid.py`
- MPC: `RobustGraspMPC` in `src/robot_grasp/control/feedback/mpc.py`

## PID Behavior

Current implementation includes:

- output saturation (`output_limit`),
- slew-rate limiting (`max_velocity`),
- integral-output clamp (`integral_output_limit`),
- non-negative integral buffer,
- contact-aware filtering/shaping logic.

PID is used by force-control workflows and shares limits/targets with runtime state.

## MPC Behavior

Current implementation includes:

- offset-free nonlinear formulation with disturbance estimate,
- CasADi `Opti` + IPOPT horizon optimization,
- hard bounds on command magnitude and slew,
- pre-contact symmetric behavior,
- release/open handling for negative force targets,
- warm-start and bounded fallback output on solve failure,
- post-reset warm-up suppression to reduce startup transients.

## Shared Control Knobs

Persisted fields consumed by runtime + UI:

- Control path: `controller_type`, `control_mode`, `force_command_mode`
- PID gains: `pid_kp`, `pid_ki`, `pid_kd`
- MPC params: `mpc_horizon`, `mpc_q`, `mpc_r`, `mpc_lf`, `mpc_ld`
- Shared constraints: `out_limit`, `max_vel`
- Topology distribution: `topology_prox_weight`, `topology_dist_weight`, `topology_balance_gain`, `topology_cross_coupling`

Scenario coupling:

- `scenario_auto_target_force` controls whether scripted scenarios inject runtime force targets.

## Change Checklist

When modifying controller behavior:

1. Update `src/robot_grasp/control/feedback/pid.py` and/or `src/robot_grasp/control/feedback/mpc.py`.
2. Update `SharedState` load/save defaults for new/changed fields.
3. Update UI controls in `src/robot_grasp/ui/dashboard/` if required.
4. Run focused tests for persistence and profile compatibility.
5. Update this file and `../configuration/configuration.md` for schema-level changes.