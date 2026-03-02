# Configuration

**Navigation:** [Index](README.md) · [Quickstart](quickstart.md) · [Architecture](architecture.md) · [Controllers](controllers.md) · [Configuration](configuration.md) · [LLM Handoff](llm_handoff.md) · [Docs Maintenance](docs_maintenance.md)

## Scenario Registry

Scenarios are defined in `src/opt_grasp/interactive/scenarios.py` via `ScenarioDefinition`.

Current built-ins:

- `manual_hold`
- `lift_cycle`
- `squeeze_hold`
- `grip_pulses`

Legacy IDs (`bench_lift`, `bench_lift_pos`, `bench_squeeze_hold`, `squeezing`) are mapped internally to the canonical palette for backwards compatibility.

### Add a scenario

1. Define keyframes/channels
2. Add a `ScenarioDefinition` entry in `SCENARIO_REGISTRY`
3. Optionally add a default camera block
4. Validate in `tuning_ui.py`

## Robot Profiles and Binding Inference

`src/opt_grasp/config/robot_profiles.py` provides:

- XML token-based robot profile resolution
- Default scenario and camera selection
- actuator binding inference (`pincer_5d` / generic 5D)
- sensor token rules and sensor layout inference

### Shared camera profiles

Default cameras are now selected through shared camera profiles in `src/opt_grasp/config/robot_profiles.py`.

- XML files map to a camera profile key when a scene-specific view is needed
- Robot profiles map to a default camera profile key otherwise
- A workspace fallback camera profile is used when no mapping is available

### Add a robot/XML family

1. Add profile metadata (`RobotProfile`) and XML token
2. Add camera/scenario/profile defaults where needed
3. Extend binding inference if actuator layout differs
4. Extend sensor token rules if naming conventions differ

## Controller Profile Persistence

Controller profiles live in:

- `src/opt_grasp/config/controller/*.json`

Last-used metadata files:

- `.last_profile.json`
- `.last_xml.json`

Schema key:

- `schema_version`

Main field groups:

- Mode/targets: `controller_type`, `control_mode`, `target_force`, `position_target`, `lift_target`, `scenario_id`, `scenario_auto_target_force`, `gravity_scale`
- XML actuator controls: `xml_control_values` (actuator-name to slider value map)
- PID: `pid_kp`, `pid_ki`, `pid_kd`
- MPC: `mpc_q`, `mpc_r`, `mpc_lf`, `mpc_ld`, `mpc_horizon`
- Shared limits: `out_limit`, `max_vel`
- Topology distribution: `topology_prox_weight`, `topology_dist_weight`, `topology_balance_gain`, `topology_cross_coupling`
- Plot settings and visibility flags

Behavior notes:

- `scenario_auto_target_force` toggles whether scripted scenarios inject their force trajectory into `target_force` during runtime.
- `Reset Controller` resets controller gains and `gravity_scale` (to `1.0`) and triggers environment reset to apply gravity immediately.

## XML-Driven Control Sliders

The tuning UI actuator control panel is built directly from the selected XML `<actuator>` section.

- One slider per actuator using runtime actuator `ctrlrange`
- Include-aware: XML files using `<include>` are resolved from compiled MuJoCo model first
- Slider identity follows actuator `name` so changing XML updates controls automatically
- Lift actuator bounds and default reset values come from the same schema
- In Position mode, runtime actuator commands are read from these XML-derived slider values

## XML Custom Numeric Overrides

Read from `<custom><numeric .../></custom>` and consumed by profile/control helpers.

Common supported keys:

- Force polarity: `gripper_force_sign`, `gripper_left_sign`, `gripper_right_sign`
- Topology override: `gripper_topology`
- PID bound overrides: `pid_kp_min/max`, `pid_ki_min/max`, `pid_kd_min/max`
- Sensor sign controls:
  - `sensor_force_sign`, `force_sensor_sign`
  - `tactile_force_sign`, `touch_force_sign`
  - `torque_force_sign`, `tendon_force_sign`
  - `sensor_sign_<sensor_name_lower_or_normalized>`

## Data Paths

- Asset XMLs: `workspace/assets/`
- Sensor `.mat` files: `workspace/data/sensors/`
- Generated plots: `workspace/plots/`