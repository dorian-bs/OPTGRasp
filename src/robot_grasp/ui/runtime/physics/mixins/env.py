"""Environment creation and reset helpers for the physics runtime thread.

Role in runtime architecture:
    Builds the active simulation environment, applies sensor/object setup, and
    synchronizes runtime state after resets in the physics thread.
Key collaborators:
    - `robot_grasp.config.xml.builder.build_active_xml`
    - `robot_grasp.simulator.pinch_task.PinchTaskEnv`
    - `robot_grasp.ui.runtime.physics.sensor_config.build_active_sensor_config`
    - `robot_grasp.ui.runtime.shared.camera.apply_camera_config_to_state`
Invariants and safety constraints:
    - Preserve deterministic reset sequencing and scenario synchronization.
    - Keep SharedState access lock-safe when mutating cross-thread fields.
"""

import collections
import logging

import numpy as np
import mujoco

from robot_grasp.config.paths import DATA_DIR
from robot_grasp.config.xml.builder import build_active_xml
from robot_grasp.simulator.pinch_task import PinchTaskEnv
from robot_grasp.robotics.robots.profiles import default_camera_for_xml
from robot_grasp.robotics.sensing.sign_inference import (
    infer_gripper_force_sign,
    infer_sensor_force_signs,
)
from robot_grasp.robotics.control.inference.topology import infer_gripper_topology
from robot_grasp.robotics.sensing.factory import SensorProcessorCache
from robot_grasp.robotics.sensing.utils import (
    available_sensor_names_from_xml,
)
from robot_grasp.ui.runtime.physics.sensor_config import build_active_sensor_config
from robot_grasp.ui.runtime.shared.camera import apply_camera_config_to_state
import robot_grasp.ui.runtime.shared.defaults as ui_defaults


logger = logging.getLogger(__name__)


