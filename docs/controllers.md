# Controllers

**Navigation:** [Project README](../README.md) · [Quickstart](quickstart.md) · [Architecture](architecture.md) · [Controllers](controllers.md) · [Configuration](configuration.md) · [New Robot Onboarding](new_robot_onboarding.md) · [Docs Maintenance](docs_maintenance.md)

## Implementations

- PID: `PIDController` in `src/opt_grasp/control/controllers.py`
- MPC: `RobustGraspMPC` in `src/opt_grasp/control/controllers.py`

## PID Behavior

Current implementation:

- Output saturation: `output_limit`
- Slew-rate limiting: `max_velocity`
- I-term saturation: `integral_output_limit` (default equals `output_limit`)
- Non-negative integral buffer: `integral >= 0`
- Contact-aware logic (measurement/setpoint filtering, contact hysteresis, gain/deadband shaping)
- Supports force-control workflows used by runtime `force_command_mode`

## MPC Behavior

Current implementation:

- Offset-free nonlinear MPC with disturbance estimate (`d_est`)
- Horizon optimization (`mpc_horizon`) using CasADi `Opti` + IPOPT
- Hard constraints on input slew (derived from `max_velocity`) and absolute output (`output_limit`)
- Physics-aware minimum-force floor to reduce slip risk
- Pre-contact symmetric command mode
- Release/open mode for negative force targets
- Warm-start and bounded fallback action on solve failure
- Short post-reset force/ADC warm-up suppression to avoid startup transients in control/plots

## Shared Tuning Knobs

Persisted and used by runtime/control wiring:

- Control path: `controller_type`, `control_mode`, `force_command_mode`
- PID: `pid_kp`, `pid_ki`, `pid_kd`
- MPC: `mpc_horizon`, `mpc_q`, `mpc_r`, `mpc_lf`, `mpc_ld`
- Shared limits: `out_limit`, `max_vel`
- Effort distribution: `topology_prox_weight`, `topology_dist_weight`, `topology_balance_gain`, `topology_cross_coupling`

Runtime scenario coupling:

- Automatic scenario force-target injection is controlled by `scenario_auto_target_force`

## Safe Change Protocol

When modifying controller behavior:

1. Update logic in `control/controllers.py`
2. If parameterized, add/update `SharedState` save/load fields
3. Expose or adjust UI controls in `src/opt_grasp/ui/ui_manager.py`
4. Update tests for persistence/compatibility if schema changes
5. Update `docs/controllers.md` and `docs/configuration.md`