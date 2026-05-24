"""Runtime module for robot_grasp.ui.runtime.shared.state.

Role in runtime architecture:
    Defines cross-thread runtime state contracts shared between UI and physics threads.
    File I/O is delegated to ``PersistenceService`` so SharedState remains a pure
    thread-safe state container.
Key collaborators:
    - `robot_grasp.config.paths.RUNTIME_PERSISTENCE_DIR`
    - `robot_grasp.config.paths.OPTIMIZATION_RESULTS_DIR`
    - `robot_grasp.ui.runtime.shared.persistence.PersistenceService`
    - `robot_grasp.robotics.sensing.defaults`
    - `robot_grasp.ui.runtime.shared.defaults`
Invariants and safety constraints:
    - Preserve lock-safe SharedState access boundaries between UI and physics threads.
    - Keep runtime state transitions explicit and deterministic across reset/start/stop operations.
    - File I/O must never be performed while holding the SharedState lock.
"""

from __future__ import annotations

import json
import logging
import math
import threading
import collections
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Optional
from robot_grasp.config.paths import RUNTIME_PERSISTENCE_DIR, OPTIMIZATION_RESULTS_DIR
from robot_grasp.robotics.sensing import defaults as sensor_defaults
import robot_grasp.ui.runtime.shared.defaults as ui_defaults
from robot_grasp.ui.runtime.shared.persistence import PersistenceService

PLOT_HISTORY_MAX_POINTS = max(512, int(getattr(ui_defaults, "PLOT_HISTORY_MAX_POINTS", 10000)))
OPTIMIZATION_HISTORY_MAX_POINTS = max(128, int(getattr(ui_defaults, "OPTIMIZATION_HISTORY_MAX_POINTS", 500)))
RUNTIME_SAMPLE_QUEUE_MAXLEN = max(256, int(getattr(ui_defaults, "RUNTIME_SAMPLE_QUEUE_MAXLEN", 2048)))
CONTROLLER_CONFIG_SCHEMA_VERSION = 1
SETUP_RECIPE_SCHEMA_VERSION = 1
PLOT_PREFERENCES_SCHEMA_VERSION = 1
SENSOR_PREFERENCES_SCHEMA_VERSION = 1
OPTIMIZATION_RESULT_SCHEMA_VERSION = 1
OPTIMIZATION_PREFERENCES_SCHEMA_VERSION = 1
PLOT_AXIS_KEYS = ("force", "adc", "torque", "diag")
PROTECTED_CONTROLLER_CONFIGS = {ui_defaults.DEFAULT_CONTROLLER_CONFIG_FILENAME}
PROTECTED_SETUP_RECIPES = {ui_defaults.DEFAULT_SETUP_RECIPE_FILENAME}

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class PhysicsStateSnapshot:
    """Immutable point-in-time read of SharedState for one physics loop iteration.

    Captured under a single lock acquisition by `SharedState.snapshot()` to
    replace 13+ scattered lock acquisitions per physics tick.
    """

    speed_scale: float = 1.0
    optimization_running: bool = False
    optimization_stop_requested: bool = False
    optimization_preview_done: bool = False
    controller_type: str = "PID"
    mpc_horizon: int = 4
    mpc_q: float = 100.0
    mpc_r: float = 1.0
    mpc_lf: float = 0.3
    mpc_ld: float = 0.1
    target_force: float = 0.0
    pid_kp: float = 0.02
    pid_ki: float = 0.001
    pid_kd: float = 0.002
    out_limit: float = 0.9
    max_vel: float = 2.5
    pre_contact_velocity_scale: float = 1.0
    sensor_model_overrides: dict = field(default_factory=dict)
    sensor_model_strict_mode: bool = False
    sensor_sign_mode: str = "auto"
    sensor_sync_all_tips: bool = False
    sensor_noise_master_enabled: bool = False
    sensor_noise_white_enabled: bool = False
    sensor_noise_pink_enabled: bool = False
    sensor_noise_quantization_enabled: bool = False
    sensor_noise_impulse_enabled: bool = False
    sensor_noise_white_scale: float = 0.0
    sensor_noise_pink_scale: float = 0.0
    sensor_noise_quantization_scale: float = 0.0
    sensor_noise_impulse_scale: float = 0.0
    sensor_saturation_limits_enabled: bool = False
    optimization_speed_scale: float = 15.0
    sim_paused: bool = False
    reset_flag: bool = False
    mode: str = "run"
    controller_input_filter_enabled: bool = True
    controller_input_filter_method: str = "lpf"
    controller_input_filter_alpha: float = 0.2
    controller_input_filter_beta: float = 0.1
    controller_input_filter_gamma: float = 0.01
    controller_sampling_rate_hz: float = 50.0
    control_mode: str = "Force"
    force_command_mode: str = "Closed-loop"
    topology_prox_weight: float = 0.4
    topology_dist_weight: float = 0.6
    topology_balance_gain: float = 0.12
    topology_cross_coupling: float = 0.05
    position_target: float = 0.0
    lift_target: float = -0.035
    xml_control_values: dict = field(default_factory=dict)
    scenario_id: str = "squeeze_hold"
    scenario_end_time_s: float = 8.0
    scenario_max_force_n: float = 1.0
    scenario_max_displacement_deg: float = 30.0
    gravity_scale: float = 1.0
    grasped_object_material_preset: str = "balanced"
    grasped_object_material_override_params: object = None
    grasped_object_shape: str = "cube"
    grasped_object_size_preset: str = "medium"
    grasped_object_mass_kg: float = 0.01
    grasped_object_mesh: str = ""
    headless_no_render: bool = False
    render_w: int = 400
    render_h: int = 400
    camera_mode: str = "auto"
    camera_id: int = 0
    xml_file: str = ""
    preserve_camera_on_reset: bool = False
    params_version: int = 0


class _NoOpLock:
    """No-op context manager for single-threaded headless optimization workers."""

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def acquire(self, *args, **kwargs):
        return True

    def release(self, *args, **kwargs):
        pass


# ---------------------------------------------------------------------------
# Field ownership registry
# ---------------------------------------------------------------------------
#
# Every attribute assigned in ``SharedState.__init__`` is cataloged here.
# Ownership categories:
#   UI_WRITABLE     – written by UI thread, read by physics thread under lock
#   PHYSICS_WRITABLE – written by physics thread, read by UI thread
#   BOTH_RW         – coordination flags read/written by both threads
#   INTERNAL        – implementation details not part of the public contract
#
# The dict value is the ownership string.  Tests verify that every __init__
# attribute has an entry, so adding a new field without registering it will
# cause a test failure.
# ---------------------------------------------------------------------------

_FIELD_REGISTRY: dict[str, str] = {
    # -- Internal bookkeeping --
    "lock": "INTERNAL",
    "_headless": "INTERNAL",
    "persistence": "INTERNAL",
    "_params_version": "INTERNAL",
    "_eval_target_sim_time": "INTERNAL",
    "_eval_accumulator": "INTERNAL",
    "_eval_done_event": "INTERNAL",
    "_eval_sim_start": "INTERNAL",

    # -- Snapshot-only derived fields (not direct SharedState attributes) --
    "speed_scale": "INTERNAL",
    "sim_paused": "INTERNAL",
    "params_version": "INTERNAL",

    # -- Simulation playback --
    "mode": "UI_WRITABLE",
    "reset_flag": "BOTH_RW",
    "preserve_camera_on_reset": "UI_WRITABLE",
    "xml_file": "UI_WRITABLE",
    "scenario_id": "UI_WRITABLE",
    "scenario_runtime_tuning": "UI_WRITABLE",
    "scenario_end_time_s": "UI_WRITABLE",
    "scenario_max_force_n": "UI_WRITABLE",
    "scenario_max_displacement_deg": "UI_WRITABLE",
    "gravity_scale": "UI_WRITABLE",

    # -- Sensor noise (legacy + component) --
    "sensor_noise_type": "UI_WRITABLE",
    "sensor_noise_scale": "UI_WRITABLE",
    "sensor_noise_master_enabled": "UI_WRITABLE",
    "sensor_noise_white_enabled": "UI_WRITABLE",
    "sensor_noise_pink_enabled": "UI_WRITABLE",
    "sensor_noise_quantization_enabled": "UI_WRITABLE",
    "sensor_noise_impulse_enabled": "UI_WRITABLE",
    "sensor_noise_white_scale": "UI_WRITABLE",
    "sensor_noise_pink_scale": "UI_WRITABLE",
    "sensor_noise_quantization_scale": "UI_WRITABLE",
    "sensor_noise_impulse_scale": "UI_WRITABLE",
    "object_noise_scale": "UI_WRITABLE",

    # -- Material --
    "grasped_object_material_preset": "UI_WRITABLE",
    "grasped_object_material_override_params": "UI_WRITABLE",
    "grasped_object_shape": "UI_WRITABLE",
    "grasped_object_size_preset": "UI_WRITABLE",
    "grasped_object_mass_kg": "UI_WRITABLE",
    "grasped_object_mesh": "UI_WRITABLE",

    # -- Controller IO / persistence --
    "save_name": "UI_WRITABLE",
    "loaded_configs": "UI_WRITABLE",
    "active_profile": "UI_WRITABLE",
    "loaded_schema_version": "UI_WRITABLE",
    "active_setup_recipe": "UI_WRITABLE",
    "setup_recipe_name": "UI_WRITABLE",

    # -- Controller settings --
    "controller_type": "UI_WRITABLE",
    "control_mode": "UI_WRITABLE",
    "force_command_mode": "UI_WRITABLE",
    "target_force": "UI_WRITABLE",
    "position_target": "UI_WRITABLE",
    "lift_target": "UI_WRITABLE",
    "lift_target_min": "UI_WRITABLE",
    "lift_target_max": "UI_WRITABLE",
    "xml_control_specs": "UI_WRITABLE",
    "xml_control_values": "UI_WRITABLE",
    "lift_control_name": "UI_WRITABLE",
    "sensor_model_overrides": "UI_WRITABLE",
    "sensor_model_strict_mode": "UI_WRITABLE",
    "sensor_sign_mode": "UI_WRITABLE",
    "sensor_sync_all_tips": "UI_WRITABLE",
    "controller_input_filter_enabled": "UI_WRITABLE",
    "pid_controller_input_filter_method": "UI_WRITABLE",
    "mpc_controller_input_filter_method": "UI_WRITABLE",
    "pid_controller_input_filter_alpha": "UI_WRITABLE",
    "mpc_controller_input_filter_alpha": "UI_WRITABLE",
    "pid_controller_input_filter_beta": "UI_WRITABLE",
    "mpc_controller_input_filter_beta": "UI_WRITABLE",
    "pid_controller_input_filter_gamma": "UI_WRITABLE",
    "mpc_controller_input_filter_gamma": "UI_WRITABLE",
    "pid_controller_sampling_rate_hz": "UI_WRITABLE",
    "mpc_controller_sampling_rate_hz": "UI_WRITABLE",
    "controller_input_filter_method": "UI_WRITABLE",
    "controller_input_filter_alpha": "UI_WRITABLE",
    "controller_input_filter_beta": "UI_WRITABLE",
    "controller_input_filter_gamma": "UI_WRITABLE",
    "controller_sampling_rate_hz": "UI_WRITABLE",

    # -- PID --
    "pid_kp": "UI_WRITABLE",
    "pid_ki": "UI_WRITABLE",
    "pid_kd": "UI_WRITABLE",
    "pid_kp_min": "UI_WRITABLE",
    "pid_kp_max": "UI_WRITABLE",
    "pid_ki_min": "UI_WRITABLE",
    "pid_ki_max": "UI_WRITABLE",
    "pid_kd_min": "UI_WRITABLE",
    "pid_kd_max": "UI_WRITABLE",

    # -- MPC --
    "mpc_q": "UI_WRITABLE",
    "mpc_r": "UI_WRITABLE",
    "mpc_lf": "UI_WRITABLE",
    "mpc_ld": "UI_WRITABLE",
    "mpc_horizon": "UI_WRITABLE",

    # -- Generic controller output constraints --
    "out_limit": "UI_WRITABLE",
    "max_vel": "UI_WRITABLE",
    "pre_contact_velocity_scale": "UI_WRITABLE",
    "sensor_saturation_limits_enabled": "UI_WRITABLE",

    # -- Topology --
    "topology_prox_weight": "UI_WRITABLE",
    "topology_dist_weight": "UI_WRITABLE",
    "topology_balance_gain": "UI_WRITABLE",
    "topology_cross_coupling": "UI_WRITABLE",

    # -- Render buffer --
    "render_w": "UI_WRITABLE",
    "render_h": "UI_WRITABLE",
    "headless_no_render": "UI_WRITABLE",
    "frame_buffer": "PHYSICS_WRITABLE",
    "frame_ready": "PHYSICS_WRITABLE",

    # -- Camera --
    "camera_mode": "UI_WRITABLE",
    "camera_id": "UI_WRITABLE",
    "camera_azimuth": "UI_WRITABLE",
    "camera_elevation": "UI_WRITABLE",
    "camera_distance": "UI_WRITABLE",
    "camera_lookat_x": "UI_WRITABLE",
    "camera_lookat_y": "UI_WRITABLE",
    "camera_lookat_z": "UI_WRITABLE",

    # -- Plot view controls --
    "plot_time_window": "UI_WRITABLE",
    "plot_full_history": "UI_WRITABLE",
    "plot_show_legends": "UI_WRITABLE",
    "plot_auto_pad_ratio": "UI_WRITABLE",
    "plot_layout_preset": "UI_WRITABLE",

    # -- Axis limits (dynamically generated for each PLOT_AXIS_KEYS entry) --
    "force_auto_ylim": "UI_WRITABLE",
    "force_y_min": "UI_WRITABLE",
    "force_y_max": "UI_WRITABLE",
    "adc_auto_ylim": "UI_WRITABLE",
    "adc_y_min": "UI_WRITABLE",
    "adc_y_max": "UI_WRITABLE",
    "torque_auto_ylim": "UI_WRITABLE",
    "torque_y_min": "UI_WRITABLE",
    "torque_y_max": "UI_WRITABLE",
    "diag_auto_ylim": "UI_WRITABLE",
    "diag_y_min": "UI_WRITABLE",
    "diag_y_max": "UI_WRITABLE",

    # -- Plot layout visibility --
    "show_force_plot": "UI_WRITABLE",
    "show_adc_plot": "UI_WRITABLE",
    "show_torque_plot": "UI_WRITABLE",
    "show_diag_plot": "UI_WRITABLE",
    "show_force_location_plot": "UI_WRITABLE",
    "show_optimization_evolution_plot": "UI_WRITABLE",
    "show_optimization_star_plot": "UI_WRITABLE",
    "plot_curve_visibility": "UI_WRITABLE",
    "plot_slot_assignments": "UI_WRITABLE",

    # -- Live plot / telemetry buffers (physics writes, UI reads) --
    "plot_data": "PHYSICS_WRITABLE",
    "plot_data_force_loc_channels": "BOTH_RW",
    "force_location_axis_x_lim": "BOTH_RW",
    "force_location_axis_y_lim": "BOTH_RW",
    "runtime_sample_queue": "BOTH_RW",
    "target_force_full_queue": "BOTH_RW",
    "plot_data_target_force_full_time": "BOTH_RW",
    "plot_data_target_force_full_value": "BOTH_RW",
    "runtime_sample_seq": "PHYSICS_WRITABLE",
    "runtime_sample_drop_count": "PHYSICS_WRITABLE",
    "runtime_perf_snapshot": "PHYSICS_WRITABLE",
    "tactile_channels": "PHYSICS_WRITABLE",
    "tactile_data": "PHYSICS_WRITABLE",
    "tactile_data_noisy": "PHYSICS_WRITABLE",
    "tactile_force_data": "PHYSICS_WRITABLE",
    "torque_channels": "PHYSICS_WRITABLE",
    "torque_data": "PHYSICS_WRITABLE",
    "debug_info": "PHYSICS_WRITABLE",
    "kinematic_snapshot": "PHYSICS_WRITABLE",

    # -- Optimization coordination --
    "optimization_running": "BOTH_RW",
    "optimization_stop_requested": "BOTH_RW",
    "optimization_preview_done": "BOTH_RW",
    "optimization_runtime_reset_event": "BOTH_RW",
    "optimization_debug_update_event": "BOTH_RW",
    "optimization_debug_update_seq": "BOTH_RW",
    "optimization_status": "BOTH_RW",
    "optimization_generation": "BOTH_RW",
    "optimization_total_generations": "BOTH_RW",
    "optimization_best_fitness": "BOTH_RW",
    "optimization_generation_duration_history": "BOTH_RW",
    "optimization_generation_history": "BOTH_RW",
    "optimization_best_history": "BOTH_RW",
    "optimization_batch_best_history": "BOTH_RW",
    "optimization_best_candidates": "BOTH_RW",
    "optimization_individual_index_history": "BOTH_RW",
    "optimization_individual_family_history": "BOTH_RW",
    "optimization_evolved_numeric_history": "BOTH_RW",
    "optimization_evolved_categorical_fraction_history": "BOTH_RW",
    "optimization_evolved_categorical_raw_history": "BOTH_RW",
    "optimization_per_family_stats": "BOTH_RW",
    "optimization_per_family_best_history": "BOTH_RW",
    "optimization_saved_result_name": "BOTH_RW",
    "optimization_preferences": "UI_WRITABLE",
    "optimization_speed_scale": "UI_WRITABLE",
    "optimization_render_decouple": "UI_WRITABLE",
    "optimization_render_max_fps": "UI_WRITABLE",
    "optimization_capture_frames": "UI_WRITABLE",
    "ui_target_fps": "UI_WRITABLE",
    "camera_render_max_fps": "UI_WRITABLE",
    "live_preview_enabled": "UI_WRITABLE",
}