class PhysicsThreadEnvMixin:
    """Provide environment bootstrap utilities for the physics thread."""

    _sensor_processor_cache: SensorProcessorCache | None = None

    def _get_sensor_processor_cache(self) -> SensorProcessorCache | None:
        """Return an active SensorProcessorCache during optimization, else None."""
        if getattr(self, "_sensor_processor_cache", None) is None:
            self._sensor_processor_cache = SensorProcessorCache()
        return self._sensor_processor_cache

    def _clear_runtime_caches(self) -> None:
        """Clear all runtime caches. Call when optimization stops or XML changes."""
        from robot_grasp.config.xml.builder import clear_xml_cache
        from robot_grasp.simulator.pinch_task import clear_model_cache

        clear_xml_cache()
        clear_model_cache()
        if self._sensor_processor_cache is not None:
            self._sensor_processor_cache.clear()

    @staticmethod
    def _quat_mul_wxyz(q1, q2):
        w1, x1, y1, z1 = [float(v) for v in q1]
        w2, x2, y2, z2 = [float(v) for v in q2]
        return np.array(
            [
                (w1 * w2) - (x1 * x2) - (y1 * y2) - (z1 * z2),
                (w1 * x2) + (x1 * w2) + (y1 * z2) - (z1 * y2),
                (w1 * y2) - (x1 * z2) + (y1 * w2) + (z1 * x2),
                (w1 * z2) + (x1 * y2) - (y1 * x2) + (z1 * w2),
            ],
            dtype=np.float64,
        )

    def _apply_object_pose_noise(self):
        with self.state.lock:
            scale = float(getattr(self.state, "object_noise_scale", ui_defaults.DEFAULT_OBJECT_NOISE_SCALE))
        scale = float(np.clip(scale, ui_defaults.OBJECT_NOISE_SCALE_MIN, ui_defaults.OBJECT_NOISE_SCALE_MAX))
        if scale <= 1e-12 or self.env is None:
            return

        rng = getattr(self, "_noise_rng", None)
        if rng is None:
            return

        model = getattr(self.env, "model", None)
        data = getattr(self.env, "data", None)
        if model is None or data is None:
            return

        target_joint_ids = []
        for joint_id in range(int(getattr(model, "njnt", 0))):
            try:
                jtype = int(model.jnt_type[joint_id])
            except (TypeError, ValueError, IndexError, AttributeError):
                continue
            if jtype != int(mujoco.mjtJoint.mjJNT_FREE):
                continue

            joint_name = str(mujoco.mj_id2name(model, mujoco.mjtObj.mjOBJ_JOINT, int(joint_id)) or "")
            try:
                body_id = int(model.jnt_bodyid[joint_id])
            except (TypeError, ValueError, IndexError, AttributeError):
                body_id = -1
            body_name = str(mujoco.mj_id2name(model, mujoco.mjtObj.mjOBJ_BODY, int(body_id)) or "") if body_id >= 0 else ""
            haystack = f"{joint_name} {body_name}".lower()
            if any(token in haystack for token in ("cube", "box", "object", "block")):
                target_joint_ids.append(int(joint_id))

        if not target_joint_ids:
            return

        pos_std = float(0.003 * scale)
        pos_max = float(0.015 * scale)
        rot_std = float(np.deg2rad(2.5 * scale))

        for joint_id in target_joint_ids:
            try:
                qpos_adr = int(model.jnt_qposadr[joint_id])
            except (TypeError, ValueError, IndexError, AttributeError):
                continue
            if qpos_adr < 0 or (qpos_adr + 7) > int(data.qpos.shape[0]):
                continue

            base_pos = np.asarray(model.qpos0[qpos_adr:qpos_adr + 3], dtype=np.float64).reshape(3)
            base_quat = np.asarray(model.qpos0[qpos_adr + 3:qpos_adr + 7], dtype=np.float64).reshape(4)

            dpos = np.asarray(rng.normal(0.0, pos_std, size=3), dtype=np.float64)
            dpos = np.clip(dpos, -pos_max, pos_max)
            noisy_pos = base_pos + dpos

            axis = np.asarray(rng.normal(0.0, 1.0, size=3), dtype=np.float64)
            axis_norm = float(np.linalg.norm(axis))
            if axis_norm <= 1e-9:
                axis = np.array([1.0, 0.0, 0.0], dtype=np.float64)
            else:
                axis = axis / axis_norm
            angle = float(rng.normal(0.0, rot_std))
            half_angle = 0.5 * angle
            dquat = np.array(
                [
                    float(np.cos(half_angle)),
                    float(axis[0] * np.sin(half_angle)),
                    float(axis[1] * np.sin(half_angle)),
                    float(axis[2] * np.sin(half_angle)),
                ],
                dtype=np.float64,
            )

            noisy_quat = self._quat_mul_wxyz(dquat, base_quat)
            quat_norm = float(np.linalg.norm(noisy_quat))
            if quat_norm > 1e-9:
                noisy_quat = noisy_quat / quat_norm
            else:
                noisy_quat = np.array([1.0, 0.0, 0.0, 0.0], dtype=np.float64)

            data.qpos[qpos_adr:qpos_adr + 3] = noisy_pos
            data.qpos[qpos_adr + 3:qpos_adr + 7] = noisy_quat

        mujoco.mj_forward(model, data)

    def _resolve_active_sensor_config(self, xml_rel_path, xml_path):
        available_sensors = available_sensor_names_from_xml(xml_path)
        has_include, sensor_layout, active_config, active_sensor_names, saturation_limits_enabled = build_active_sensor_config(
            state=self.state,
            test_config=self.test_config,
            xml_rel_path=xml_rel_path,
            xml_path=xml_path,
            available_sensors=set(available_sensors),
            tactile_tokens=self._plugin_tactile_tokens(),
        )
        self.sensor_layout = sensor_layout
        self.active_sensor_config = dict(active_config)
        self.active_sensor_names = list(active_sensor_names)
        return has_include, active_config, saturation_limits_enabled

    def _apply_sensor_state_buffers(self, active_config):
        tactile_tokens = self._plugin_tactile_tokens()
        tactile_channels = sorted([
            s for s in self.active_sensor_names
            if any(tok in str(s).lower() for tok in tactile_tokens)
        ])
        torque_channels = sorted([
            s for s in self.active_sensor_names
            if s in set(self.sensor_layout.torque_channels)
        ])
        history_maxlen = self.state.plot_data["time"].maxlen if "time" in self.state.plot_data else None
        adc_bounds = None  # stub removed: sensor_measurement_bounds was never implemented
        force_bounds = None  # stub removed: sensor_force_bounds was never implemented

        with self.state.lock:
            for deque_buf in self.state.plot_data.values():
                deque_buf.clear()
            runtime_queue = getattr(self.state, "runtime_sample_queue", None)
            if runtime_queue is not None:
                runtime_queue.clear()
                self.state.runtime_sample_seq = 0
                self.state.runtime_sample_drop_count = 0
            tf_queue = getattr(self.state, "target_force_full_queue", None)
            if tf_queue is not None:
                tf_queue.clear()
            tf_time_buf = getattr(self.state, "plot_data_target_force_full_time", None)
            if tf_time_buf is not None:
                tf_time_buf.clear()
            tf_val_buf = getattr(self.state, "plot_data_target_force_full_value", None)
            if tf_val_buf is not None:
                tf_val_buf.clear()

            self.state.tactile_channels = tactile_channels
            self.state.tactile_data = {
                k: collections.deque(maxlen=history_maxlen)
                for k in tactile_channels
            }
            self.state.tactile_data_noisy = {
                k: collections.deque(maxlen=history_maxlen)
                for k in tactile_channels
            }
            self.state.tactile_force_data = {
                k: collections.deque(maxlen=history_maxlen)
                for k in tactile_channels
            }

            self.state.torque_channels = torque_channels
            self.state.torque_data = {
                k: collections.deque(maxlen=history_maxlen)
                for k in torque_channels
            }
            if adc_bounds is not None:
                self.state.adc_y_min, self.state.adc_y_max = adc_bounds
            if force_bounds is not None:
                self.state.force_y_min, self.state.force_y_max = force_bounds
            self.state.debug_info = {}

    def _create_env_instance(self, has_include, active_config, xml_path, sensor_saturation_limits_enabled=ui_defaults.DEFAULT_SENSOR_SATURATION_LIMITS_ENABLED):
        with self.state.lock:
            object_material_preset = str(
                getattr(
                    self.state,
                    "grasped_object_material_preset",
                    getattr(ui_defaults, "DEFAULT_OBJECT_MATERIAL_PRESET", "balanced"),
                )
            )
            object_material_override = dict(
                getattr(self.state, "grasped_object_material_override_params", {}) or {}
            )
            strict_sensor_mode = bool(
                getattr(self.state, "sensor_model_strict_mode", getattr(ui_defaults, "DEFAULT_SENSOR_MODEL_STRICT_MODE", False))
                or getattr(self.state, "optimization_running", False)
                or getattr(self.state, "validation_running", False)
                or getattr(self.state, "headless_no_render", False)
            )
            is_optimization = bool(getattr(self.state, "optimization_running", False))
        object_material_preset = ui_defaults.canonical_object_material_preset(object_material_preset)
        if object_material_override:
            object_material_params = dict(object_material_override)
        else:
            object_material_params = ui_defaults.object_material_preset_params(object_material_preset)
        object_config = ui_defaults.object_config_from_state(self.state)
        xml_string = build_active_xml(
            xml_path,
            self.active_sensor_names,
            sensor_config=active_config,
            object_material_params=object_material_params,
            object_config=object_config,
        )
        sp_cache = self._get_sensor_processor_cache() if is_optimization else None
        include_tangential = not is_optimization

        # Free the old environment before allocating a new one to reduce peak
        # memory.  With 32 parallel workers this prevents transient 2x memory
        # spikes that can trigger MuJoCo "Could not allocate memory" errors.
        old_env = getattr(self, "env", None)
        if old_env is not None:
            self.env = None
            del old_env

        if has_include:
            self.env = PinchTaskEnv(
                xml_string,
                active_config,
                xml_path=xml_path,
                sensor_saturation_limits_enabled=sensor_saturation_limits_enabled,
                load_from_path=True,
                sensor_strict_mode=strict_sensor_mode,
                sensor_processor_cache=sp_cache,
                include_tangential_forces=include_tangential,
            )
        else:
            self.env = PinchTaskEnv(
                xml_string,
                active_config,
                xml_path=xml_path,
                sensor_saturation_limits_enabled=sensor_saturation_limits_enabled,
                sensor_strict_mode=strict_sensor_mode,
                sensor_processor_cache=sp_cache,
                include_tangential_forces=include_tangential,
            )

    def _refresh_sensor_signs(self, xml_rel_path):
        self.gripper_force_sign = float(infer_gripper_force_sign(xml_rel_path))
        with self.state.lock:
            sign_mode = str(getattr(self.state, "sensor_sign_mode", ui_defaults.DEFAULT_SENSOR_SIGN_MODE_FALLBACK) or ui_defaults.DEFAULT_SENSOR_SIGN_MODE_FALLBACK).strip().lower()

        if sign_mode == "normalized":
            self.sensor_force_signs = infer_sensor_force_signs(
                xml_rel_path,
                self.active_sensor_names,
                default_sign=1.0,
            )
            self.tactile_force_sign = float(self.sensor_force_signs.get("__tactile__", 1.0))
        else:
            self.sensor_force_signs = {}
            self.tactile_force_sign = 1.0

    def _init_renderer(self, render_w, render_h):
        if self.renderer is not None:
            self.renderer.close()
            self.renderer = None

        try:
            self.renderer = mujoco.Renderer(self.env.model, height=render_h, width=render_w)
            self.free_camera = mujoco.MjvCamera()
            mujoco.mjv_defaultCamera(self.free_camera)
        except (RuntimeError, TypeError, ValueError) as e:
            logger.warning(
                "Could not initialize renderer",
                exc_info=True,
                extra={
                    "event": "renderer_init_failed",
                    "error": str(e),
                    "render_w": int(render_w),
                    "render_h": int(render_h),
                },
            )

    def _apply_default_camera_if_needed(self, xml_rel_path, preserve_camera_on_reset):
        keep_current_camera = (
            preserve_camera_on_reset
            and self._last_xml_rel_path is not None
            and str(self._last_xml_rel_path) == str(xml_rel_path)
        )
        if keep_current_camera:
            return

        camera_cfg = default_camera_for_xml(xml_rel_path)
        if not camera_cfg:
            return

        apply_camera_config_to_state(self.state, camera_cfg, allow_height_fallback=False)

    def _post_env_reset_updates(self, xml_rel_path, scenario_id):
        self.env.reset()
        # Explicitly zero ctrl array after reset for stability (defensive against
        # model-specific initialization quirks or MuJoCo version differences).
        if self.env is not None and hasattr(self.env, "data"):
            self.env.data.ctrl[:] = 0.0
        self._apply_object_pose_noise()
        self._detect_actuator_layout()
        self.gripper_topology = infer_gripper_topology(
            self.env.model,
            xml_rel_path=xml_rel_path,
            lift_actuator_idx=self.lift_actuator_idx,
            fallback_gripper_idx=self.gripper_actuator_idx,
            gripper_tokens=self._plugin_gripper_tokens(),
        )
        self._refresh_additional_gripper_actuators()
        self._refresh_lift_control_bounds()
        self._init_lift_command_state()
        self.lift_zero_offset = self._compute_lift_zero_offset()
        torque_bounds = self._torque_default_bounds_from_model()
        if torque_bounds is not None:
            with self.state.lock:
                self.state.torque_y_min, self.state.torque_y_max = torque_bounds

        self.scenario_player.configure(
            scenario_id=scenario_id,
            xml_rel_path=xml_rel_path,
            nu=self.env.model.nu,
        )
        self._active_scenario_id = self.scenario_player.scenario_id
