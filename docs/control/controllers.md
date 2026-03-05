# Controllers

**Navigation:** [README](../../README.md) · [Architecture](../runtime/architecture.md) · [Code Reference](../reference/code_reference.md) · [Configuration](../configuration/configuration.md)

## 1) Control Stack

Control output generation is layered:

1. `force_intent.py` decides target phase behavior (approach/contact/release intent).
2. Controller (`PIDController` or `RobustGraspMPC`) computes scalar force command.
3. Topology logic maps scalar command to actuator commands (single, bilateral, multi-actuator).
4. Runtime clamps and publishes commands into MuJoCo controls.

## 2) Implementations

- PID implementation: `src/robot_grasp/control/feedback/pid.py`
- MPC implementation: `src/robot_grasp/control/feedback/mpc.py`
- Intent policy: `src/robot_grasp/control/policies/force_intent.py`
- Topology inference: `src/robot_grasp/control/inference/topology.py`
- XML control extraction: `src/robot_grasp/control/inference/xml_controls.py`

## 3) Runtime Parameters

### Path selection

- `controller_type` (PID or MPC)
- `control_mode`
- `force_command_mode`

### PID parameters

- `pid_kp`, `pid_ki`, `pid_kd`

### MPC parameters

- `mpc_horizon`, `mpc_q`, `mpc_r`, `mpc_lf`, `mpc_ld`

### Shared constraints

- `out_limit` (amplitude bound)
- `max_vel` (slew/rate limit)

### Topology distribution

- `topology_prox_weight`
- `topology_dist_weight`
- `topology_balance_gain`
- `topology_cross_coupling`

## 4) Practical Tuning Sequence

1. Choose scenario + XML profile.
2. Calibrate sign/topology inference in debug view.
3. Tune `out_limit` and `max_vel` first.
4. Tune PID or MPC gains/weights second.
5. Validate with scripted scenarios and saved setup recipes.

## 5) When You Change Controllers

Required updates:

1. Update controller implementation in `control/feedback/`.
2. If fields changed, update persistence in `SharedState`.
3. Update UI controls in dashboard mixins if needed.
4. Update this document and `docs/configuration/configuration.md`.
5. Run `python -m pytest src/tests -q`.