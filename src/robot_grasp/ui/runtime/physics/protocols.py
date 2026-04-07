"""Protocol types for physics thread mixin interface contracts.

Role in runtime architecture:
    Defines ``PhysicsThreadProtocol`` -- a ``typing.Protocol`` that captures
    the implicit ``self.*`` attribute contracts shared across the six physics
    thread mixins composing ``PhysicsThread``.  Any mixin method can declare
    ``self: PhysicsThreadProtocol`` so that a type-checker can verify attribute
    access without relying on the concrete ``PhysicsThread`` class.

Key collaborators:
    - ``robot_grasp.ui.runtime.physics.thread.PhysicsThread`` (concrete implementation)
    - ``robot_grasp.ui.runtime.shared.state.SharedState`` (cross-thread state)
    - ``robot_grasp.config.scenarios.ScenarioPlayer``
    - ``robot_grasp.robotics.sensing.factory.SensorProcessorCache``

Invariants and safety constraints:
    - This module is purely additive and has zero runtime effect.
    - Protocol classes are not enforced at runtime -- they exist for
      documentation and static type-checking only.
"""

from __future__ import annotations

import threading
from typing import Any, Dict, List, Optional, Protocol, Tuple

import numpy as np


class PhysicsThreadProtocol(Protocol):
    """Attribute contract shared by all PhysicsThread mixins.

    Every attribute listed below is set in ``PhysicsThread.__init__`` and
    read (or written) by one or more of the six physics mixins:

    - ``PhysicsThreadActuationMixin``   -- gripper topology and actuation
    - ``PhysicsThreadBootstrapMixin``   -- environment init, profile detection
    - ``PhysicsThreadControlLifecycleMixin`` -- controller create/reset
    - ``PhysicsThreadEnvMixin``         -- env creation, sensor config, reset
    - ``PhysicsThreadLoopMixin``        -- main loop stages, telemetry
    - ``PhysicsThreadSensorMixin``      -- force observation, noise processes

    Categories
    ----------
    SharedState reference
        ``state`` -- the cross-thread ``SharedState`` with ``.lock``.

    Timing and cadence
        Physics timestep, controller rate, and control-batch bookkeeping.

    Controller state
        Locks, latest command/config snapshots, timing diagnostics,
        and the controller object itself.

    Environment and rendering
        MuJoCo environment wrapper, renderer, free camera reference.

    Scenario
        ``ScenarioPlayer`` and active scenario tracking.

    Actuator layout
        Lift/gripper actuator indices, force signs, topology object.

    Sensor state
        Active sensor configuration, noise RNG, noise process state.

    Optimization pacing
        Speed-scale anchors, step credit, fidelity profile flags.

    Runtime performance
        Rolling window accumulators for loop-rate and stage profiling.
    """

    # ------------------------------------------------------------------
    # SharedState reference
    # ------------------------------------------------------------------
    state: Any  # SharedState with .lock: threading.Lock

    # ------------------------------------------------------------------
    # Timing and cadence
    # ------------------------------------------------------------------
    controller_rate_hz: float
    sim_dt: float
    control_steps: int
    control_rate: float

    # ------------------------------------------------------------------
    # Controller state
    # ------------------------------------------------------------------
    _controller_lock: threading.Lock
    _controller_data_lock: threading.Lock
    _controller_thread: Optional[Any]
    _controller_latest_cmd: float
    _controller_latest_cfg: Dict[str, Any]
    _controller_measurement: Dict[str, float]
    _controller_last_dt_s: float
    _controller_dt_abs_error_s: float
    _controller_dt_error_pct: float
    _controller_dt_error_ema_abs_s: float
    _controller_dt_error_max_s: float
    _controller_update_stride_current: int
    _controller_batch_step_accum: float
    _controller_schedule_signature: Optional[Tuple[float, ...]]
    _controller_fidelity_profile_current: str
    _optimization_control_cfg_cache: Optional[Dict[str, Any]]
    ctrl: Optional[Any]  # PIDController | RobustGraspMPC | None
    gripper_topology: Optional[Any]

    # ------------------------------------------------------------------
    # Environment and rendering
    # ------------------------------------------------------------------
    env: Optional[Any]  # PinchTaskEnv | None
    renderer: Optional[Any]
    free_camera: Optional[Any]

    # ------------------------------------------------------------------
    # Scenario
    # ------------------------------------------------------------------
    scenario_player: Any  # ScenarioPlayer
    _active_scenario_id: Optional[str]

    # ------------------------------------------------------------------
    # Sensor configuration
    # ------------------------------------------------------------------
    test_config: Dict[str, Dict[str, Any]]
    active_sensor_config: Dict[str, Any]
    active_sensor_names: List[str]
    sensor_layout: Any
    sensor_force_signs: Dict[str, float]
    _sensor_processor_cache: Optional[Any]  # SensorProcessorCache | None

    # ------------------------------------------------------------------
    # Actuator layout
    # ------------------------------------------------------------------
    lift_actuator_idx: Optional[int]
    gripper_actuator_idx: Optional[int]
    additional_gripper_indices: List[int]
    additional_gripper_dirs: List[float]
    lift_cmd_state: Optional[Any]
    lift_cmd_vel: float
    lift_ctrl_min: float
    lift_ctrl_max: float
    lift_max_vel: float
    lift_max_acc: float
    lift_zero_offset: float
    gripper_force_sign: float
    tactile_force_sign: float
    actuator_name_to_idx: Dict[str, int]
    actuator_ctrl_bounds: Dict[str, Tuple[float, float]]

    # ------------------------------------------------------------------
    # Simulation time
    # ------------------------------------------------------------------
    sys_time: float

    # ------------------------------------------------------------------
    # Compatibility / plugin info
    # ------------------------------------------------------------------
    compatibility_info: Dict[str, Any]
    plugin_info: Dict[str, Any]
    control_plugin: Any
    _last_xml_rel_path: Optional[str]

    # ------------------------------------------------------------------
    # Scenario settle / pause
    # ------------------------------------------------------------------
    scenario_stop_tail_s: float
    scenario_settle_target_eps: float
    scenario_settle_force_eps: float
    scenario_settle_hold_s: float
    _scenario_settle_started_at: Optional[float]
    post_reset_warmup_s: float
    _post_reset_warmup_remaining: int

    # ------------------------------------------------------------------
    # Sensor noise state
    # ------------------------------------------------------------------
    _noise_rng: Any  # numpy.random.Generator
    _sensor_noise_states: Dict[str, Any]
    _sensor_noise_brown: Dict[str, float]
    _sensor_noise_nominal_dt_s: float
    _sensor_noise_sample_dt_s: float
    _noise_mode: str  # "full" | "lite"

    # ------------------------------------------------------------------
    # Force observation cache
    # ------------------------------------------------------------------
    _latest_tactile_force_map: Dict[str, float]

    # ------------------------------------------------------------------
    # Smart-force filter state
    # ------------------------------------------------------------------
    _smart_force_filter_enabled: bool
    _smart_force_filter_method: str
    _smart_force_alpha: float
    _smart_force_beta: float
    _smart_force_gamma: float
    _smart_force_filtered: float
    _smart_force_velocity: float
    _smart_force_acceleration: float
    _smart_force_filter_initialized: bool
    _smart_force_filter_method_active: str

    # ------------------------------------------------------------------
    # Direct open-loop state
    # ------------------------------------------------------------------
    _direct_open_loop_output: float
    _direct_open_loop_target_met: bool
    _direct_open_loop_feedback_force: float
    _effective_force_output_limit_value: float

    # ------------------------------------------------------------------
    # Optimization pacing
    # ------------------------------------------------------------------
    _optimization_step_credit: float
    _optimization_pace_anchor_wall_s: Optional[float]
    _optimization_pace_anchor_sim_s: Optional[float]
    _optimization_pace_scale: Optional[float]
    _optimization_publish_stride_current: int
    _optimization_last_render_wall_s: float

    # ------------------------------------------------------------------
    # Optimization throughput tracking
    # ------------------------------------------------------------------
    _opt_tp_prev_wall_s: Optional[float]
    _opt_tp_prev_sim_s: Optional[float]
    _opt_tp_ema_sim_per_wall: Optional[float]

    # ------------------------------------------------------------------
    # Fidelity and diagnostics flags
    # ------------------------------------------------------------------
    _build_debug_dict: bool
    _paused_last_render_ts: float
    _paused_last_camera_sig: Optional[Any]

    # ------------------------------------------------------------------
    # Runtime performance window
    # ------------------------------------------------------------------
    _runtime_perf_window_loops: int
    _runtime_perf_loop_count: int
    _runtime_perf_loop_time_s: float
    _runtime_perf_stage_time_s: Dict[str, float]
    _runtime_perf_window_wall_s: float
    _runtime_perf_window_sim_s: float
    _runtime_perf_snapshot: Dict[str, Any]

    # ------------------------------------------------------------------
    # Manual telemetry cadence
    # ------------------------------------------------------------------
    _manual_telemetry_last_wall_s: float