_FIELD_OWNERSHIP_CATEGORIES = frozenset({"UI_WRITABLE", "PHYSICS_WRITABLE", "BOTH_RW", "INTERNAL"})


class SharedState:
    """Holds all user-adjustable runtime settings and live telemetry buffers.

    The object is intentionally stateful and long-lived. UI widgets write into
    this instance, and the physics thread consumes the same values each tick.

    Field ownership categories (see ``_FIELD_REGISTRY``):
        UI_WRITABLE      -- Written by UI thread, read by physics under lock.
        PHYSICS_WRITABLE -- Written by physics thread, read by UI for display.
        BOTH_RW          -- Coordination flags read/written by both threads.
        INTERNAL         -- Implementation details, not part of public contract.
    """

    def __init__(self, *, headless: bool = False) -> None:
        self.lock = _NoOpLock() if headless else threading.Lock()
        self._headless = headless
        self.persistence = PersistenceService(RUNTIME_PERSISTENCE_DIR, OPTIMIZATION_RESULTS_DIR)
        self._params_version = 0
        # Simulation playback
        self.mode = ui_defaults.DEFAULT_MODE
        self.reset_flag = False
        self.preserve_camera_on_reset = False
        self.xml_file = ui_defaults.DEFAULT_XML_FILE
        self.scenario_id = ui_defaults.DEFAULT_SCENARIO_ID
        self.scenario_runtime_tuning: dict[str, dict[str, float]] = {}
        self.scenario_end_time_s = float(getattr(ui_defaults, "DEFAULT_SCENARIO_END_TIME_S", 8.0))
        self.scenario_max_force_n = float(getattr(ui_defaults, "DEFAULT_SCENARIO_MAX_FORCE_N", 1.0))
        self.scenario_max_displacement_deg = float(
            getattr(ui_defaults, "DEFAULT_SCENARIO_MAX_DISPLACEMENT_DEG", 30.0)
        )
        self.gravity_scale = ui_defaults.DEFAULT_GRAVITY_SCALE
        self.sensor_noise_type = ui_defaults.DEFAULT_SENSOR_NOISE_TYPE
        self.sensor_noise_scale = ui_defaults.DEFAULT_SENSOR_NOISE_SCALE
        self.sensor_noise_master_enabled = bool(getattr(ui_defaults, "DEFAULT_SENSOR_NOISE_MASTER_ENABLED", False))
        self.sensor_noise_white_enabled = bool(ui_defaults.SENSOR_NOISE_COMPONENT_DEFAULT_ENABLED.get("white", False))
        self.sensor_noise_pink_enabled = bool(ui_defaults.SENSOR_NOISE_COMPONENT_DEFAULT_ENABLED.get("pink", False))
        self.sensor_noise_quantization_enabled = bool(ui_defaults.SENSOR_NOISE_COMPONENT_DEFAULT_ENABLED.get("quantization", False))
        self.sensor_noise_impulse_enabled = bool(ui_defaults.SENSOR_NOISE_COMPONENT_DEFAULT_ENABLED.get("impulse", False))
        self.sensor_noise_white_scale = float(ui_defaults.SENSOR_NOISE_COMPONENT_DEFAULT_SCALE.get("white", 0.0))
        self.sensor_noise_pink_scale = float(ui_defaults.SENSOR_NOISE_COMPONENT_DEFAULT_SCALE.get("pink", 0.0))
        self.sensor_noise_quantization_scale = float(ui_defaults.SENSOR_NOISE_COMPONENT_DEFAULT_SCALE.get("quantization", 0.0))
        self.sensor_noise_impulse_scale = float(ui_defaults.SENSOR_NOISE_COMPONENT_DEFAULT_SCALE.get("impulse", 0.0))
        self.object_noise_scale = ui_defaults.DEFAULT_OBJECT_NOISE_SCALE
        self.grasped_object_material_preset = str(
            getattr(ui_defaults, "DEFAULT_OBJECT_MATERIAL_PRESET", "balanced")
        )
        self.grasped_object_material_override_params = None
        self.grasped_object_shape = str(
            getattr(ui_defaults, "DEFAULT_OBJECT_SHAPE", "cube")
        )
        self.grasped_object_size_preset = str(
            getattr(ui_defaults, "DEFAULT_OBJECT_SIZE_PRESET", "medium")
        )
        self.grasped_object_mass_kg = float(
            getattr(ui_defaults, "DEFAULT_OBJECT_MASS_KG", 0.01)
        )
        self.grasped_object_mesh = str(
            getattr(ui_defaults, "DEFAULT_OBJECT_MESH", "")
        )

        # Controller IO
        self.save_name = ui_defaults.DEFAULT_CONTROLLER_CONFIG_NAME
        self.loaded_configs = [ui_defaults.DEFAULT_CONTROLLER_CONFIG_NAME]
        self.active_profile = ui_defaults.DEFAULT_CONTROLLER_CONFIG_FILENAME
        self.loaded_schema_version = CONTROLLER_CONFIG_SCHEMA_VERSION
        self.active_setup_recipe = ""
        self.setup_recipe_name = ui_defaults.DEFAULT_SETUP_RECIPE_NAME

        # Controller settings
        self.controller_type = ui_defaults.DEFAULT_CONTROLLER_TYPE
        self.control_mode = ui_defaults.DEFAULT_CONTROL_MODE
        self.force_command_mode = ui_defaults.DEFAULT_FORCE_COMMAND_MODE
        self.target_force = ui_defaults.DEFAULT_TARGET_FORCE
        self.position_target = ui_defaults.DEFAULT_POSITION_TARGET
        self.lift_target = ui_defaults.DEFAULT_LIFT_TARGET
        self.lift_target_min = ui_defaults.DEFAULT_LIFT_TARGET_MIN
        self.lift_target_max = ui_defaults.DEFAULT_LIFT_TARGET_MAX
        self.xml_control_specs: list[dict[str, Any]] = []
        self.xml_control_values: dict[str, Any] = {}
        self.lift_control_name = ""
        self.sensor_model_overrides: dict[str, dict[str, Any]] = {}
        self.sensor_model_strict_mode = bool(getattr(ui_defaults, "DEFAULT_SENSOR_MODEL_STRICT_MODE", False))
        self.sensor_sign_mode = ui_defaults.DEFAULT_SENSOR_SIGN_MODE
        self.sensor_sync_all_tips = ui_defaults.DEFAULT_SENSOR_SYNC_ALL_TIPS
        self.controller_input_filter_enabled = ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_ENABLED
        self.pid_controller_input_filter_method = ui_defaults.DEFAULT_PID_CONTROLLER_INPUT_FILTER_METHOD
        self.mpc_controller_input_filter_method = ui_defaults.DEFAULT_MPC_CONTROLLER_INPUT_FILTER_METHOD
        self.pid_controller_input_filter_alpha = ui_defaults.DEFAULT_PID_CONTROLLER_INPUT_FILTER_ALPHA
        self.mpc_controller_input_filter_alpha = ui_defaults.DEFAULT_MPC_CONTROLLER_INPUT_FILTER_ALPHA
        self.pid_controller_input_filter_beta = ui_defaults.DEFAULT_PID_CONTROLLER_INPUT_FILTER_BETA
        self.mpc_controller_input_filter_beta = ui_defaults.DEFAULT_MPC_CONTROLLER_INPUT_FILTER_BETA
        self.pid_controller_input_filter_gamma = ui_defaults.DEFAULT_PID_CONTROLLER_INPUT_FILTER_GAMMA
        self.mpc_controller_input_filter_gamma = ui_defaults.DEFAULT_MPC_CONTROLLER_INPUT_FILTER_GAMMA
        self.pid_controller_sampling_rate_hz = ui_defaults.DEFAULT_PID_CONTROLLER_SAMPLING_RATE_HZ
        self.mpc_controller_sampling_rate_hz = ui_defaults.DEFAULT_MPC_CONTROLLER_SAMPLING_RATE_HZ
        if str(self.controller_type) == "MPC":
            self.controller_input_filter_method = str(self.mpc_controller_input_filter_method)
            self.controller_input_filter_alpha = float(self.mpc_controller_input_filter_alpha)
            self.controller_input_filter_beta = float(self.mpc_controller_input_filter_beta)
            self.controller_input_filter_gamma = float(self.mpc_controller_input_filter_gamma)
            self.controller_sampling_rate_hz = float(self.mpc_controller_sampling_rate_hz)
        else:
            self.controller_input_filter_method = str(self.pid_controller_input_filter_method)
            self.controller_input_filter_alpha = float(self.pid_controller_input_filter_alpha)
            self.controller_input_filter_beta = float(self.pid_controller_input_filter_beta)
            self.controller_input_filter_gamma = float(self.pid_controller_input_filter_gamma)
            self.controller_sampling_rate_hz = float(self.pid_controller_sampling_rate_hz)

        # PID
        self.pid_kp = ui_defaults.DEFAULT_PID_KP
        self.pid_ki = ui_defaults.DEFAULT_PID_KI
        self.pid_kd = ui_defaults.DEFAULT_PID_KD
        self.pid_kp_min = ui_defaults.DEFAULT_PID_KP_MIN
        self.pid_kp_max = ui_defaults.DEFAULT_PID_KP_MAX
        self.pid_ki_min = ui_defaults.DEFAULT_PID_KI_MIN
        self.pid_ki_max = ui_defaults.DEFAULT_PID_KI_MAX
        self.pid_kd_min = ui_defaults.DEFAULT_PID_KD_MIN
        self.pid_kd_max = ui_defaults.DEFAULT_PID_KD_MAX

        # MPC
        self.mpc_q = ui_defaults.DEFAULT_MPC_Q
        self.mpc_r = ui_defaults.DEFAULT_MPC_R
        self.mpc_lf = ui_defaults.DEFAULT_MPC_LF
        self.mpc_ld = ui_defaults.DEFAULT_MPC_LD
        self.mpc_horizon = ui_defaults.DEFAULT_MPC_HORIZON

        # Generic controller output constraints
        self.out_limit = ui_defaults.DEFAULT_OUT_LIMIT
        self.max_vel = ui_defaults.DEFAULT_MAX_VEL
        self.pre_contact_velocity_scale = ui_defaults.DEFAULT_PRE_CONTACT_VELOCITY_SCALE
        self.sensor_saturation_limits_enabled = ui_defaults.DEFAULT_SENSOR_SATURATION_LIMITS_ENABLED

        # Topology-aware effort distribution across finger joints
        self.topology_prox_weight = ui_defaults.DEFAULT_TOPOLOGY_PROX_WEIGHT
        self.topology_dist_weight = ui_defaults.DEFAULT_TOPOLOGY_DIST_WEIGHT
        self.topology_balance_gain = ui_defaults.DEFAULT_TOPOLOGY_BALANCE_GAIN
        self.topology_cross_coupling = ui_defaults.DEFAULT_TOPOLOGY_CROSS_COUPLING

        # Render Buffer for UI
        self.render_w = ui_defaults.DEFAULT_RENDER_W
        self.render_h = ui_defaults.DEFAULT_RENDER_H
        self.headless_no_render = False
        self.frame_buffer = None
        self.frame_ready = False
        self.ui_target_fps = ui_defaults.DEFAULT_UI_TARGET_FPS
        self.camera_render_max_fps = ui_defaults.DEFAULT_CAMERA_RENDER_MAX_FPS
        self.live_preview_enabled = ui_defaults.DEFAULT_LIVE_PREVIEW_ENABLED

        # Camera settings for MuJoCo preview
        self.camera_mode = ui_defaults.DEFAULT_CAMERA_MODE
        self.camera_id = ui_defaults.DEFAULT_CAMERA_ID
        self.camera_azimuth = ui_defaults.DEFAULT_CAMERA_AZIMUTH
        self.camera_elevation = ui_defaults.DEFAULT_CAMERA_ELEVATION
        self.camera_distance = ui_defaults.DEFAULT_CAMERA_DISTANCE
        self.camera_lookat_x = ui_defaults.DEFAULT_CAMERA_LOOKAT_X
        self.camera_lookat_y = ui_defaults.DEFAULT_CAMERA_LOOKAT_Y
        self.camera_lookat_z = ui_defaults.DEFAULT_CAMERA_LOOKAT_Z

        # Plot view controls
        self.plot_time_window = ui_defaults.DEFAULT_PLOT_TIME_WINDOW
        self.plot_full_history = ui_defaults.DEFAULT_PLOT_FULL_HISTORY
        self.plot_show_legends = ui_defaults.DEFAULT_PLOT_SHOW_LEGENDS
        self.plot_auto_pad_ratio = ui_defaults.DEFAULT_PLOT_AUTO_PAD_RATIO
        self.plot_layout_preset = ui_defaults.DEFAULT_PLOT_LAYOUT_PRESET
        self._set_default_axis_limits()

        # Plot layout visibility
        self.show_force_plot = ui_defaults.DEFAULT_SHOW_FORCE_PLOT
        self.show_adc_plot = ui_defaults.DEFAULT_SHOW_ADC_PLOT
        self.show_torque_plot = ui_defaults.DEFAULT_SHOW_TORQUE_PLOT
        self.show_diag_plot = ui_defaults.DEFAULT_SHOW_DIAG_PLOT
        self.show_force_location_plot = ui_defaults.DEFAULT_SHOW_FORCE_LOCATION_PLOT
        self.show_optimization_evolution_plot = bool(getattr(ui_defaults, "DEFAULT_SHOW_OPTIMIZATION_EVOLUTION_PLOT", False))
        self.show_optimization_star_plot = bool(getattr(ui_defaults, "DEFAULT_SHOW_OPTIMIZATION_STAR_PLOT", False))
        self.plot_curve_visibility: dict[str, bool] = {}
        self.plot_slot_assignments = dict(ui_defaults.DEFAULT_PLOT_SLOT_ASSIGNMENTS)

        # Live Plot Buffers
        self.plot_data: dict[str, collections.deque[float]] = {
            k: collections.deque(maxlen=PLOT_HISTORY_MAX_POINTS)
            for k in [
                "time", "target_force", "meas_force",
                "force_filtered", "force_raw_aggregate", "force_raw_peak", "force_ideal",
                "ctrl_error", "ctrl_total", "ctrl_p", "ctrl_i", "ctrl_d"
            ]
        }
        # Per-channel force-location buffers populated lazily by the UI drain.
        # Structure: { channel_name: {"x": deque, "y": deque, "force": deque,
        #              "ideal_force": deque, "depth": deque} }.
        # NaN entries break trail continuity when a channel has no contact this step.
        self.plot_data_force_loc_channels: dict[str, dict[str, collections.deque[float]]] = {}
        # Geometry-derived axis bounds for the unwrapped tip surface plot.
        # Recomputed when the active sensor profile changes.
        self.force_location_axis_x_lim: tuple[float, float] = (-0.02, 0.02)
        self.force_location_axis_y_lim: tuple[float, float] = (-0.02, 0.02)
        # Physics thread publishes compact samples here; UI thread drains and
        # materializes plot buffers to reduce lock contention between threads.
        self.runtime_sample_queue: collections.deque[dict[str, Any]] = collections.deque(maxlen=RUNTIME_SAMPLE_QUEUE_MAXLEN)
        # Dedicated full-resolution target force queue — always appended to by
        # the physics thread (no publish-stride gating) so the UI can plot the
        # exact target force at every sim batch.
        self.target_force_full_queue: collections.deque[tuple[float, float]] = collections.deque(maxlen=RUNTIME_SAMPLE_QUEUE_MAXLEN * 4)
        self.plot_data_target_force_full_time: collections.deque[float] = collections.deque(maxlen=PLOT_HISTORY_MAX_POINTS)
        self.plot_data_target_force_full_value: collections.deque[float] = collections.deque(maxlen=PLOT_HISTORY_MAX_POINTS)
        self.runtime_sample_seq = 0
        self.runtime_sample_drop_count = 0
        self.runtime_perf_snapshot: dict[str, Any] = {}
        self.tactile_channels: list[str] = []
        self.tactile_data: dict[str, Any] = {}
        self.tactile_data_noisy: dict[str, Any] = {}
        self.tactile_force_data: dict[str, Any] = {}
        self.torque_channels: list[str] = []
        self.torque_data: dict[str, Any] = {}
        self.debug_info: dict[str, Any] = {}
        self.kinematic_snapshot: dict[str, Any] = {}

        # Event-driven evaluation signaling (physics thread → optimization)
        self._eval_target_sim_time: float | None = None
        self._eval_accumulator: Any = None
        self._eval_done_event: Any = None
        self._eval_sim_start: float | None = None

        # Optimization runtime and history
        self.optimization_running = False
        self.optimization_stop_requested = False
        self.optimization_preview_done = False
        self.optimization_runtime_reset_event = threading.Event()
        self.optimization_runtime_reset_event.set()
        self.optimization_debug_update_event = threading.Event()
        self.optimization_debug_update_seq = 0
        self.optimization_status = "idle"
        self.optimization_generation = 0
        self.optimization_total_generations = 0
        self.optimization_best_fitness = float("-inf")
        self.optimization_generation_duration_history: collections.deque[float] = collections.deque(maxlen=OPTIMIZATION_HISTORY_MAX_POINTS)
        self.optimization_generation_history: collections.deque[float] = collections.deque(maxlen=OPTIMIZATION_HISTORY_MAX_POINTS)
        self.optimization_best_history: collections.deque[float] = collections.deque(maxlen=OPTIMIZATION_HISTORY_MAX_POINTS)
        self.optimization_batch_best_history: collections.deque[float] = collections.deque(maxlen=OPTIMIZATION_HISTORY_MAX_POINTS)
        self.optimization_best_candidates: list[dict[str, Any]] = []
        self.optimization_individual_index_history: collections.deque[int] = collections.deque(maxlen=OPTIMIZATION_HISTORY_MAX_POINTS)
        self.optimization_individual_family_history: collections.deque[str] = collections.deque(maxlen=OPTIMIZATION_HISTORY_MAX_POINTS)
        self.optimization_evolved_numeric_history: dict[str, collections.deque[float]] = {}
        self.optimization_evolved_categorical_fraction_history: dict[str, collections.deque[float]] = {}
        self.optimization_evolved_categorical_raw_history: dict[str, collections.deque[str]] = {}
        self.optimization_per_family_stats: dict[str, dict] = {}
        self.optimization_per_family_best_history: dict[str, collections.deque] = {}
        self.optimization_saved_result_name = ""
        self.optimization_preferences: dict[str, Any] = {}
        self.optimization_speed_scale = float(ui_defaults.DEFAULT_OPTIMIZATION_RUNTIME_SPEED_SCALE)
        self.optimization_render_decouple = bool(
            getattr(ui_defaults, "DEFAULT_OPTIMIZATION_RENDER_DECOUPLE", True)
        )
        self.optimization_render_max_fps = float(
            getattr(ui_defaults, "DEFAULT_OPTIMIZATION_RENDER_MAX_FPS", 20.0)
        )
        self.optimization_capture_frames = bool(
            getattr(ui_defaults, "DEFAULT_OPTIMIZATION_CAPTURE_FRAMES", False)
        )

        self.load_plot_preferences()
        self.load_sensor_preferences()
        self.load_optimization_preferences()

    def _set_default_axis_limits(self) -> None:
        for axis_key in PLOT_AXIS_KEYS:
            upper = axis_key.upper()
            setattr(self, f"{axis_key}_auto_ylim", bool(getattr(ui_defaults, f"DEFAULT_{upper}_AUTO_YLIM")))
            setattr(self, f"{axis_key}_y_min", float(getattr(ui_defaults, f"DEFAULT_{upper}_Y_MIN")))
            setattr(self, f"{axis_key}_y_max", float(getattr(ui_defaults, f"DEFAULT_{upper}_Y_MAX")))

    def _bump_params_version(self) -> None:
        """Increment controller params version counter (call under lock)."""
        self._params_version += 1

    def start_eval(self, target_sim_time: float, accumulator: object, done_event: object) -> None:
        """Install evaluation target for physics thread to check."""
        with self.lock:
            self._eval_target_sim_time = float(target_sim_time)
            self._eval_accumulator = accumulator
            self._eval_done_event = done_event
            self._eval_sim_start = None

    def clear_eval(self) -> None:
        """Clear evaluation state after collection."""
        with self.lock:
            self._eval_target_sim_time = None
            self._eval_accumulator = None
            self._eval_done_event = None
            self._eval_sim_start = None

    def check_eval_target(self, current_sim_time: float) -> tuple[object, bool]:
        """Check if eval target reached. Returns (accumulator, reached).

        Called from the physics thread hot path while optimization/session
        control may concurrently install or clear eval targets from another
        thread.
        """
        with self.lock:
            target = self._eval_target_sim_time
            if target is None:
                return None, False
            if self._eval_sim_start is None:
                self._eval_sim_start = current_sim_time
            elapsed = current_sim_time - self._eval_sim_start
            if elapsed >= target:
                return self._eval_accumulator, True
            return self._eval_accumulator, False

    def snapshot(self) -> PhysicsStateSnapshot:
        """Read all physics-relevant fields under a single lock acquisition."""
        with self.lock:
            return PhysicsStateSnapshot(
                speed_scale=float(getattr(self, "optimization_speed_scale", 1.0)),
                optimization_running=bool(self.optimization_running),
                optimization_stop_requested=bool(self.optimization_stop_requested),
                optimization_preview_done=bool(getattr(self, "optimization_preview_done", False)),
                controller_type=str(self.controller_type),
                mpc_horizon=int(self.mpc_horizon),
                mpc_q=float(self.mpc_q),
                mpc_r=float(self.mpc_r),
                mpc_lf=float(self.mpc_lf),
                mpc_ld=float(self.mpc_ld),
                target_force=float(self.target_force),
                pid_kp=float(self.pid_kp),
                pid_ki=float(self.pid_ki),
                pid_kd=float(self.pid_kd),
                out_limit=float(self.out_limit),
                max_vel=float(self.max_vel),
                pre_contact_velocity_scale=float(self.pre_contact_velocity_scale),
                sensor_model_overrides=dict(self.sensor_model_overrides or {}),
                sensor_model_strict_mode=bool(self.sensor_model_strict_mode),
                sensor_sign_mode=str(self.sensor_sign_mode),
                sensor_sync_all_tips=bool(self.sensor_sync_all_tips),
                sensor_noise_master_enabled=bool(self.sensor_noise_master_enabled),
                sensor_noise_white_enabled=bool(self.sensor_noise_white_enabled),
                sensor_noise_pink_enabled=bool(self.sensor_noise_pink_enabled),
                sensor_noise_quantization_enabled=bool(self.sensor_noise_quantization_enabled),
                sensor_noise_impulse_enabled=bool(self.sensor_noise_impulse_enabled),
                sensor_noise_white_scale=float(self.sensor_noise_white_scale),
                sensor_noise_pink_scale=float(self.sensor_noise_pink_scale),
                sensor_noise_quantization_scale=float(self.sensor_noise_quantization_scale),
                sensor_noise_impulse_scale=float(self.sensor_noise_impulse_scale),
                sensor_saturation_limits_enabled=bool(self.sensor_saturation_limits_enabled),
                optimization_speed_scale=float(self.optimization_speed_scale),
                sim_paused=bool(getattr(self, "mode", "run") != "run"),
                reset_flag=bool(self.reset_flag),
                mode=str(self.mode),
                controller_input_filter_enabled=bool(self.controller_input_filter_enabled),
                controller_input_filter_method=str(self.controller_input_filter_method),
                controller_input_filter_alpha=float(self.controller_input_filter_alpha),
                controller_input_filter_beta=float(self.controller_input_filter_beta),
                controller_input_filter_gamma=float(self.controller_input_filter_gamma),
                controller_sampling_rate_hz=float(self.controller_sampling_rate_hz),
                control_mode=str(self.control_mode),
                force_command_mode=str(self.force_command_mode),
                topology_prox_weight=float(self.topology_prox_weight),
                topology_dist_weight=float(self.topology_dist_weight),
                topology_balance_gain=float(self.topology_balance_gain),
                topology_cross_coupling=float(self.topology_cross_coupling),
                position_target=float(self.position_target),
                lift_target=float(self.lift_target),
                xml_control_values=dict(self.xml_control_values or {}),
                scenario_id=str(self.scenario_id),
                scenario_end_time_s=float(self.scenario_end_time_s),
                scenario_max_force_n=float(self.scenario_max_force_n),
                scenario_max_displacement_deg=float(
                    getattr(self, "scenario_max_displacement_deg", 30.0)
                ),
                gravity_scale=float(self.gravity_scale),
                grasped_object_material_preset=str(self.grasped_object_material_preset),
                grasped_object_material_override_params=self.grasped_object_material_override_params,
                grasped_object_shape=str(self.grasped_object_shape),
                grasped_object_size_preset=str(self.grasped_object_size_preset),
                grasped_object_mass_kg=float(self.grasped_object_mass_kg),
                grasped_object_mesh=str(self.grasped_object_mesh),
                headless_no_render=bool(self.headless_no_render),
                render_w=int(self.render_w),
                render_h=int(self.render_h),
                camera_mode=str(self.camera_mode),
                camera_id=int(self.camera_id),
                xml_file=str(self.xml_file),
                preserve_camera_on_reset=bool(self.preserve_camera_on_reset),
                params_version=int(self._params_version),
            )

    def _axis_limits_payload(self) -> dict:
        payload: dict[str, bool | float] = {}
        for axis_key in PLOT_AXIS_KEYS:
            payload[f"{axis_key}_auto_ylim"] = bool(getattr(self, f"{axis_key}_auto_ylim", True))
            payload[f"{axis_key}_y_min"] = float(getattr(self, f"{axis_key}_y_min", 0.0))
            payload[f"{axis_key}_y_max"] = float(getattr(self, f"{axis_key}_y_max", 1.0))
        return payload

    def _load_axis_limits_from_payload(self, data: dict) -> None:
        for axis_key in PLOT_AXIS_KEYS:
            upper = axis_key.upper()
            auto_default = bool(getattr(ui_defaults, f"DEFAULT_{upper}_AUTO_YLIM"))
            y_min_default = float(getattr(ui_defaults, f"DEFAULT_{upper}_Y_MIN"))
            y_max_default = float(getattr(ui_defaults, f"DEFAULT_{upper}_Y_MAX"))

            setattr(self, f"{axis_key}_auto_ylim", bool(data.get(f"{axis_key}_auto_ylim", auto_default)))

            try:
                y_min = float(data.get(f"{axis_key}_y_min", y_min_default))
            except (TypeError, ValueError):
                y_min = y_min_default
            try:
                y_max = float(data.get(f"{axis_key}_y_max", y_max_default))
            except (TypeError, ValueError):
                y_max = y_max_default

            setattr(self, f"{axis_key}_y_min", y_min)
            setattr(self, f"{axis_key}_y_max", y_max)

    @staticmethod
    def _last_profile_path():
        """Return path to the file storing the last-used controller profile."""
        return PersistenceService(RUNTIME_PERSISTENCE_DIR, OPTIMIZATION_RESULTS_DIR).last_profile_path()

    @staticmethod
    def _plot_preferences_path():
        """Return path to the persistent UI plot-preferences file."""
        return PersistenceService(RUNTIME_PERSISTENCE_DIR, OPTIMIZATION_RESULTS_DIR).plot_preferences_path()

    @staticmethod
    def _sensor_preferences_path():
        """Return path to the persistent sensor-selector preferences file."""
        return PersistenceService(RUNTIME_PERSISTENCE_DIR, OPTIMIZATION_RESULTS_DIR).sensor_preferences_path()

    @staticmethod
    def _optimization_results_dir():
        """Return the optimization-result directory, creating it if needed."""
        return PersistenceService(RUNTIME_PERSISTENCE_DIR, OPTIMIZATION_RESULTS_DIR).optimization_results_dir()

    @staticmethod
    def _optimization_preferences_path():
        """Return path to the persistent optimization-preferences file."""
        return PersistenceService(RUNTIME_PERSISTENCE_DIR, OPTIMIZATION_RESULTS_DIR).optimization_preferences_path()

    @staticmethod
    def _last_xml_path():
        """Return path to the file storing the last-used robot XML."""
        return PersistenceService(RUNTIME_PERSISTENCE_DIR, OPTIMIZATION_RESULTS_DIR).last_xml_path()

    @staticmethod
    def _setup_recipe_dir():
        """Return the setup-recipe directory, creating it if needed."""
        return PersistenceService(RUNTIME_PERSISTENCE_DIR, OPTIMIZATION_RESULTS_DIR).setup_recipe_dir()

    @classmethod
    def _last_setup_recipe_path(cls):
        """Return path to the file storing the last-used setup recipe."""
        return PersistenceService(RUNTIME_PERSISTENCE_DIR, OPTIMIZATION_RESULTS_DIR).last_setup_recipe_path()

    @staticmethod
    def _normalize_setup_recipe_name(name):
        """Normalize recipe name to a non-empty ``.json`` filename."""
        return PersistenceService.normalize_setup_recipe_name(name)

    @classmethod
    def is_protected_setup_recipe_name(cls, name):
        """Check whether is protected setup recipe name."""
        return PersistenceService.is_protected_setup_recipe_name(name)

    @staticmethod
    def _normalize_controller_config_name(name):
        """Normalize profile name to a non-empty `.json` filename."""
        return PersistenceService.normalize_controller_config_name(name)

    @classmethod
    def is_protected_controller_config_name(cls, name):
        """Check whether a config is protected from overwrite/delete actions."""
        return PersistenceService.is_protected_controller_config_name(name)

    @staticmethod
    def _write_json(path: Path, payload: dict):
        """Best-effort JSON write helper used for lightweight metadata files."""
        return PersistenceService.write_json(path, payload)

    @staticmethod
    def _normalize_float_for_json(value: float) -> float:
        """Round-trip floats into stable, human-readable persisted values."""
        return PersistenceService.normalize_float_for_json(value)

    @classmethod
    def _normalize_persisted_json(cls, value):
        """Recursively normalize persisted JSON values to reduce float noise."""
        return PersistenceService.normalize_persisted_json(value)

    @staticmethod
    def _read_json_field(path: Path, field: str):
        """Read one string field from a JSON file; return `None` on failure."""
        return PersistenceService.read_json_field(path, field)

    def _set_last_used_profile(self, profile_name):
        """Persist the active controller profile name for next app startup."""
        if not profile_name:
            return
        name = self.persistence.write_last_used_profile(profile_name)
        if name:
            self.active_profile = name

    def set_last_used_xml(self, xml_rel_path):
        """Persist the active XML relative path for next app startup."""
        self.persistence.write_last_used_xml(xml_rel_path)

    @classmethod
    def get_last_used_profile(cls):
        """Return the last-used controller profile filename, if available."""
        return PersistenceService(RUNTIME_PERSISTENCE_DIR, OPTIMIZATION_RESULTS_DIR).get_last_used_profile()

    @classmethod
    def get_last_used_xml(cls):
        """Return the last-used XML path, if available."""
        return PersistenceService(RUNTIME_PERSISTENCE_DIR, OPTIMIZATION_RESULTS_DIR).get_last_used_xml()

    def _set_last_used_setup_recipe(self, recipe_name):
        """Persist the active setup-recipe filename for next app startup."""
        if not recipe_name:
            return
        name = self.persistence.write_last_used_setup_recipe(recipe_name)
        if name:
            self.active_setup_recipe = name

    @classmethod
    def get_last_used_setup_recipe(cls):
        """Return the last-used setup recipe filename, if available."""
        return PersistenceService(RUNTIME_PERSISTENCE_DIR, OPTIMIZATION_RESULTS_DIR).get_last_used_setup_recipe()

    @classmethod
    def get_saved_setup_recipes(cls):
        """List saved setup recipe files from the recipe directory."""
        return PersistenceService(RUNTIME_PERSISTENCE_DIR, OPTIMIZATION_RESULTS_DIR).get_saved_setup_recipes()

    def load_plot_preferences(self) -> None:
        """Load persistent UI plot preferences (best-effort)."""
        data = self.persistence.read_plot_preferences()
        if data is None:
            return

        raw_curve_visibility = data.get("plot_curve_visibility", {})
        if isinstance(raw_curve_visibility, dict):
            parsed = {}
            for key, value in raw_curve_visibility.items():
                if not isinstance(key, str):
                    continue
                parsed[str(key)] = bool(value)
            with self.lock:
                self.plot_curve_visibility = parsed

        loaded_slots = data.get("plot_slot_assignments", None)
        if isinstance(loaded_slots, dict):
            merged = dict(ui_defaults.DEFAULT_PLOT_SLOT_ASSIGNMENTS)
            for slot_key in ui_defaults.PLOT_SLOT_KEYS:
                value = loaded_slots.get(slot_key, merged.get(slot_key))
                if isinstance(value, str) and value:
                    merged[slot_key] = str(value)
            with self.lock:
                self.plot_slot_assignments = merged

        # -- Scalar plot fields --
        with self.lock:
            # Plot view controls
            if "plot_time_window" in data:
                try:
                    self.plot_time_window = float(data["plot_time_window"])
                except (TypeError, ValueError):
                    pass
            if "plot_full_history" in data:
                self.plot_full_history = bool(data["plot_full_history"])
            if "plot_show_legends" in data:
                self.plot_show_legends = bool(data["plot_show_legends"])
            if "plot_auto_pad_ratio" in data:
                try:
                    val = float(data["plot_auto_pad_ratio"])
                    self.plot_auto_pad_ratio = max(
                        ui_defaults.PLOT_AUTO_PAD_RATIO_MIN,
                        min(ui_defaults.PLOT_AUTO_PAD_RATIO_MAX, val),
                    )
                except (TypeError, ValueError):
                    pass
            if "plot_layout_preset" in data:
                raw_preset = str(data["plot_layout_preset"])
                if raw_preset in ui_defaults.PLOT_LAYOUT_PRESETS:
                    self.plot_layout_preset = raw_preset

            # Plot visibility flags
            _bool_fields = (
                "show_force_plot",
                "show_adc_plot",
                "show_torque_plot",
                "show_diag_plot",
                "show_force_location_plot",
                "show_optimization_evolution_plot",
                "show_optimization_star_plot",
            )
            for field in _bool_fields:
                if field in data:
                    setattr(self, field, bool(data[field]))

            # Per-axis limits
            _axis_keys = ("force", "adc", "torque", "diag")
            for axis in _axis_keys:
                auto_key = f"{axis}_auto_ylim"
                min_key = f"{axis}_y_min"
                max_key = f"{axis}_y_max"
                if auto_key in data:
                    setattr(self, auto_key, bool(data[auto_key]))
                if min_key in data:
                    try:
                        setattr(self, min_key, float(data[min_key]))
                    except (TypeError, ValueError):
                        pass
                if max_key in data:
                    try:
                        setattr(self, max_key, float(data[max_key]))
                    except (TypeError, ValueError):
                        pass

            # UI performance fields
            if "ui_target_fps" in data:
                try:
                    val = float(data["ui_target_fps"])
                    self.ui_target_fps = max(
                        ui_defaults.UI_TARGET_FPS_MIN,
                        min(ui_defaults.UI_TARGET_FPS_MAX, val),
                    )
                except (TypeError, ValueError):
                    pass
            if "camera_render_max_fps" in data:
                try:
                    val = float(data["camera_render_max_fps"])
                    self.camera_render_max_fps = max(
                        ui_defaults.CAMERA_RENDER_MAX_FPS_MIN,
                        min(ui_defaults.CAMERA_RENDER_MAX_FPS_MAX, val),
                    )
                except (TypeError, ValueError):
                    pass
            if "live_preview_enabled" in data:
                self.live_preview_enabled = bool(data["live_preview_enabled"])

            # Camera fields
            _camera_float_fields = (
                "camera_azimuth",
                "camera_elevation",
                "camera_distance",
                "camera_lookat_x",
                "camera_lookat_y",
                "camera_lookat_z",
            )
            for field in _camera_float_fields:
                if field in data:
                    try:
                        setattr(self, field, float(data[field]))
                    except (TypeError, ValueError):
                        pass

    def save_plot_preferences(self) -> bool:
        """Persist UI plot preferences so they survive restarts."""
        payload = self.plot_preferences_payload()
        return self.persistence.write_plot_preferences(payload)

    def plot_preferences_payload(self) -> dict:
        """Build the canonical plot-preferences payload for persistence/recipes."""

        with self.lock:
            return {
                "schema_version": PLOT_PREFERENCES_SCHEMA_VERSION,
                # -- Plot view controls --
                "plot_time_window": float(getattr(self, "plot_time_window", ui_defaults.DEFAULT_PLOT_TIME_WINDOW)),
                "plot_full_history": bool(getattr(self, "plot_full_history", ui_defaults.DEFAULT_PLOT_FULL_HISTORY)),
                "plot_show_legends": bool(getattr(self, "plot_show_legends", ui_defaults.DEFAULT_PLOT_SHOW_LEGENDS)),
                "plot_auto_pad_ratio": float(getattr(self, "plot_auto_pad_ratio", ui_defaults.DEFAULT_PLOT_AUTO_PAD_RATIO)),
                "plot_layout_preset": str(getattr(self, "plot_layout_preset", ui_defaults.DEFAULT_PLOT_LAYOUT_PRESET)),
                # -- Plot visibility --
                "show_force_plot": bool(getattr(self, "show_force_plot", ui_defaults.DEFAULT_SHOW_FORCE_PLOT)),
                "show_adc_plot": bool(getattr(self, "show_adc_plot", ui_defaults.DEFAULT_SHOW_ADC_PLOT)),
                "show_torque_plot": bool(getattr(self, "show_torque_plot", ui_defaults.DEFAULT_SHOW_TORQUE_PLOT)),
                "show_diag_plot": bool(getattr(self, "show_diag_plot", ui_defaults.DEFAULT_SHOW_DIAG_PLOT)),
                "show_force_location_plot": bool(getattr(self, "show_force_location_plot", ui_defaults.DEFAULT_SHOW_FORCE_LOCATION_PLOT)),
                "show_optimization_evolution_plot": bool(getattr(self, "show_optimization_evolution_plot", ui_defaults.DEFAULT_SHOW_OPTIMIZATION_EVOLUTION_PLOT)),
                "show_optimization_star_plot": bool(getattr(self, "show_optimization_star_plot", ui_defaults.DEFAULT_SHOW_OPTIMIZATION_STAR_PLOT)),
                # -- Per-axis limits --
                "force_auto_ylim": bool(getattr(self, "force_auto_ylim", ui_defaults.DEFAULT_FORCE_AUTO_YLIM)),
                "force_y_min": float(getattr(self, "force_y_min", ui_defaults.DEFAULT_FORCE_Y_MIN)),
                "force_y_max": float(getattr(self, "force_y_max", ui_defaults.DEFAULT_FORCE_Y_MAX)),
                "adc_auto_ylim": bool(getattr(self, "adc_auto_ylim", ui_defaults.DEFAULT_ADC_AUTO_YLIM)),
                "adc_y_min": float(getattr(self, "adc_y_min", ui_defaults.DEFAULT_ADC_Y_MIN)),
                "adc_y_max": float(getattr(self, "adc_y_max", ui_defaults.DEFAULT_ADC_Y_MAX)),
                "torque_auto_ylim": bool(getattr(self, "torque_auto_ylim", ui_defaults.DEFAULT_TORQUE_AUTO_YLIM)),
                "torque_y_min": float(getattr(self, "torque_y_min", ui_defaults.DEFAULT_TORQUE_Y_MIN)),
                "torque_y_max": float(getattr(self, "torque_y_max", ui_defaults.DEFAULT_TORQUE_Y_MAX)),
                "diag_auto_ylim": bool(getattr(self, "diag_auto_ylim", ui_defaults.DEFAULT_DIAG_AUTO_YLIM)),
                "diag_y_min": float(getattr(self, "diag_y_min", ui_defaults.DEFAULT_DIAG_Y_MIN)),
                "diag_y_max": float(getattr(self, "diag_y_max", ui_defaults.DEFAULT_DIAG_Y_MAX)),
                # -- Curve/slot assignments --
                "plot_curve_visibility": {
                    str(key): bool(value)
                    for key, value in dict(getattr(self, "plot_curve_visibility", {}) or {}).items()
                    if isinstance(key, str)
                },
                "plot_slot_assignments": {
                    str(slot): str(plot_key)
                    for slot, plot_key in dict(getattr(self, "plot_slot_assignments", {}) or {}).items()
                    if isinstance(slot, str)
                },
                # -- UI performance --
                "ui_target_fps": float(getattr(self, "ui_target_fps", ui_defaults.DEFAULT_UI_TARGET_FPS)),
                "camera_render_max_fps": float(getattr(self, "camera_render_max_fps", ui_defaults.DEFAULT_CAMERA_RENDER_MAX_FPS)),
                "live_preview_enabled": bool(getattr(self, "live_preview_enabled", ui_defaults.DEFAULT_LIVE_PREVIEW_ENABLED)),
                # -- Camera --
                "camera_azimuth": float(getattr(self, "camera_azimuth", ui_defaults.DEFAULT_CAMERA_AZIMUTH)),
                "camera_elevation": float(getattr(self, "camera_elevation", ui_defaults.DEFAULT_CAMERA_ELEVATION)),
                "camera_distance": float(getattr(self, "camera_distance", ui_defaults.DEFAULT_CAMERA_DISTANCE)),
                "camera_lookat_x": float(getattr(self, "camera_lookat_x", ui_defaults.DEFAULT_CAMERA_LOOKAT_X)),
                "camera_lookat_y": float(getattr(self, "camera_lookat_y", ui_defaults.DEFAULT_CAMERA_LOOKAT_Y)),
                "camera_lookat_z": float(getattr(self, "camera_lookat_z", ui_defaults.DEFAULT_CAMERA_LOOKAT_Z)),
            }

    def load_sensor_preferences(self) -> None:
        """Load persistent sensor-selector preferences (best-effort)."""
        data = self.persistence.read_sensor_preferences()
        if data is None:
            return

        raw_overrides = data.get("sensor_model_overrides", {})
        parsed_overrides = {}
        if isinstance(raw_overrides, dict):
            for sensor_name, cfg in raw_overrides.items():
                if not isinstance(sensor_name, str) or not isinstance(cfg, dict):
                    continue
                model_name = str(cfg.get("model", "") or "").strip()
                if not model_name:
                    continue
                try:
                    channel_idx = int(cfg.get("channel", 0))
                except (TypeError, ValueError):
                    channel_idx = 0
                extra_cfg = {k: v for k, v in cfg.items() if k not in {"model", "channel"}}
                raw_tip_body = extra_cfg.pop("tip_body", extra_cfg.pop("tip_body_type", None))
                if raw_tip_body is not None:
                    extra_cfg["tip_body"] = sensor_defaults.canonical_tip_body_type(raw_tip_body)
                parsed_overrides[str(sensor_name)] = {
                    "model": model_name,
                    "channel": max(0, channel_idx),
                    **extra_cfg,
                }

        with self.lock:
            self.sensor_model_overrides = parsed_overrides
            raw_tuning_map = data.get("scenario_runtime_tuning", {})
            parsed_tuning_map = {}
            if isinstance(raw_tuning_map, dict):
                for scenario_key, tuning in raw_tuning_map.items():
                    scenario_id = str(scenario_key or "").strip()
                    if not scenario_id or not isinstance(tuning, dict):
                        continue
                    item = {}
                    if "max_force_n" in tuning:
                        try:
                            parsed_force = float(tuning.get("max_force_n", getattr(ui_defaults, "DEFAULT_SCENARIO_MAX_FORCE_N", 1.0)))
                        except (TypeError, ValueError):
                            parsed_force = float(getattr(ui_defaults, "DEFAULT_SCENARIO_MAX_FORCE_N", 1.0))
                        item["max_force_n"] = float(
                            max(
                                float(getattr(ui_defaults, "SCENARIO_MAX_FORCE_MIN_N", 0.05)),
                                min(float(getattr(ui_defaults, "SCENARIO_MAX_FORCE_MAX_N", 25.0)), parsed_force),
                            )
                        )
                    if "end_time_s" in tuning:
                        try:
                            parsed_end = float(tuning.get("end_time_s", getattr(ui_defaults, "DEFAULT_SCENARIO_END_TIME_S", 8.0)))
                        except (TypeError, ValueError):
                            parsed_end = float(getattr(ui_defaults, "DEFAULT_SCENARIO_END_TIME_S", 8.0))
                        item["end_time_s"] = float(
                            max(
                                float(getattr(ui_defaults, "SCENARIO_END_TIME_MIN_S", 0.25)),
                                min(float(getattr(ui_defaults, "SCENARIO_END_TIME_MAX_S", 60.0)), parsed_end),
                            )
                        )
                    parsed_tuning_map[scenario_id] = item
            self.scenario_runtime_tuning = parsed_tuning_map
            try:
                raw_end_time = float(data.get("scenario_end_time_s", getattr(ui_defaults, "DEFAULT_SCENARIO_END_TIME_S", 8.0)))
            except (TypeError, ValueError):
                raw_end_time = float(getattr(ui_defaults, "DEFAULT_SCENARIO_END_TIME_S", 8.0))
            self.scenario_end_time_s = float(
                max(
                    float(getattr(ui_defaults, "SCENARIO_END_TIME_MIN_S", 0.25)),
                    min(float(getattr(ui_defaults, "SCENARIO_END_TIME_MAX_S", 60.0)), raw_end_time),
                )
            )

            try:
                raw_max_force = float(data.get("scenario_max_force_n", getattr(ui_defaults, "DEFAULT_SCENARIO_MAX_FORCE_N", 1.0)))
            except (TypeError, ValueError):
                raw_max_force = float(getattr(ui_defaults, "DEFAULT_SCENARIO_MAX_FORCE_N", 1.0))
            self.scenario_max_force_n = float(
                max(
                    float(getattr(ui_defaults, "SCENARIO_MAX_FORCE_MIN_N", 0.05)),
                    min(float(getattr(ui_defaults, "SCENARIO_MAX_FORCE_MAX_N", 25.0)), raw_max_force),
                )
            )

            try:
                raw_max_disp = float(
                    data.get(
                        "scenario_max_displacement_deg",
                        getattr(ui_defaults, "DEFAULT_SCENARIO_MAX_DISPLACEMENT_DEG", 30.0),
                    )
                )
            except (TypeError, ValueError):
                raw_max_disp = float(getattr(ui_defaults, "DEFAULT_SCENARIO_MAX_DISPLACEMENT_DEG", 30.0))
            self.scenario_max_displacement_deg = float(
                max(
                    float(getattr(ui_defaults, "SCENARIO_MAX_DISPLACEMENT_MIN_DEG", 0.0)),
                    min(
                        float(getattr(ui_defaults, "SCENARIO_MAX_DISPLACEMENT_MAX_DEG", 90.0)),
                        raw_max_disp,
                    ),
                )
            )

            current_scenario = str(getattr(self, "scenario_id", ui_defaults.DEFAULT_SCENARIO_ID) or ui_defaults.DEFAULT_SCENARIO_ID)
            current_tuning = dict(self.scenario_runtime_tuning.get(current_scenario, {}) or {})
            if "max_force_n" in current_tuning:
                self.scenario_max_force_n = float(current_tuning.get("max_force_n", self.scenario_max_force_n))
            if "end_time_s" in current_tuning:
                self.scenario_end_time_s = float(current_tuning.get("end_time_s", self.scenario_end_time_s))
            if "max_displacement_deg" in current_tuning:
                self.scenario_max_displacement_deg = float(
                    current_tuning.get("max_displacement_deg", self.scenario_max_displacement_deg)
                )

            if "sensor_sync_all_tips" in data:
                self.sensor_sync_all_tips = bool(data.get("sensor_sync_all_tips", ui_defaults.DEFAULT_SENSOR_SYNC_ALL_TIPS))
            raw_sensor_noise_type = str(data.get("sensor_noise_type", ui_defaults.DEFAULT_SENSOR_NOISE_TYPE) or ui_defaults.DEFAULT_SENSOR_NOISE_TYPE).strip().lower()
            if raw_sensor_noise_type in ui_defaults.SENSOR_NOISE_TYPES:
                self.sensor_noise_type = raw_sensor_noise_type
            else:
                self.sensor_noise_type = ui_defaults.DEFAULT_SENSOR_NOISE_TYPE
            try:
                raw_sensor_noise_scale = float(data.get("sensor_noise_scale", ui_defaults.DEFAULT_SENSOR_NOISE_SCALE))
            except (TypeError, ValueError):
                raw_sensor_noise_scale = float(ui_defaults.DEFAULT_SENSOR_NOISE_SCALE)
            self.sensor_noise_scale = float(
                max(ui_defaults.SENSOR_NOISE_SCALE_MIN, min(ui_defaults.SENSOR_NOISE_SCALE_MAX, raw_sensor_noise_scale))
            )
            try:
                raw_object_noise_scale = float(data.get("object_noise_scale", ui_defaults.DEFAULT_OBJECT_NOISE_SCALE))
            except (TypeError, ValueError):
                raw_object_noise_scale = float(ui_defaults.DEFAULT_OBJECT_NOISE_SCALE)
            self.object_noise_scale = float(
                max(ui_defaults.OBJECT_NOISE_SCALE_MIN, min(ui_defaults.OBJECT_NOISE_SCALE_MAX, raw_object_noise_scale))
            )
            self.grasped_object_material_preset = ui_defaults.canonical_object_material_preset(
                data.get(
                    "grasped_object_material_preset",
                    getattr(ui_defaults, "DEFAULT_OBJECT_MATERIAL_PRESET", "balanced"),
                )
            )
            self.grasped_object_shape = ui_defaults.canonical_object_shape(
                data.get(
                    "grasped_object_shape",
                    getattr(ui_defaults, "DEFAULT_OBJECT_SHAPE", "cube"),
                )
            )
            self.grasped_object_size_preset = ui_defaults.canonical_object_size_preset(
                data.get(
                    "grasped_object_size_preset",
                    getattr(ui_defaults, "DEFAULT_OBJECT_SIZE_PRESET", "medium"),
                )
            )
            self.grasped_object_mass_kg = ui_defaults.canonical_object_mass_kg(
                data.get(
                    "grasped_object_mass_kg",
                    getattr(ui_defaults, "DEFAULT_OBJECT_MASS_KG", 0.01),
                )
            )
            self.grasped_object_mesh = ui_defaults.canonical_object_mesh(
                data.get(
                    "grasped_object_mesh",
                    getattr(ui_defaults, "DEFAULT_OBJECT_MESH", ""),
                )
            )

            # New multi-component noise config.
            raw_components = data.get("sensor_noise_components", None)
            if isinstance(raw_components, dict):
                for key in ui_defaults.SENSOR_NOISE_COMPONENT_KEYS:
                    comp = raw_components.get(key, {})
                    if not isinstance(comp, dict):
                        comp = {}
                    enabled = bool(comp.get("enabled", ui_defaults.SENSOR_NOISE_COMPONENT_DEFAULT_ENABLED.get(key, False)))
                    try:
                        scale = float(comp.get("scale", ui_defaults.SENSOR_NOISE_COMPONENT_DEFAULT_SCALE.get(key, 0.0)))
                    except (TypeError, ValueError):
                        scale = float(ui_defaults.SENSOR_NOISE_COMPONENT_DEFAULT_SCALE.get(key, 0.0))
                    scale = float(max(ui_defaults.SENSOR_NOISE_SCALE_MIN, min(ui_defaults.SENSOR_NOISE_SCALE_MAX, scale)))
                    setattr(self, f"sensor_noise_{key}_enabled", enabled)
                    setattr(self, f"sensor_noise_{key}_scale", scale)
                self.sensor_noise_type, self.sensor_noise_scale = self._primary_sensor_noise_component()

            raw_noise_master = data.get("sensor_noise_master_enabled", None)
            if raw_noise_master is None:
                self.sensor_noise_master_enabled = any(
                    bool(getattr(self, f"sensor_noise_{key}_enabled", False))
                    for key in ui_defaults.SENSOR_NOISE_COMPONENT_KEYS
                )
            else:
                self.sensor_noise_master_enabled = bool(raw_noise_master)
            raw_controller_type = str(data.get("controller_type", getattr(self, "controller_type", ui_defaults.DEFAULT_CONTROLLER_TYPE)) or ui_defaults.DEFAULT_CONTROLLER_TYPE)
            if raw_controller_type in ui_defaults.CONTROLLER_TYPES:
                self.controller_type = raw_controller_type
            self.controller_input_filter_enabled = bool(data.get("controller_input_filter_enabled", ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_ENABLED))
            raw_pid_method = data.get(
                "pid_controller_input_filter_method",
                ui_defaults.DEFAULT_PID_CONTROLLER_INPUT_FILTER_METHOD,
            )
            raw_mpc_method = data.get(
                "mpc_controller_input_filter_method",
                ui_defaults.DEFAULT_MPC_CONTROLLER_INPUT_FILTER_METHOD,
            )
            self.pid_controller_input_filter_method = ui_defaults.canonical_input_filter_method(raw_pid_method)
            self.mpc_controller_input_filter_method = ui_defaults.canonical_input_filter_method(raw_mpc_method)
            raw_pid_alpha = data.get("pid_controller_input_filter_alpha", ui_defaults.DEFAULT_PID_CONTROLLER_INPUT_FILTER_ALPHA)
            raw_mpc_alpha = data.get("mpc_controller_input_filter_alpha", ui_defaults.DEFAULT_MPC_CONTROLLER_INPUT_FILTER_ALPHA)
            raw_pid_beta = data.get("pid_controller_input_filter_beta", ui_defaults.DEFAULT_PID_CONTROLLER_INPUT_FILTER_BETA)
            raw_mpc_beta = data.get("mpc_controller_input_filter_beta", ui_defaults.DEFAULT_MPC_CONTROLLER_INPUT_FILTER_BETA)
            raw_pid_gamma = data.get("pid_controller_input_filter_gamma", ui_defaults.DEFAULT_PID_CONTROLLER_INPUT_FILTER_GAMMA)
            raw_mpc_gamma = data.get("mpc_controller_input_filter_gamma", ui_defaults.DEFAULT_MPC_CONTROLLER_INPUT_FILTER_GAMMA)
            try:
                self.pid_controller_input_filter_alpha = float(raw_pid_alpha)
            except (TypeError, ValueError):
                self.pid_controller_input_filter_alpha = float(ui_defaults.DEFAULT_PID_CONTROLLER_INPUT_FILTER_ALPHA)
            try:
                self.mpc_controller_input_filter_alpha = float(raw_mpc_alpha)
            except (TypeError, ValueError):
                self.mpc_controller_input_filter_alpha = float(ui_defaults.DEFAULT_MPC_CONTROLLER_INPUT_FILTER_ALPHA)
            try:
                self.pid_controller_input_filter_beta = float(raw_pid_beta)
            except (TypeError, ValueError):
                self.pid_controller_input_filter_beta = float(ui_defaults.DEFAULT_PID_CONTROLLER_INPUT_FILTER_BETA)
            try:
                self.mpc_controller_input_filter_beta = float(raw_mpc_beta)
            except (TypeError, ValueError):
                self.mpc_controller_input_filter_beta = float(ui_defaults.DEFAULT_MPC_CONTROLLER_INPUT_FILTER_BETA)
            try:
                self.pid_controller_input_filter_gamma = float(raw_pid_gamma)
            except (TypeError, ValueError):
                self.pid_controller_input_filter_gamma = float(ui_defaults.DEFAULT_PID_CONTROLLER_INPUT_FILTER_GAMMA)
            try:
                self.mpc_controller_input_filter_gamma = float(raw_mpc_gamma)
            except (TypeError, ValueError):
                self.mpc_controller_input_filter_gamma = float(ui_defaults.DEFAULT_MPC_CONTROLLER_INPUT_FILTER_GAMMA)

            self.pid_controller_input_filter_alpha = float(
                max(ui_defaults.CONTROLLER_INPUT_FILTER_ALPHA_MIN, min(ui_defaults.CONTROLLER_INPUT_FILTER_ALPHA_MAX, self.pid_controller_input_filter_alpha))
            )
            self.mpc_controller_input_filter_alpha = float(
                max(ui_defaults.CONTROLLER_INPUT_FILTER_ALPHA_MIN, min(ui_defaults.CONTROLLER_INPUT_FILTER_ALPHA_MAX, self.mpc_controller_input_filter_alpha))
            )
            self.pid_controller_input_filter_beta = float(
                max(ui_defaults.CONTROLLER_INPUT_FILTER_BETA_MIN, min(ui_defaults.CONTROLLER_INPUT_FILTER_BETA_MAX, self.pid_controller_input_filter_beta))
            )
            self.mpc_controller_input_filter_beta = float(
                max(ui_defaults.CONTROLLER_INPUT_FILTER_BETA_MIN, min(ui_defaults.CONTROLLER_INPUT_FILTER_BETA_MAX, self.mpc_controller_input_filter_beta))
            )
            self.pid_controller_input_filter_gamma = float(
                max(ui_defaults.CONTROLLER_INPUT_FILTER_GAMMA_MIN, min(ui_defaults.CONTROLLER_INPUT_FILTER_GAMMA_MAX, self.pid_controller_input_filter_gamma))
            )
            self.mpc_controller_input_filter_gamma = float(
                max(ui_defaults.CONTROLLER_INPUT_FILTER_GAMMA_MIN, min(ui_defaults.CONTROLLER_INPUT_FILTER_GAMMA_MAX, self.mpc_controller_input_filter_gamma))
            )
            if self.controller_type == "MPC":
                self.controller_input_filter_method = str(self.mpc_controller_input_filter_method)
                self.controller_input_filter_alpha = float(self.mpc_controller_input_filter_alpha)
                self.controller_input_filter_beta = float(self.mpc_controller_input_filter_beta)
                self.controller_input_filter_gamma = float(self.mpc_controller_input_filter_gamma)
            else:
                self.controller_input_filter_method = str(self.pid_controller_input_filter_method)
                self.controller_input_filter_alpha = float(self.pid_controller_input_filter_alpha)
                self.controller_input_filter_beta = float(self.pid_controller_input_filter_beta)
                self.controller_input_filter_gamma = float(self.pid_controller_input_filter_gamma)

            raw_pid_rate = data.get("pid_controller_sampling_rate_hz", ui_defaults.DEFAULT_PID_CONTROLLER_SAMPLING_RATE_HZ)
            raw_mpc_rate = data.get("mpc_controller_sampling_rate_hz", ui_defaults.DEFAULT_MPC_CONTROLLER_SAMPLING_RATE_HZ)
            try:
                self.pid_controller_sampling_rate_hz = float(raw_pid_rate)
            except (TypeError, ValueError):
                self.pid_controller_sampling_rate_hz = float(ui_defaults.DEFAULT_PID_CONTROLLER_SAMPLING_RATE_HZ)
            try:
                self.mpc_controller_sampling_rate_hz = float(raw_mpc_rate)
            except (TypeError, ValueError):
                self.mpc_controller_sampling_rate_hz = float(ui_defaults.DEFAULT_MPC_CONTROLLER_SAMPLING_RATE_HZ)

            self.pid_controller_sampling_rate_hz = float(
                max(ui_defaults.CONTROLLER_SAMPLING_RATE_MIN_HZ, min(ui_defaults.CONTROLLER_SAMPLING_RATE_MAX_HZ, self.pid_controller_sampling_rate_hz))
            )
            self.mpc_controller_sampling_rate_hz = float(
                max(ui_defaults.CONTROLLER_SAMPLING_RATE_MIN_HZ, min(ui_defaults.CONTROLLER_SAMPLING_RATE_MAX_HZ, self.mpc_controller_sampling_rate_hz))
            )
            if self.controller_type == "MPC":
                self.controller_sampling_rate_hz = float(self.mpc_controller_sampling_rate_hz)
            else:
                self.controller_sampling_rate_hz = float(self.pid_controller_sampling_rate_hz)
            self._bump_params_version()

    def save_sensor_preferences(self) -> bool:
        """Persist sensor-selector preferences so they survive restarts."""
        payload = self.sensor_preferences_payload()
        return self.persistence.write_sensor_preferences(payload)

    def _primary_sensor_noise_component(self):
        """Return a legacy single-noise summary derived from component settings."""

        selected_type = str(ui_defaults.DEFAULT_SENSOR_NOISE_TYPE)
        selected_scale = float(ui_defaults.DEFAULT_SENSOR_NOISE_SCALE)
        for key in ui_defaults.SENSOR_NOISE_COMPONENT_KEYS:
            enabled = bool(getattr(self, f"sensor_noise_{key}_enabled", False))
            try:
                scale = float(getattr(self, f"sensor_noise_{key}_scale", 0.0))
            except (TypeError, ValueError):
                scale = 0.0
            scale = float(max(ui_defaults.SENSOR_NOISE_SCALE_MIN, min(ui_defaults.SENSOR_NOISE_SCALE_MAX, scale)))
            if enabled and scale > selected_scale:
                selected_type = str(key)
                selected_scale = float(scale)
        return selected_type, float(selected_scale)

    def sensor_preferences_payload(self) -> dict:
        """Build the canonical sensor-preferences payload for persistence/recipes."""

        with self.lock:
            return {
                "schema_version": SENSOR_PREFERENCES_SCHEMA_VERSION,
                "sensor_model_overrides": {
                    str(key): dict(value)
                    for key, value in dict(getattr(self, "sensor_model_overrides", {}) or {}).items()
                    if isinstance(key, str) and isinstance(value, dict)
                },
                "scenario_end_time_s": float(getattr(self, "scenario_end_time_s", getattr(ui_defaults, "DEFAULT_SCENARIO_END_TIME_S", 8.0))),
                "scenario_max_force_n": float(getattr(self, "scenario_max_force_n", getattr(ui_defaults, "DEFAULT_SCENARIO_MAX_FORCE_N", 1.0))),
                "scenario_max_displacement_deg": float(
                    getattr(
                        self,
                        "scenario_max_displacement_deg",
                        getattr(ui_defaults, "DEFAULT_SCENARIO_MAX_DISPLACEMENT_DEG", 30.0),
                    )
                ),
                "scenario_runtime_tuning": {
                    str(scenario_id): {
                        **({"end_time_s": float(tuning.get("end_time_s", 0.0))} if "end_time_s" in tuning else {}),
                        **({"max_force_n": float(tuning.get("max_force_n", 0.0))} if "max_force_n" in tuning else {}),
                    }
                    for scenario_id, tuning in dict(getattr(self, "scenario_runtime_tuning", {}) or {}).items()
                    if isinstance(scenario_id, str) and isinstance(tuning, dict)
                },
                "controller_type": str(getattr(self, "controller_type", ui_defaults.DEFAULT_CONTROLLER_TYPE) or ui_defaults.DEFAULT_CONTROLLER_TYPE),
                "sensor_sync_all_tips": bool(getattr(self, "sensor_sync_all_tips", ui_defaults.DEFAULT_SENSOR_SYNC_ALL_TIPS)),
                "sensor_noise_master_enabled": bool(getattr(self, "sensor_noise_master_enabled", getattr(ui_defaults, "DEFAULT_SENSOR_NOISE_MASTER_ENABLED", False))),
                "object_noise_scale": float(getattr(self, "object_noise_scale", ui_defaults.DEFAULT_OBJECT_NOISE_SCALE)),
                "grasped_object_material_preset": str(
                    ui_defaults.canonical_object_material_preset(
                        getattr(
                            self,
                            "grasped_object_material_preset",
                            getattr(ui_defaults, "DEFAULT_OBJECT_MATERIAL_PRESET", "balanced"),
                        )
                    )
                ),
                "grasped_object_shape": str(
                    ui_defaults.canonical_object_shape(
                        getattr(self, "grasped_object_shape", getattr(ui_defaults, "DEFAULT_OBJECT_SHAPE", "cube"))
                    )
                ),
                "grasped_object_size_preset": str(
                    ui_defaults.canonical_object_size_preset(
                        getattr(self, "grasped_object_size_preset", getattr(ui_defaults, "DEFAULT_OBJECT_SIZE_PRESET", "medium"))
                    )
                ),
                "grasped_object_mass_kg": float(
                    ui_defaults.canonical_object_mass_kg(
                        getattr(self, "grasped_object_mass_kg", getattr(ui_defaults, "DEFAULT_OBJECT_MASS_KG", 0.01))
                    )
                ),
                "grasped_object_mesh": str(
                    ui_defaults.canonical_object_mesh(
                        getattr(self, "grasped_object_mesh", getattr(ui_defaults, "DEFAULT_OBJECT_MESH", ""))
                    )
                ),
                "sensor_noise_components": {
                    str(key): {
                        "enabled": bool(getattr(self, f"sensor_noise_{key}_enabled", ui_defaults.SENSOR_NOISE_COMPONENT_DEFAULT_ENABLED.get(key, False))),
                        "scale": float(getattr(self, f"sensor_noise_{key}_scale", ui_defaults.SENSOR_NOISE_COMPONENT_DEFAULT_SCALE.get(key, 0.0))),
                    }
                    for key in ui_defaults.SENSOR_NOISE_COMPONENT_KEYS
                },
                "controller_input_filter_enabled": bool(getattr(self, "controller_input_filter_enabled", ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_ENABLED)),
                "pid_controller_input_filter_method": str(
                    ui_defaults.canonical_input_filter_method(
                        getattr(self, "pid_controller_input_filter_method", ui_defaults.DEFAULT_PID_CONTROLLER_INPUT_FILTER_METHOD)
                    )
                ),
                "mpc_controller_input_filter_method": str(
                    ui_defaults.canonical_input_filter_method(
                        getattr(self, "mpc_controller_input_filter_method", ui_defaults.DEFAULT_MPC_CONTROLLER_INPUT_FILTER_METHOD)
                    )
                ),
                "pid_controller_input_filter_alpha": float(getattr(self, "pid_controller_input_filter_alpha", ui_defaults.DEFAULT_PID_CONTROLLER_INPUT_FILTER_ALPHA)),
                "mpc_controller_input_filter_alpha": float(getattr(self, "mpc_controller_input_filter_alpha", ui_defaults.DEFAULT_MPC_CONTROLLER_INPUT_FILTER_ALPHA)),
                "pid_controller_input_filter_beta": float(getattr(self, "pid_controller_input_filter_beta", ui_defaults.DEFAULT_PID_CONTROLLER_INPUT_FILTER_BETA)),
                "mpc_controller_input_filter_beta": float(getattr(self, "mpc_controller_input_filter_beta", ui_defaults.DEFAULT_MPC_CONTROLLER_INPUT_FILTER_BETA)),
                "pid_controller_input_filter_gamma": float(getattr(self, "pid_controller_input_filter_gamma", ui_defaults.DEFAULT_PID_CONTROLLER_INPUT_FILTER_GAMMA)),
                "mpc_controller_input_filter_gamma": float(getattr(self, "mpc_controller_input_filter_gamma", ui_defaults.DEFAULT_MPC_CONTROLLER_INPUT_FILTER_GAMMA)),
                "pid_controller_sampling_rate_hz": float(getattr(self, "pid_controller_sampling_rate_hz", ui_defaults.DEFAULT_PID_CONTROLLER_SAMPLING_RATE_HZ)),
                "mpc_controller_sampling_rate_hz": float(getattr(self, "mpc_controller_sampling_rate_hz", ui_defaults.DEFAULT_MPC_CONTROLLER_SAMPLING_RATE_HZ)),
            }

    def load_optimization_preferences(self) -> None:
        """Load persistent optimization-panel preferences (best-effort)."""
        data = self.persistence.read_optimization_preferences()
        if data is None:
            return

        raw = data.get("optimization_preferences", {})
        if not isinstance(raw, dict):
            return

        defaults = dict(ui_defaults.optimization_preferences_defaults())
        prefs = {}
        for key, value in raw.items():
            if isinstance(key, str):
                canonical_key = str(key)
                if canonical_key not in defaults:
                    continue
                prefs[canonical_key] = self._normalize_optimization_preference_value(
                    value,
                    defaults.get(canonical_key),
                )

        # Speed scale must always reset to 1x on launch — never restore it.
        prefs.pop("optimization_runtime_speed_scale", None)

        with self.lock:
            self.optimization_preferences = prefs

    def save_optimization_preferences(self, preferences: dict) -> bool:
        """Persist optimization-panel preferences so they survive restarts."""
        defaults = dict(ui_defaults.optimization_preferences_defaults())
        raw = dict(preferences or {})
        prefs = {}
        for key, value in raw.items():
            if isinstance(key, str):
                canonical_key = str(key)
                if canonical_key not in defaults:
                    continue
                prefs[canonical_key] = self._normalize_optimization_preference_value(
                    value,
                    defaults.get(canonical_key),
                )

        compact_prefs = {}
        for key, value in prefs.items():
            default_value = self._normalize_optimization_preference_value(defaults[key], defaults[key])
            if value != default_value:
                compact_prefs[key] = value

        payload = {
            "schema_version": OPTIMIZATION_PREFERENCES_SCHEMA_VERSION,
            "storage": "delta_from_defaults",
            "optimization_preferences": compact_prefs,
        }
        ok = self.persistence.write_optimization_preferences(payload)
        if ok:
            with self.lock:
                self.optimization_preferences = compact_prefs
        return ok

    @staticmethod
    def _normalize_optimization_preference_value(value, default_value=None):
        """Normalize persisted optimization preferences for stable, readable JSON."""
        return PersistenceService.normalize_optimization_preference_value(value, default_value)

    @classmethod
    def get_saved_optimization_results(cls):
        """List saved optimization result files from the result directory."""
        return PersistenceService(RUNTIME_PERSISTENCE_DIR, OPTIMIZATION_RESULTS_DIR).get_saved_optimization_results()

    @classmethod
    def load_optimization_result(cls, name):
        """Load one optimization result by name and return its JSON payload dict."""
        return PersistenceService(RUNTIME_PERSISTENCE_DIR, OPTIMIZATION_RESULTS_DIR).read_optimization_result(name)

    @staticmethod
    def _normalize_optimization_result_name(name):
        """Normalize optimization result name, auto-generating if empty."""
        return PersistenceService(RUNTIME_PERSISTENCE_DIR, OPTIMIZATION_RESULTS_DIR).normalize_optimization_result_name(name)

    def save_optimization_result(self, result_name: str, payload: dict) -> bool:
        """Save an optimization result payload to disk."""
        ok, file_name = self.persistence.write_optimization_result(result_name, payload)
        if not ok:
            return False
        with self.lock:
            self.optimization_saved_result_name = str(file_name)
        return True

    @classmethod
    def load_setup_recipe(cls, name):
        """Load one setup recipe by name and return its JSON payload dict."""
        return PersistenceService(RUNTIME_PERSISTENCE_DIR, OPTIMIZATION_RESULTS_DIR).read_setup_recipe(name)

    def save_setup_recipe(self, recipe_name: str, recipe_payload: dict) -> bool:
        """Save a setup recipe payload with schema/version metadata.

        Returns:
            bool: `True` when successfully written to disk, else `False`.
        """
        ok, file_name = self.persistence.write_setup_recipe(recipe_name, recipe_payload)
        if not ok:
            return False
        self._set_last_used_setup_recipe(file_name)
        self.setup_recipe_name = str(Path(file_name).stem)
        return True

    def delete_setup_recipe(self, recipe_name: str) -> bool:
        """Remove a setup recipe from disk and clear it from active state if loaded."""
        ok, file_name = self.persistence.delete_setup_recipe_file(recipe_name)
        if not ok:
            return False

        with self.lock:
            if str(getattr(self, "active_setup_recipe", "")) == file_name:
                self.active_setup_recipe = ""
            if str(getattr(self, "setup_recipe_name", "")) == str(Path(file_name).stem):
                self.setup_recipe_name = ui_defaults.DEFAULT_SETUP_RECIPE_NAME
        return True

    def save_controller(self) -> bool:
        """Save the current controller/UI tuning fields to a profile JSON file.

        The profile name comes from `self.save_name`. Protected profile names are
        rejected to avoid accidental overwrite of defaults.
        """
        with self.lock:
            data = {
                "schema_version": CONTROLLER_CONFIG_SCHEMA_VERSION,
                "controller_type": self.controller_type,
                "control_mode": self.control_mode,
                "force_command_mode": self.force_command_mode,
                "target_force": self.target_force,
                "position_target": self.position_target,
                "lift_target": self.lift_target,
                "xml_control_values": self.xml_control_values,
                "sensor_model_overrides": self.sensor_model_overrides,
                "sensor_sign_mode": str(getattr(self, "sensor_sign_mode", ui_defaults.DEFAULT_SENSOR_SIGN_MODE_FALLBACK) or ui_defaults.DEFAULT_SENSOR_SIGN_MODE_FALLBACK),
                "pid_kp": self.pid_kp,
                "pid_ki": self.pid_ki,
                "pid_kd": self.pid_kd,
                "mpc_q": self.mpc_q,
                "mpc_r": self.mpc_r,
                "mpc_lf": self.mpc_lf,
                "mpc_ld": self.mpc_ld,
                "mpc_horizon": self.mpc_horizon,
                "out_limit": self.out_limit,
                "max_vel": self.max_vel,
                "pre_contact_velocity_scale": float(getattr(self, "pre_contact_velocity_scale", ui_defaults.DEFAULT_PRE_CONTACT_VELOCITY_SCALE)),
                "sensor_saturation_limits_enabled": bool(getattr(self, "sensor_saturation_limits_enabled", ui_defaults.DEFAULT_SENSOR_SATURATION_LIMITS_ENABLED)),
                "sensor_sync_all_tips": bool(getattr(self, "sensor_sync_all_tips", ui_defaults.DEFAULT_SENSOR_SYNC_ALL_TIPS)),
                "controller_input_filter_enabled": bool(getattr(self, "controller_input_filter_enabled", ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_ENABLED)),
                "controller_input_filter_method": str(
                    ui_defaults.canonical_input_filter_method(
                        getattr(self, "controller_input_filter_method", ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_METHOD)
                    )
                ),
                "controller_input_filter_alpha": float(getattr(self, "controller_input_filter_alpha", ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_ALPHA)),
                "controller_input_filter_beta": float(getattr(self, "controller_input_filter_beta", ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_BETA)),
                "controller_input_filter_gamma": float(getattr(self, "controller_input_filter_gamma", ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_GAMMA)),
                "controller_sampling_rate_hz": float(getattr(self, "controller_sampling_rate_hz", ui_defaults.DEFAULT_CONTROLLER_SAMPLING_RATE_HZ)),
                "pid_controller_input_filter_method": str(
                    ui_defaults.canonical_input_filter_method(
                        getattr(self, "pid_controller_input_filter_method", ui_defaults.DEFAULT_PID_CONTROLLER_INPUT_FILTER_METHOD)
                    )
                ),
                "mpc_controller_input_filter_method": str(
                    ui_defaults.canonical_input_filter_method(
                        getattr(self, "mpc_controller_input_filter_method", ui_defaults.DEFAULT_MPC_CONTROLLER_INPUT_FILTER_METHOD)
                    )
                ),
                "pid_controller_input_filter_alpha": float(getattr(self, "pid_controller_input_filter_alpha", ui_defaults.DEFAULT_PID_CONTROLLER_INPUT_FILTER_ALPHA)),
                "mpc_controller_input_filter_alpha": float(getattr(self, "mpc_controller_input_filter_alpha", ui_defaults.DEFAULT_MPC_CONTROLLER_INPUT_FILTER_ALPHA)),
                "pid_controller_input_filter_beta": float(getattr(self, "pid_controller_input_filter_beta", ui_defaults.DEFAULT_PID_CONTROLLER_INPUT_FILTER_BETA)),
                "mpc_controller_input_filter_beta": float(getattr(self, "mpc_controller_input_filter_beta", ui_defaults.DEFAULT_MPC_CONTROLLER_INPUT_FILTER_BETA)),
                "pid_controller_input_filter_gamma": float(getattr(self, "pid_controller_input_filter_gamma", ui_defaults.DEFAULT_PID_CONTROLLER_INPUT_FILTER_GAMMA)),
                "mpc_controller_input_filter_gamma": float(getattr(self, "mpc_controller_input_filter_gamma", ui_defaults.DEFAULT_MPC_CONTROLLER_INPUT_FILTER_GAMMA)),
                "pid_controller_sampling_rate_hz": float(getattr(self, "pid_controller_sampling_rate_hz", ui_defaults.DEFAULT_PID_CONTROLLER_SAMPLING_RATE_HZ)),
                "mpc_controller_sampling_rate_hz": float(getattr(self, "mpc_controller_sampling_rate_hz", ui_defaults.DEFAULT_MPC_CONTROLLER_SAMPLING_RATE_HZ)),
                "topology_prox_weight": self.topology_prox_weight,
                "topology_dist_weight": self.topology_dist_weight,
                "topology_balance_gain": self.topology_balance_gain,
                "topology_cross_coupling": self.topology_cross_coupling,
                "plot_time_window": self.plot_time_window,
                "plot_full_history": self.plot_full_history,
                "plot_show_legends": bool(getattr(self, "plot_show_legends", ui_defaults.DEFAULT_PLOT_SHOW_LEGENDS)),
                "show_force_plot": self.show_force_plot,
                "show_adc_plot": self.show_adc_plot,
                "show_torque_plot": self.show_torque_plot,
                "show_diag_plot": self.show_diag_plot,
                "show_force_location_plot": bool(getattr(self, "show_force_location_plot", ui_defaults.DEFAULT_SHOW_FORCE_LOCATION_PLOT)),
                "show_optimization_evolution_plot": bool(getattr(self, "show_optimization_evolution_plot", getattr(ui_defaults, "DEFAULT_SHOW_OPTIMIZATION_EVOLUTION_PLOT", False))),
                "show_optimization_star_plot": bool(getattr(self, "show_optimization_star_plot", getattr(ui_defaults, "DEFAULT_SHOW_OPTIMIZATION_STAR_PLOT", False))),
                "plot_curve_visibility": {
                    str(key): bool(value)
                    for key, value in dict(getattr(self, "plot_curve_visibility", {}) or {}).items()
                    if isinstance(key, str)
                },
                "plot_slot_assignments": {
                    str(slot): str(plot_key)
                    for slot, plot_key in dict(getattr(self, "plot_slot_assignments", {}) or {}).items()
                    if isinstance(slot, str)
                },
                "scenario_id": self.scenario_id,
                "gravity_scale": self.gravity_scale,
                "plot_auto_pad_ratio": self.plot_auto_pad_ratio,
                "plot_layout_preset": self.plot_layout_preset,
            }
            data.update(self._axis_limits_payload())
            file_name = self._normalize_controller_config_name(self.save_name)

        # Protected profiles are read-only by design — skip silently.
        if self.is_protected_controller_config_name(file_name):
            return True

        # File I/O outside the lock
        if not self.persistence.write_controller_config(file_name, data):
            return False
        self._set_last_used_profile(file_name)
        return True

    def load_controller(self, name: str) -> None:
        """Load controller/UI tuning fields from a profile JSON file.

        Missing keys are backward-filled with defaults so older configs remain
        usable when new fields are introduced.
        """
        # File I/O outside the lock
        data = self.persistence.read_controller_config(name)
        if data is None:
            return

        if not name.endswith('.json'):
            name += '.json'

        with self.lock:
            self.loaded_schema_version = int(data.get("schema_version", 0) or 0)
            self.controller_type = data.get("controller_type", ui_defaults.DEFAULT_CONTROLLER_TYPE)
            self.control_mode = data.get("control_mode", ui_defaults.DEFAULT_CONTROL_MODE)
            self.force_command_mode = str(
                ui_defaults.canonical_force_command_mode(
                    data.get("force_command_mode", ui_defaults.DEFAULT_FORCE_COMMAND_MODE)
                )
            )
            self.target_force = data.get("target_force", ui_defaults.DEFAULT_TARGET_FORCE)
            self.position_target = float(data.get("position_target", ui_defaults.DEFAULT_POSITION_TARGET))
            self.lift_target = data.get("lift_target", ui_defaults.DEFAULT_LIFT_TARGET)
            loaded_xml_controls = data.get("xml_control_values", {})
            if isinstance(loaded_xml_controls, dict):
                parsed_values = {}
                for key, raw_value in loaded_xml_controls.items():
                    if not isinstance(key, str):
                        continue
                    try:
                        parsed_values[str(key)] = float(raw_value)
                    except (TypeError, ValueError):
                        continue
                self.xml_control_values = parsed_values
            else:
                self.xml_control_values = {}

            loaded_sensor_overrides = data.get("sensor_model_overrides", {})
            parsed_overrides = {}
            if isinstance(loaded_sensor_overrides, dict):
                for sensor_name, cfg in loaded_sensor_overrides.items():
                    if not isinstance(sensor_name, str):
                        continue
                    if not isinstance(cfg, dict):
                        continue
                    model_name = str(cfg.get("model", "") or "").strip()
                    if not model_name:
                        continue
                    try:
                        channel_idx = int(cfg.get("channel", 0))
                    except (TypeError, ValueError):
                        channel_idx = 0
                    extra_cfg = {k: v for k, v in cfg.items() if k not in {"model", "channel"}}
                    parsed_overrides[str(sensor_name)] = {
                        "model": model_name,
                        "channel": max(0, channel_idx),
                        **extra_cfg,
                    }
            self.sensor_model_overrides = parsed_overrides
            self.sensor_sign_mode = str(data.get("sensor_sign_mode", ui_defaults.DEFAULT_SENSOR_SIGN_MODE) or ui_defaults.DEFAULT_SENSOR_SIGN_MODE).strip().lower()
            if self.sensor_sign_mode not in ui_defaults.SENSOR_SIGN_MODES:
                self.sensor_sign_mode = ui_defaults.DEFAULT_SENSOR_SIGN_MODE
            self.pid_kp = data.get("pid_kp", ui_defaults.DEFAULT_PID_KP)
            self.pid_ki = data.get("pid_ki", ui_defaults.DEFAULT_PID_KI)
            self.pid_kd = data.get("pid_kd", ui_defaults.DEFAULT_PID_KD)
            self.mpc_q = data.get("mpc_q", ui_defaults.DEFAULT_MPC_Q)
            self.mpc_r = data.get("mpc_r", ui_defaults.DEFAULT_MPC_R)
            self.mpc_lf = data.get("mpc_lf", ui_defaults.DEFAULT_MPC_LF)
            self.mpc_ld = data.get("mpc_ld", ui_defaults.DEFAULT_MPC_LD)
            self.mpc_horizon = data.get("mpc_horizon", ui_defaults.DEFAULT_MPC_HORIZON)
            self.out_limit = data.get("out_limit", ui_defaults.DEFAULT_OUT_LIMIT)
            self.max_vel = data.get("max_vel", ui_defaults.DEFAULT_MAX_VEL)
            self.pre_contact_velocity_scale = data.get("pre_contact_velocity_scale", ui_defaults.DEFAULT_PRE_CONTACT_VELOCITY_SCALE)
            self.sensor_saturation_limits_enabled = bool(data.get("sensor_saturation_limits_enabled", ui_defaults.DEFAULT_SENSOR_SATURATION_LIMITS_ENABLED))
            self.sensor_sync_all_tips = bool(data.get("sensor_sync_all_tips", ui_defaults.DEFAULT_SENSOR_SYNC_ALL_TIPS))
            self.controller_input_filter_enabled = bool(data.get("controller_input_filter_enabled", ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_ENABLED))
            self.controller_input_filter_method = ui_defaults.canonical_input_filter_method(
                data.get("controller_input_filter_method", ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_METHOD)
            )
            self.controller_input_filter_alpha = data.get("controller_input_filter_alpha", ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_ALPHA)
            self.controller_input_filter_beta = data.get("controller_input_filter_beta", ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_BETA)
            self.controller_input_filter_gamma = data.get("controller_input_filter_gamma", ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_GAMMA)
            self.controller_sampling_rate_hz = data.get("controller_sampling_rate_hz", ui_defaults.DEFAULT_CONTROLLER_SAMPLING_RATE_HZ)
            self.pid_controller_input_filter_method = ui_defaults.canonical_input_filter_method(
                data.get("pid_controller_input_filter_method", ui_defaults.DEFAULT_PID_CONTROLLER_INPUT_FILTER_METHOD)
            )
            self.mpc_controller_input_filter_method = ui_defaults.canonical_input_filter_method(
                data.get("mpc_controller_input_filter_method", ui_defaults.DEFAULT_MPC_CONTROLLER_INPUT_FILTER_METHOD)
            )
            self.pid_controller_input_filter_alpha = data.get("pid_controller_input_filter_alpha", ui_defaults.DEFAULT_PID_CONTROLLER_INPUT_FILTER_ALPHA)
            self.mpc_controller_input_filter_alpha = data.get("mpc_controller_input_filter_alpha", ui_defaults.DEFAULT_MPC_CONTROLLER_INPUT_FILTER_ALPHA)
            self.pid_controller_input_filter_beta = data.get("pid_controller_input_filter_beta", ui_defaults.DEFAULT_PID_CONTROLLER_INPUT_FILTER_BETA)
            self.mpc_controller_input_filter_beta = data.get("mpc_controller_input_filter_beta", ui_defaults.DEFAULT_MPC_CONTROLLER_INPUT_FILTER_BETA)
            self.pid_controller_input_filter_gamma = data.get("pid_controller_input_filter_gamma", ui_defaults.DEFAULT_PID_CONTROLLER_INPUT_FILTER_GAMMA)
            self.mpc_controller_input_filter_gamma = data.get("mpc_controller_input_filter_gamma", ui_defaults.DEFAULT_MPC_CONTROLLER_INPUT_FILTER_GAMMA)
            self.pid_controller_sampling_rate_hz = data.get("pid_controller_sampling_rate_hz", ui_defaults.DEFAULT_PID_CONTROLLER_SAMPLING_RATE_HZ)
            self.mpc_controller_sampling_rate_hz = data.get("mpc_controller_sampling_rate_hz", ui_defaults.DEFAULT_MPC_CONTROLLER_SAMPLING_RATE_HZ)
            self.topology_prox_weight = data.get("topology_prox_weight", ui_defaults.DEFAULT_TOPOLOGY_PROX_WEIGHT)
            self.topology_dist_weight = data.get("topology_dist_weight", ui_defaults.DEFAULT_TOPOLOGY_DIST_WEIGHT)
            self.topology_balance_gain = data.get("topology_balance_gain", ui_defaults.DEFAULT_TOPOLOGY_BALANCE_GAIN)
            self.topology_cross_coupling = data.get("topology_cross_coupling", ui_defaults.DEFAULT_TOPOLOGY_CROSS_COUPLING)
            self.plot_time_window = data.get("plot_time_window", ui_defaults.DEFAULT_PLOT_TIME_WINDOW)
            self.plot_full_history = data.get("plot_full_history", ui_defaults.DEFAULT_PLOT_FULL_HISTORY)
            self.plot_show_legends = bool(data.get("plot_show_legends", ui_defaults.DEFAULT_PLOT_SHOW_LEGENDS))
            self._load_axis_limits_from_payload(data)
            self.show_force_plot = data.get("show_force_plot", ui_defaults.DEFAULT_SHOW_FORCE_PLOT)
            self.show_adc_plot = data.get("show_adc_plot", ui_defaults.DEFAULT_SHOW_ADC_PLOT)
            self.show_torque_plot = data.get("show_torque_plot", ui_defaults.DEFAULT_SHOW_TORQUE_PLOT)
            self.show_diag_plot = data.get("show_diag_plot", ui_defaults.DEFAULT_SHOW_DIAG_PLOT)
            self.show_force_location_plot = bool(data.get("show_force_location_plot", ui_defaults.DEFAULT_SHOW_FORCE_LOCATION_PLOT))
            self.show_optimization_evolution_plot = bool(
                data.get(
                    "show_optimization_evolution_plot",
                    getattr(ui_defaults, "DEFAULT_SHOW_OPTIMIZATION_EVOLUTION_PLOT", False),
                )
            )
            self.show_optimization_star_plot = bool(
                data.get(
                    "show_optimization_star_plot",
                    getattr(ui_defaults, "DEFAULT_SHOW_OPTIMIZATION_STAR_PLOT", False),
                )
            )
            loaded_curve_visibility = data.get("plot_curve_visibility", None)
            if isinstance(loaded_curve_visibility, dict):
                parsed_curve_visibility = {}
                for key, value in loaded_curve_visibility.items():
                    if not isinstance(key, str):
                        continue
                    parsed_curve_visibility[str(key)] = bool(value)
                self.plot_curve_visibility = parsed_curve_visibility
            loaded_slot_assignments = data.get("plot_slot_assignments", None)
            if isinstance(loaded_slot_assignments, dict):
                merged = dict(ui_defaults.DEFAULT_PLOT_SLOT_ASSIGNMENTS)
                for slot_key in ui_defaults.PLOT_SLOT_KEYS:
                    value = loaded_slot_assignments.get(slot_key, merged.get(slot_key))
                    if isinstance(value, str) and value:
                        merged[slot_key] = str(value)
                self.plot_slot_assignments = merged
            self.scenario_id = data.get("scenario_id", ui_defaults.DEFAULT_SCENARIO_ID)
            self.gravity_scale = data.get("gravity_scale", ui_defaults.DEFAULT_GRAVITY_SCALE)
            self.plot_auto_pad_ratio = data.get("plot_auto_pad_ratio", ui_defaults.DEFAULT_PLOT_AUTO_PAD_RATIO)
            self.plot_layout_preset = data.get("plot_layout_preset", ui_defaults.DEFAULT_PLOT_LAYOUT_PRESET)
            try:
                self.gravity_scale = float(self.gravity_scale)
            except (TypeError, ValueError):
                self.gravity_scale = ui_defaults.DEFAULT_GRAVITY_SCALE
            self.gravity_scale = max(ui_defaults.GRAVITY_SCALE_MIN, min(ui_defaults.GRAVITY_SCALE_MAX, self.gravity_scale))

            try:
                self.mpc_lf = float(self.mpc_lf)
            except (TypeError, ValueError):
                self.mpc_lf = ui_defaults.DEFAULT_MPC_LF
            self.mpc_lf = max(ui_defaults.MPC_LF_MIN, min(ui_defaults.MPC_LF_MAX, self.mpc_lf))

            try:
                self.mpc_ld = float(self.mpc_ld)
            except (TypeError, ValueError):
                self.mpc_ld = ui_defaults.DEFAULT_MPC_LD
            self.mpc_ld = max(ui_defaults.MPC_LD_MIN, min(ui_defaults.MPC_LD_MAX, self.mpc_ld))

            try:
                self.mpc_q = float(self.mpc_q)
            except (TypeError, ValueError):
                self.mpc_q = ui_defaults.DEFAULT_MPC_Q
            self.mpc_q = max(ui_defaults.MPC_Q_MIN, min(ui_defaults.MPC_Q_MAX, self.mpc_q))

            try:
                self.mpc_r = float(self.mpc_r)
            except (TypeError, ValueError):
                self.mpc_r = ui_defaults.DEFAULT_MPC_R
            self.mpc_r = max(ui_defaults.MPC_R_MIN, min(ui_defaults.MPC_R_MAX, self.mpc_r))

            try:
                self.mpc_horizon = int(self.mpc_horizon)
            except (TypeError, ValueError):
                self.mpc_horizon = ui_defaults.DEFAULT_MPC_HORIZON
            self.mpc_horizon = max(ui_defaults.MPC_HORIZON_MIN, min(ui_defaults.MPC_HORIZON_MAX, self.mpc_horizon))

            try:
                self.pre_contact_velocity_scale = float(self.pre_contact_velocity_scale)
            except (TypeError, ValueError):
                self.pre_contact_velocity_scale = ui_defaults.DEFAULT_PRE_CONTACT_VELOCITY_SCALE
            self.pre_contact_velocity_scale = max(
                ui_defaults.PRE_CONTACT_VELOCITY_SCALE_MIN,
                min(ui_defaults.PRE_CONTACT_VELOCITY_SCALE_MAX, self.pre_contact_velocity_scale),
            )

            try:
                self.plot_auto_pad_ratio = float(self.plot_auto_pad_ratio)
            except (TypeError, ValueError):
                self.plot_auto_pad_ratio = ui_defaults.DEFAULT_PLOT_AUTO_PAD_RATIO
            self.plot_auto_pad_ratio = max(ui_defaults.PLOT_AUTO_PAD_RATIO_MIN, min(ui_defaults.PLOT_AUTO_PAD_RATIO_MAX, self.plot_auto_pad_ratio))

            self.sensor_sync_all_tips = bool(self.sensor_sync_all_tips)

            try:
                self.controller_input_filter_alpha = float(self.controller_input_filter_alpha)
            except (TypeError, ValueError):
                self.controller_input_filter_alpha = ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_ALPHA
            self.controller_input_filter_alpha = max(
                ui_defaults.CONTROLLER_INPUT_FILTER_ALPHA_MIN,
                min(ui_defaults.CONTROLLER_INPUT_FILTER_ALPHA_MAX, self.controller_input_filter_alpha),
            )
            try:
                self.controller_input_filter_beta = float(self.controller_input_filter_beta)
            except (TypeError, ValueError):
                self.controller_input_filter_beta = ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_BETA
            self.controller_input_filter_beta = max(
                ui_defaults.CONTROLLER_INPUT_FILTER_BETA_MIN,
                min(ui_defaults.CONTROLLER_INPUT_FILTER_BETA_MAX, self.controller_input_filter_beta),
            )
            try:
                self.controller_input_filter_gamma = float(self.controller_input_filter_gamma)
            except (TypeError, ValueError):
                self.controller_input_filter_gamma = ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_GAMMA
            self.controller_input_filter_gamma = max(
                ui_defaults.CONTROLLER_INPUT_FILTER_GAMMA_MIN,
                min(ui_defaults.CONTROLLER_INPUT_FILTER_GAMMA_MAX, self.controller_input_filter_gamma),
            )
            try:
                self.pid_controller_input_filter_alpha = float(self.pid_controller_input_filter_alpha)
            except (TypeError, ValueError):
                self.pid_controller_input_filter_alpha = ui_defaults.DEFAULT_PID_CONTROLLER_INPUT_FILTER_ALPHA
            self.pid_controller_input_filter_alpha = max(
                ui_defaults.CONTROLLER_INPUT_FILTER_ALPHA_MIN,
                min(ui_defaults.CONTROLLER_INPUT_FILTER_ALPHA_MAX, self.pid_controller_input_filter_alpha),
            )
            try:
                self.pid_controller_input_filter_beta = float(self.pid_controller_input_filter_beta)
            except (TypeError, ValueError):
                self.pid_controller_input_filter_beta = ui_defaults.DEFAULT_PID_CONTROLLER_INPUT_FILTER_BETA
            self.pid_controller_input_filter_beta = max(
                ui_defaults.CONTROLLER_INPUT_FILTER_BETA_MIN,
                min(ui_defaults.CONTROLLER_INPUT_FILTER_BETA_MAX, self.pid_controller_input_filter_beta),
            )
            try:
                self.pid_controller_input_filter_gamma = float(self.pid_controller_input_filter_gamma)
            except (TypeError, ValueError):
                self.pid_controller_input_filter_gamma = ui_defaults.DEFAULT_PID_CONTROLLER_INPUT_FILTER_GAMMA
            self.pid_controller_input_filter_gamma = max(
                ui_defaults.CONTROLLER_INPUT_FILTER_GAMMA_MIN,
                min(ui_defaults.CONTROLLER_INPUT_FILTER_GAMMA_MAX, self.pid_controller_input_filter_gamma),
            )
            try:
                self.mpc_controller_input_filter_alpha = float(self.mpc_controller_input_filter_alpha)
            except (TypeError, ValueError):
                self.mpc_controller_input_filter_alpha = ui_defaults.DEFAULT_MPC_CONTROLLER_INPUT_FILTER_ALPHA
            self.mpc_controller_input_filter_alpha = max(
                ui_defaults.CONTROLLER_INPUT_FILTER_ALPHA_MIN,
                min(ui_defaults.CONTROLLER_INPUT_FILTER_ALPHA_MAX, self.mpc_controller_input_filter_alpha),
            )
            try:
                self.mpc_controller_input_filter_beta = float(self.mpc_controller_input_filter_beta)
            except (TypeError, ValueError):
                self.mpc_controller_input_filter_beta = ui_defaults.DEFAULT_MPC_CONTROLLER_INPUT_FILTER_BETA
            self.mpc_controller_input_filter_beta = max(
                ui_defaults.CONTROLLER_INPUT_FILTER_BETA_MIN,
                min(ui_defaults.CONTROLLER_INPUT_FILTER_BETA_MAX, self.mpc_controller_input_filter_beta),
            )
            try:
                self.mpc_controller_input_filter_gamma = float(self.mpc_controller_input_filter_gamma)
            except (TypeError, ValueError):
                self.mpc_controller_input_filter_gamma = ui_defaults.DEFAULT_MPC_CONTROLLER_INPUT_FILTER_GAMMA
            self.mpc_controller_input_filter_gamma = max(
                ui_defaults.CONTROLLER_INPUT_FILTER_GAMMA_MIN,
                min(ui_defaults.CONTROLLER_INPUT_FILTER_GAMMA_MAX, self.mpc_controller_input_filter_gamma),
            )
            self.controller_input_filter_enabled = bool(self.controller_input_filter_enabled)

            try:
                self.controller_sampling_rate_hz = float(self.controller_sampling_rate_hz)
            except (TypeError, ValueError):
                self.controller_sampling_rate_hz = ui_defaults.DEFAULT_CONTROLLER_SAMPLING_RATE_HZ
            self.controller_sampling_rate_hz = max(
                ui_defaults.CONTROLLER_SAMPLING_RATE_MIN_HZ,
                min(ui_defaults.CONTROLLER_SAMPLING_RATE_MAX_HZ, self.controller_sampling_rate_hz),
            )
            try:
                self.pid_controller_sampling_rate_hz = float(self.pid_controller_sampling_rate_hz)
            except (TypeError, ValueError):
                self.pid_controller_sampling_rate_hz = ui_defaults.DEFAULT_PID_CONTROLLER_SAMPLING_RATE_HZ
            self.pid_controller_sampling_rate_hz = max(
                ui_defaults.CONTROLLER_SAMPLING_RATE_MIN_HZ,
                min(ui_defaults.CONTROLLER_SAMPLING_RATE_MAX_HZ, self.pid_controller_sampling_rate_hz),
            )
            try:
                self.mpc_controller_sampling_rate_hz = float(self.mpc_controller_sampling_rate_hz)
            except (TypeError, ValueError):
                self.mpc_controller_sampling_rate_hz = ui_defaults.DEFAULT_MPC_CONTROLLER_SAMPLING_RATE_HZ
            self.mpc_controller_sampling_rate_hz = max(
                ui_defaults.CONTROLLER_SAMPLING_RATE_MIN_HZ,
                min(ui_defaults.CONTROLLER_SAMPLING_RATE_MAX_HZ, self.mpc_controller_sampling_rate_hz),
            )

            if str(self.controller_type) == "MPC":
                self.controller_input_filter_method = ui_defaults.canonical_input_filter_method(
                    getattr(self, "mpc_controller_input_filter_method", ui_defaults.DEFAULT_MPC_CONTROLLER_INPUT_FILTER_METHOD)
                )
                self.controller_input_filter_alpha = float(self.mpc_controller_input_filter_alpha)
                self.controller_input_filter_beta = float(self.mpc_controller_input_filter_beta)
                self.controller_input_filter_gamma = float(self.mpc_controller_input_filter_gamma)
                self.controller_sampling_rate_hz = float(self.mpc_controller_sampling_rate_hz)
            else:
                self.controller_input_filter_method = ui_defaults.canonical_input_filter_method(
                    getattr(self, "pid_controller_input_filter_method", ui_defaults.DEFAULT_PID_CONTROLLER_INPUT_FILTER_METHOD)
                )
                self.controller_input_filter_alpha = float(self.pid_controller_input_filter_alpha)
                self.controller_input_filter_beta = float(self.pid_controller_input_filter_beta)
                self.controller_input_filter_gamma = float(self.pid_controller_input_filter_gamma)
                self.controller_sampling_rate_hz = float(self.pid_controller_sampling_rate_hz)

            if str(self.plot_layout_preset) not in ui_defaults.PLOT_LAYOUT_PRESETS:
                self.plot_layout_preset = ui_defaults.DEFAULT_PLOT_LAYOUT_PRESET
            self.save_name = Path(name).stem
            self._bump_params_version()
        self._set_last_used_profile(name)

        logger.info(
            "Loaded controller settings",
            extra={
                "event": "controller_config_loaded",
                "path": str(name),
            },
        )

    def delete_controller(self, name: str) -> bool:
        """Remove a controller config from disk and reset active profile if deleted."""
        ok, file_name = self.persistence.delete_controller_config(name)
        if not ok:
            return False

        with self.lock:
            if str(getattr(self, "active_profile", "")) == file_name:
                self.active_profile = ui_defaults.DEFAULT_CONTROLLER_CONFIG_FILENAME
            if str(getattr(self, "save_name", "")) == str(Path(file_name).stem):
                self.save_name = ui_defaults.DEFAULT_CONTROLLER_CONFIG_NAME
        return True

    @staticmethod
    def get_saved_configs():
        """List available controller config files in the config directory."""
        return PersistenceService(RUNTIME_PERSISTENCE_DIR, OPTIMIZATION_RESULTS_DIR).get_saved_configs()
