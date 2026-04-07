"""Runtime module for robot_grasp.ui.runtime.physics.mixins.bootstrap.

Role in runtime architecture:
    Coordinates physics-thread lifecycle, sensing, control cadence, and telemetry publishing.
Key collaborators:
    - `robot_grasp.config.paths.ASSETS_DIR`
    - `robot_grasp.config.runtime_logging.log_event`
    - `robot_grasp.robotics.robots.control_plugins.plugin_detection_report`
    - `robot_grasp.robotics.robots.control_plugins.resolve_robot_control_plugin`
Invariants and safety constraints:
    - Preserve lock-safe SharedState access boundaries between UI and physics threads.
    - Keep runtime state transitions explicit and deterministic across reset/start/stop operations.
"""


import logging

from robot_grasp.config.paths import ASSETS_DIR
from robot_grasp.config.runtime_logging import log_event
from robot_grasp.robotics.robots.control_plugins import (
    plugin_detection_report,
    resolve_robot_control_plugin,
)
from robot_grasp.robotics.robots.profiles import profile_detection_report
import robot_grasp.ui.runtime.shared.defaults as ui_defaults


logger = logging.getLogger(__name__)


class PhysicsThreadBootstrapMixin:
    """Initialize MuJoCo environment, controllers, and sensor processors for the physics thread."""
    def init_env(self):
        """Build or rebuild the active environment from current UI state.

        This method is called on startup and on reset. It refreshes sensor/
        actuator mappings, scenario setup, renderer, camera defaults, and the
        compatibility snapshot used by runtime debug output.
        """
        with self.state.lock:
            xml_rel_path = self.state.xml_file
            render_w = self.state.render_w
            render_h = self.state.render_h
            scenario_id = getattr(self.state, "scenario_id", ui_defaults.DEFAULT_SCENARIO_ID)
            preserve_camera_on_reset = bool(getattr(self.state, "preserve_camera_on_reset", False))

        log_event(
            logger,
            logging.INFO,
            "physics_env_loading",
            "Loading physics environment",
            xml_rel_path=str(xml_rel_path),
        )
        # Compute a per-XML compatibility summary used for both logs and UI debug.
        self.compatibility_info = profile_detection_report(xml_rel_path)
        self.control_plugin = resolve_robot_control_plugin(xml_rel_path)
        self.plugin_info = plugin_detection_report(xml_rel_path)
        log_event(
            logger,
            logging.INFO,
            "physics_env_compatibility_profile",
            "Resolved XML compatibility profile",
            detected_profile_id=str(self.compatibility_info.get("detected_profile_id") or "none"),
            profile_resolved=bool(self.compatibility_info.get("profile_resolved")),
            camera_profile=str(self.compatibility_info.get("camera_profile") or ""),
            fallback_defaults=bool(self.compatibility_info.get("using_fallback_defaults")),
        )
        log_event(
            logger,
            logging.INFO,
            "physics_env_control_plugin",
            "Resolved runtime control plugin",
            plugin_id=str(self.plugin_info.get("plugin_id") or ""),
            plugin_is_generic=bool(self.plugin_info.get("plugin_is_generic")),
            plugin_profile_match=bool(self.plugin_info.get("plugin_profile_match")),
        )
        xml_path = f"{ASSETS_DIR}/{xml_rel_path}"
        has_include, active_config, sensor_saturation_limits_enabled = self._resolve_active_sensor_config(xml_rel_path, xml_path)
        self._apply_sensor_state_buffers(active_config)
        self._create_env_instance(
            has_include,
            active_config,
            xml_path,
            sensor_saturation_limits_enabled=sensor_saturation_limits_enabled,
        )
        self._build_channel_classification_cache()
        self._refresh_sensor_signs(xml_rel_path)
        if bool(getattr(self.state, "headless_no_render", False)):
            self.renderer = None
            self.free_camera = None
        else:
            self._init_renderer(render_w, render_h)
        self._post_env_reset_updates(xml_rel_path, scenario_id)
        self._apply_default_camera_if_needed(xml_rel_path, preserve_camera_on_reset)

        with self.state.lock:
            self.state.preserve_camera_on_reset = False
        self._last_xml_rel_path = str(xml_rel_path)
        try:
            model_dt = float(getattr(self.env.model.opt, "timestep", self.sim_dt))
        except (TypeError, ValueError, AttributeError):
            model_dt = float(self.sim_dt)
        self.sim_dt = float(max(1e-6, model_dt))
        if hasattr(self, "_refresh_control_batch_steps"):
            self._refresh_control_batch_steps()
        else:
            self.control_steps = int(max(1, round((1.0 / float(self.control_rate)) / float(self.sim_dt))))
        self.sys_time = 0.0
        self._scenario_settle_started_at = None
        if hasattr(self, "_use_fast_forward_warmup") and self._use_fast_forward_warmup():
            self._fast_forward_warmup(self.post_reset_warmup_s)
            self._post_reset_warmup_remaining = 0
        else:
            self._post_reset_warmup_remaining = int(max(1, round(self.post_reset_warmup_s * self.control_rate)))
        self._reset_force_filter_state()
        self._reset_direct_open_loop_state()