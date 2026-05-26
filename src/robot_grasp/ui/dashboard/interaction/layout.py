"""Runtime module for robot_grasp.ui.dashboard.interaction.layout.

Role in runtime architecture:
    Implements dashboard interaction, layout, persistence, and visualization adapters.
Key collaborators:
    - `robot_grasp.config.scenarios.list_scenario_labels`
    - `robot_grasp.config.scenarios.scenario_id_to_label`
    - `robot_grasp.config.scenarios.scenario_label_to_id`
    - `robot_grasp.robotics.sensing.defaults`
Invariants and safety constraints:
    - Preserve lock-safe SharedState access boundaries between UI and physics threads.
    - Keep runtime state transitions explicit and deterministic across reset/start/stop operations.
"""

import logging

import dearpygui.dearpygui as dpg
import numpy as np

from robot_grasp.config.runtime_logging import log_event
from robot_grasp.config.scenarios import (
    is_position_trajectory_scenario,
    list_scenario_labels,
    scenario_id_to_label,
    scenario_label_to_id,
)
from robot_grasp.optimization.fitness_grid import (
    FITNESS_GRID_COMPONENTS,
    FITNESS_GRID_SAMPLE_COUNT_MAX,
    FITNESS_GRID_SAMPLE_COUNT_MIN,
)
from robot_grasp.robotics.sensing import defaults as sensor_defaults
from robot_grasp.simulator import object_xml_library as _object_xml_library
import robot_grasp.ui.runtime.shared.defaults as ui_defaults
from robot_grasp.ui.dashboard.helpers.layout_geometry import compute_responsive_layout_metrics


logger = logging.getLogger(__name__)


FITNESS_GRID_SAMPLE_UI_MAX = min(int(FITNESS_GRID_SAMPLE_COUNT_MAX), 99)
FITNESS_GRID_SAMPLE_CHOICES = [
    str(value)
    for value in range(int(FITNESS_GRID_SAMPLE_COUNT_MIN), int(FITNESS_GRID_SAMPLE_UI_MAX) + 1)
]


class UILayoutMixin:
    """Construct dashboard widgets, panels, and responsive layout configuration."""
    _PLOT_AXIS_CONTROL_SPECS = (
        ("force", "Force Axis"),
        ("adc", "ADC Axis"),
        ("torque", "Torque Axis"),
        ("diag", "Diag Axis"),
    )

    def _build_plot_axis_controls(self, axis_key: str) -> None:
        """Build the per-axis y-limit controls (auto checkbox, min/max inputs)."""
        axis = str(axis_key or "").strip().lower()
        if not axis:
            return

        auto_attr = f"{axis}_auto_ylim"
        y_min_attr = f"{axis}_y_min"
        y_max_attr = f"{axis}_y_max"

        auto_tag = f"ui_{axis}_auto_ylim"
        y_min_tag = f"ui_{axis}_y_min"
        y_max_tag = f"ui_{axis}_y_max"

        dpg.add_checkbox(
            label="Auto Y",
            default_value=bool(getattr(self.state, auto_attr, True)),
            callback=self._set_var,
            user_data=auto_attr,
            tag=auto_tag,
        )
        with dpg.group(horizontal=True):
            dpg.add_input_float(
                label="Y Min",
                default_value=float(getattr(self.state, y_min_attr, 0.0)),
                callback=self._set_var,
                user_data=y_min_attr,
                width=150,
                tag=y_min_tag,
            )
            dpg.add_input_float(
                label="Y Max",
                default_value=float(getattr(self.state, y_max_attr, 1.0)),
                callback=self._set_var,
                user_data=y_max_attr,
                width=150,
                tag=y_max_tag,
            )

    def _get_viewport_height(self) -> int:
        """Return the current viewport height in pixels, falling back to 900 on error."""
        fn_names = [
            "get_viewport_client_height",
            "get_viewport_height",
        ]
        for fn_name in fn_names:
            if hasattr(dpg, fn_name):
                try:
                    val = int(getattr(dpg, fn_name)())
                    if val > 0:
                        return val
                except (SystemError, RuntimeError, TypeError, ValueError):
                    log_event(logger, logging.DEBUG, "viewport_height_query_failed", "Viewport height query failed", fn_name=str(fn_name))
                    continue
        return 900

    def _get_viewport_width(self) -> int:
        """Return the current viewport width in pixels, falling back to 1600 on error."""
        fn_names = [
            "get_viewport_client_width",
            "get_viewport_width",
        ]
        for fn_name in fn_names:
            if hasattr(dpg, fn_name):
                try:
                    val = int(getattr(dpg, fn_name)())
                    if val > 0:
                        return val
                except (SystemError, RuntimeError, TypeError, ValueError):
                    log_event(logger, logging.DEBUG, "viewport_width_query_failed", "Viewport width query failed", fn_name=str(fn_name))
                    continue
        return 1600

    def _apply_responsive_layout(self, force: bool = False) -> None:
        """Resize panels and plots to match current viewport dimensions."""
        vw = max(900, int(self._get_viewport_width()))
        vh = max(640, int(self._get_viewport_height()))
        camera_pad = 0
        button_gap = 4

        left_ratio = 0.30 if vw < 1300 else 0.27
        left_w = int(np.clip(vw * left_ratio, 400, 460))

        left_inner_w = left_w
        if dpg.does_item_exist(self.left_panel_tag):
            try:
                rect_w, _ = dpg.get_item_rect_size(self.left_panel_tag)
                if rect_w > 64:
                    left_inner_w = int(rect_w)
            except (SystemError, RuntimeError):
                log_event(logger, logging.DEBUG, "left_panel_rect_size_failed", "Left panel rect size query failed", tag=str(self.left_panel_tag))

        camera_panel_w = left_inner_w
        if dpg.does_item_exist(self.camera_panel_tag):
            try:
                rect_w, _ = dpg.get_item_rect_size(self.camera_panel_tag)
                if rect_w > 64:
                    camera_panel_w = int(rect_w)
            except (SystemError, RuntimeError):
                log_event(logger, logging.DEBUG, "camera_panel_rect_size_failed", "Camera panel rect size query failed", tag=str(self.camera_panel_tag))

        # Size plots from the actual graph panel when available so titles/axes fit
        # without manual padding hacks or persistent edge gaps.
        right_w = max(620, vw - left_w - 8)
        right_h = max(460, vh - 24)
        if dpg.does_item_exist(self.right_panel_tag):
            try:
                rect_w, rect_h = dpg.get_item_rect_size(self.right_panel_tag)
                if rect_w > 64:
                    right_w = int(rect_w)
                if rect_h > 64:
                    right_h = int(rect_h)
            except (SystemError, RuntimeError):
                log_event(logger, logging.DEBUG, "right_panel_rect_size_failed", "Right panel rect size query failed", tag=str(self.right_panel_tag))

        metrics = compute_responsive_layout_metrics(
            viewport_width=vw,
            viewport_height=vh,
            left_inner_width=left_inner_w,
            camera_panel_width=camera_panel_w,
            right_panel_width=right_w,
            right_panel_height=right_h,
            image_cap=int(self.camera_image_size_regular),
            camera_pad=int(camera_pad),
            button_gap=int(button_gap),
        )

        sig = (*metrics.signature, int(left_inner_w), int(camera_panel_w), int(right_w), int(right_h), int(camera_pad))
        if (not force) and (sig == self._responsive_layout_sig):
            return

        if dpg.does_item_exist(self.dashboard_window_tag):
            dpg.configure_item(self.dashboard_window_tag, width=metrics.viewport_width, height=metrics.viewport_height)
        if dpg.does_item_exist(self.left_panel_tag):
            dpg.configure_item(self.left_panel_tag, width=metrics.left_width)
        if dpg.does_item_exist(self.camera_panel_tag):
            dpg.configure_item(self.camera_panel_tag, height=metrics.panel_height)
        if dpg.does_item_exist(self.camera_image_tag):
            dpg.configure_item(self.camera_image_tag, width=metrics.image_size, height=metrics.image_size)
        if dpg.does_item_exist("ui_camera_help"):
            dpg.configure_item("ui_camera_help", wrap=metrics.helper_wrap)
        if dpg.does_item_exist("ui_btn_pause"):
            dpg.configure_item("ui_btn_pause", width=metrics.button_width)
        if dpg.does_item_exist("ui_btn_reset_env"):
            dpg.configure_item("ui_btn_reset_env", width=metrics.button_width)
        if dpg.does_item_exist("ui_opt_speed_scale"):
            dpg.configure_item("ui_opt_speed_scale", width=max(80, 2 * metrics.button_width - 50))

        for plot_tag in (
            "plot_force_tracking",
            "plot_adc",
            "plot_torque",
            "plot_diag",
            "plot_force_location",
            "plot_optimization",
            "plot_optimization_evolution",
        ):
            if dpg.does_item_exist(plot_tag):
                dpg.configure_item(plot_tag, width=metrics.plot_width, height=metrics.plot_height)

        self._responsive_layout_sig = sig

    def _build_global_theme(self) -> None:
        """Build and bind DearPyGui global and panel themes."""
        with dpg.theme() as global_theme:
            with dpg.theme_component(dpg.mvAll):
                dpg.add_theme_color(dpg.mvThemeCol_WindowBg, (25, 25, 25, 255))
            with dpg.theme_component(dpg.mvPlot):
                dpg.add_theme_color(dpg.mvPlotCol_PlotBg, (18, 18, 18, 255), category=dpg.mvThemeCat_Plots)
        dpg.bind_theme(global_theme)

        with dpg.theme() as right_panel_theme:
            with dpg.theme_component(dpg.mvAll):
                dpg.add_theme_style(dpg.mvStyleVar_WindowPadding, 0, 0)
                dpg.add_theme_style(dpg.mvStyleVar_ItemSpacing, 0, 0)
        self._right_panel_theme = right_panel_theme

        with dpg.theme() as left_panel_theme:
            with dpg.theme_component(dpg.mvChildWindow):
                dpg.add_theme_style(dpg.mvStyleVar_WindowPadding, 0, 0)
                dpg.add_theme_style(dpg.mvStyleVar_ItemSpacing, 0, 4)
        self._left_panel_theme = left_panel_theme

        with dpg.theme() as camera_panel_theme:
            with dpg.theme_component(dpg.mvChildWindow):
                dpg.add_theme_style(dpg.mvStyleVar_WindowPadding, 0, 4)
            with dpg.theme_component(dpg.mvAll):
                dpg.add_theme_style(dpg.mvStyleVar_ItemSpacing, 4, 4)
        self._camera_panel_theme = camera_panel_theme

    def _build_texture_registry(self) -> None:
        """Build the DearPyGui texture registry with a placeholder camera texture."""
        h, w = self.state.render_h, self.state.render_w
        with dpg.texture_registry(show=False):
            dummy_tex = np.zeros(w * h * 4, dtype=np.float32)
            dpg.add_dynamic_texture(width=w, height=h, default_value=dummy_tex, tag=self.tex_tag)

    def _build_dashboard_window(self, compact_slider_w: int, compact_combo_w: int, compact_action_btn_w: int) -> None:
        """Build the main dashboard window with left-panel controls and right-panel plots."""
        icon_btn_w = 50
        with dpg.window(label="Tuning Dashboard", width=1600, height=900, no_collapse=True, no_close=True, no_move=True, tag=self.dashboard_window_tag):
            with dpg.group(horizontal=True):
                with dpg.child_window(width=420, border=True, tag=self.left_panel_tag):
                    dpg.bind_item_theme(self.left_panel_tag, self._left_panel_theme)
                    with dpg.child_window(height=500, border=False, no_scrollbar=True, no_scroll_with_mouse=True, tag=self.camera_panel_tag):
                        dpg.bind_item_theme(self.camera_panel_tag, self._camera_panel_theme)
                        dpg.add_text("LIVE SIMULATION PREVIEW")
                        dpg.add_separator()

                        dpg.add_image(self.tex_tag, width=400, height=400, tag=self.camera_image_tag)
                        dpg.add_text(
                            "Shift+drag: orbit | Ctrl+drag: zoom | Shift+Ctrl+drag: up/down | Ctrl+P: pause/resume | Ctrl+R: reset",
                            color=(170, 170, 170, 255),
                            wrap=390,
                            tag="ui_camera_help",
                        )

                        with dpg.handler_registry(tag=self.camera_handlers_tag):
                            dpg.add_mouse_move_handler(callback=self._on_camera_mouse_move)
                            dpg.add_mouse_wheel_handler(callback=self._on_camera_mouse_wheel)
                            if hasattr(dpg, "add_key_press_handler") and hasattr(dpg, "mvKey_P"):
                                dpg.add_key_press_handler(key=dpg.mvKey_P, callback=self._on_shortcut_pause)
                            if hasattr(dpg, "add_key_press_handler") and hasattr(dpg, "mvKey_R"):
                                dpg.add_key_press_handler(key=dpg.mvKey_R, callback=self._on_shortcut_reset)

                        with dpg.group(horizontal=True):
                            dpg.add_button(label="Pause Sim", callback=self._toggle_mode, width=190, tag="ui_btn_pause")
                            dpg.add_button(label="Reset Env", callback=self._trigger_reset, width=190, tag="ui_btn_reset_env")
                        with dpg.group(horizontal=True):
                            dpg.add_slider_float(
                                label="",
                                default_value=float(getattr(self, "optimization_runtime_speed_scale", ui_defaults.DEFAULT_OPTIMIZATION_RUNTIME_SPEED_SCALE)),
                                min_value=float(ui_defaults.OPTIMIZATION_RUNTIME_SPEED_SCALE_MIN),
                                max_value=float(ui_defaults.OPTIMIZATION_RUNTIME_SPEED_SCALE_MAX),
                                callback=self._set_optimization_param,
                                user_data="optimization_runtime_speed_scale",
                                width=322,
                                format="Speed %.1fx",
                                tag="ui_opt_speed_scale",
                            )
                            dpg.add_button(label="Reset", callback=self._reset_optimization_speed_scale, width=50, tag="ui_btn_opt_reset_speed")

                    with dpg.child_window(height=-1, autosize_x=True, border=False, horizontal_scrollbar=False, tag="ui_controls_scroll"):
                        self._refresh_xml_control_schema(self.state.xml_file, reset_values=False)

                        with dpg.tab_bar(tag="ui_main_tab_bar"):
                            # ── Global tab ──────────────────────────────────────
                            with dpg.tab(label="Global", tag="ui_sim_config_tab"):
                                saved_setup_recipes = self.state.get_saved_setup_recipes()
                                default_setup_recipe = self.state.get_last_used_setup_recipe()
                                if default_setup_recipe not in saved_setup_recipes and saved_setup_recipes:
                                    default_setup_recipe = saved_setup_recipes[0]
                                if default_setup_recipe:
                                    self.state.active_setup_recipe = default_setup_recipe
                                recipe_items = saved_setup_recipes if saved_setup_recipes else [""]

                                # ── Noise ──
                                with dpg.collapsing_header(label="Noise", default_open=True, tag="ui_global_noise_header"):
                                    dpg.add_checkbox(
                                        label="Master Noise Toggle",
                                        default_value=bool(getattr(self.state, "sensor_noise_master_enabled", getattr(ui_defaults, "DEFAULT_SENSOR_NOISE_MASTER_ENABLED", False))),
                                        callback=self._set_all_sensor_noise_components_enabled,
                                        tag="ui_noise_all_enabled",
                                    )
                                    with dpg.tree_node(label="Sensor Noise Components", default_open=False, tag="ui_sensor_noise_components_rollup"):
                                        with dpg.tooltip(parent="ui_sensor_noise_components_rollup"):
                                            dpg.add_text("Enable and stack multiple noise effects for more realistic signals.", wrap=300)

                                        dpg.add_checkbox(
                                            label="White Noise",
                                            default_value=bool(getattr(self.state, "sensor_noise_white_enabled", False)),
                                            callback=self._set_var,
                                            user_data="sensor_noise_white_enabled",
                                            tag="ui_noise_white_enabled",
                                        )
                                        with dpg.tooltip(parent="ui_noise_white_enabled"):
                                            dpg.add_text(str(ui_defaults.SENSOR_NOISE_COMPONENT_DESCRIPTIONS.get("white", "")), wrap=300)
                                        dpg.add_slider_float(
                                            label="White Scale",
                                            default_value=float(getattr(self.state, "sensor_noise_white_scale", 0.0)),
                                            min_value=ui_defaults.SENSOR_NOISE_SCALE_MIN,
                                            max_value=ui_defaults.SENSOR_NOISE_SCALE_MAX,
                                            format="%.3f",
                                            callback=self._set_var,
                                            user_data="sensor_noise_white_scale",
                                            width=compact_slider_w,
                                            tag="ui_noise_white_scale",
                                        )

                                        dpg.add_checkbox(
                                            label="Pink Noise",
                                            default_value=bool(getattr(self.state, "sensor_noise_pink_enabled", False)),
                                            callback=self._set_var,
                                            user_data="sensor_noise_pink_enabled",
                                            tag="ui_noise_pink_enabled",
                                        )
                                        with dpg.tooltip(parent="ui_noise_pink_enabled"):
                                            dpg.add_text(str(ui_defaults.SENSOR_NOISE_COMPONENT_DESCRIPTIONS.get("pink", "")), wrap=300)
                                        dpg.add_slider_float(
                                            label="Pink Scale",
                                            default_value=float(getattr(self.state, "sensor_noise_pink_scale", 0.0)),
                                            min_value=ui_defaults.SENSOR_NOISE_SCALE_MIN,
                                            max_value=ui_defaults.SENSOR_NOISE_SCALE_MAX,
                                            format="%.3f",
                                            callback=self._set_var,
                                            user_data="sensor_noise_pink_scale",
                                            width=compact_slider_w,
                                            tag="ui_noise_pink_scale",
                                        )

                                        dpg.add_checkbox(
                                            label="Quantization",
                                            default_value=bool(getattr(self.state, "sensor_noise_quantization_enabled", False)),
                                            callback=self._set_var,
                                            user_data="sensor_noise_quantization_enabled",
                                            tag="ui_noise_quantization_enabled",
                                        )
                                        with dpg.tooltip(parent="ui_noise_quantization_enabled"):
                                            dpg.add_text(str(ui_defaults.SENSOR_NOISE_COMPONENT_DESCRIPTIONS.get("quantization", "")), wrap=300)
                                        dpg.add_slider_float(
                                            label="Quantization Scale",
                                            default_value=float(getattr(self.state, "sensor_noise_quantization_scale", 0.0)),
                                            min_value=ui_defaults.SENSOR_NOISE_SCALE_MIN,
                                            max_value=ui_defaults.SENSOR_NOISE_SCALE_MAX,
                                            format="%.3f",
                                            callback=self._set_var,
                                            user_data="sensor_noise_quantization_scale",
                                            width=compact_slider_w,
                                            tag="ui_noise_quantization_scale",
                                        )

                                        dpg.add_checkbox(
                                            label="Impulse Spikes",
                                            default_value=bool(getattr(self.state, "sensor_noise_impulse_enabled", False)),
                                            callback=self._set_var,
                                            user_data="sensor_noise_impulse_enabled",
                                            tag="ui_noise_impulse_enabled",
                                        )
                                        with dpg.tooltip(parent="ui_noise_impulse_enabled"):
                                            dpg.add_text(str(ui_defaults.SENSOR_NOISE_COMPONENT_DESCRIPTIONS.get("impulse", "")), wrap=300)
                                        dpg.add_slider_float(
                                            label="Impulse Scale",
                                            default_value=float(getattr(self.state, "sensor_noise_impulse_scale", 0.0)),
                                            min_value=ui_defaults.SENSOR_NOISE_SCALE_MIN,
                                            max_value=ui_defaults.SENSOR_NOISE_SCALE_MAX,
                                            format="%.3f",
                                            callback=self._set_var,
                                            user_data="sensor_noise_impulse_scale",
                                            width=compact_slider_w,
                                            tag="ui_noise_impulse_scale",
                                        )
                                    dpg.add_slider_float(
                                        label="Object Pose Noise Scale",
                                        default_value=float(getattr(self.state, "object_noise_scale", ui_defaults.DEFAULT_OBJECT_NOISE_SCALE)),
                                        min_value=ui_defaults.OBJECT_NOISE_SCALE_MIN,
                                        max_value=ui_defaults.OBJECT_NOISE_SCALE_MAX,
                                        format="%.3f",
                                        callback=self._set_var,
                                        user_data="object_noise_scale",
                                        width=compact_slider_w,
                                        tag="ui_object_noise_scale",
                                    )
                                    with dpg.group(horizontal=True):
                                        dpg.add_button(
                                            label="Reset Sensor Noise",
                                            callback=self._reset_sensor_noise_settings,
                                            width=compact_action_btn_w,
                                        )
                                        dpg.add_button(
                                            label="Reset Object Noise",
                                            callback=self._reset_object_noise_settings,
                                            width=compact_action_btn_w,
                                        )

                                # ── Scenario ──
                                with dpg.collapsing_header(label="Scenario", default_open=True, tag="ui_global_scenario_header"):
                                    dpg.add_combo(
                                        list_scenario_labels(),
                                        default_value=scenario_id_to_label(self.state.scenario_id),
                                        label="Edit Scenario",
                                        callback=self._on_scenario_tuning_edit_change,
                                        width=compact_combo_w,
                                        tag="ui_scenario_tuning_edit_combo",
                                    )
                                    dpg.add_input_float(
                                        label="End Time (s)",
                                        default_value=float(getattr(self.state, "scenario_end_time_s", getattr(ui_defaults, "DEFAULT_SCENARIO_END_TIME_S", 8.0))),
                                        callback=self._set_scenario_tuning_field,
                                        user_data="end_time_s",
                                        width=compact_slider_w,
                                        format="%.3f",
                                        tag="ui_scenario_end_time_s",
                                    )
                                    dpg.add_input_float(
                                        label="Max Force (N)",
                                        default_value=float(getattr(self.state, "scenario_max_force_n", getattr(ui_defaults, "DEFAULT_SCENARIO_MAX_FORCE_N", 1.0))),
                                        callback=self._set_scenario_tuning_field,
                                        user_data="max_force_n",
                                        width=compact_slider_w,
                                        format="%.3f",
                                        tag="ui_scenario_max_force_n",
                                    )
                                    dpg.add_input_float(
                                        label="Max Displacement (deg)",
                                        default_value=float(
                                            getattr(
                                                self.state,
                                                "scenario_max_displacement_deg",
                                                getattr(ui_defaults, "DEFAULT_SCENARIO_MAX_DISPLACEMENT_DEG", 30.0),
                                            )
                                        ),
                                        callback=self._set_scenario_tuning_field,
                                        user_data="max_displacement_deg",
                                        width=compact_slider_w,
                                        format="%.2f",
                                        min_value=float(getattr(ui_defaults, "SCENARIO_MAX_DISPLACEMENT_MIN_DEG", 0.0)),
                                        max_value=float(getattr(ui_defaults, "SCENARIO_MAX_DISPLACEMENT_MAX_DEG", 90.0)),
                                        min_clamped=True,
                                        max_clamped=True,
                                        tag="ui_scenario_max_displacement_deg",
                                    )

                                # ── Physics ──
                                with dpg.collapsing_header(label="Physics", default_open=True, tag="ui_global_physics_header"):
                                    dpg.add_slider_float(
                                        label="Gravity Scale",
                                        default_value=float(getattr(self.state, "gravity_scale", ui_defaults.DEFAULT_GRAVITY_SCALE)),
                                        min_value=ui_defaults.GRAVITY_SCALE_MIN,
                                        max_value=ui_defaults.GRAVITY_SCALE_MAX,
                                        format="%.2fx",
                                        callback=self._set_var,
                                        user_data="gravity_scale",
                                        width=compact_slider_w,
                                        tag="ui_gravity_scale",
                                    )
                                    dpg.add_combo(
                                        list(getattr(ui_defaults, "OBJECT_MATERIAL_PRESET_OPTIONS", ("balanced",))),
                                        default_value=str(
                                            getattr(
                                                self.state,
                                                "grasped_object_material_preset",
                                                getattr(ui_defaults, "DEFAULT_OBJECT_MATERIAL_PRESET", "balanced"),
                                            )
                                        ),
                                        label="Material Preset",
                                        callback=self._set_var,
                                        user_data="grasped_object_material_preset",
                                        width=compact_combo_w,
                                        tag="ui_grasped_object_material_preset",
                                    )
                                    dpg.add_combo(
                                        list(getattr(ui_defaults, "OBJECT_SHAPE_OPTIONS", ("cube",))),
                                        default_value=str(
                                            getattr(
                                                self.state,
                                                "grasped_object_shape",
                                                getattr(ui_defaults, "DEFAULT_OBJECT_SHAPE", "cube"),
                                            )
                                        ),
                                        label="Object Shape",
                                        callback=self._set_var,
                                        user_data="grasped_object_shape",
                                        width=compact_combo_w,
                                        tag="ui_grasped_object_shape",
                                    )
                                    dpg.add_combo(
                                        list(getattr(ui_defaults, "OBJECT_SIZE_PRESET_OPTIONS", ("medium",))),
                                        default_value=str(
                                            getattr(
                                                self.state,
                                                "grasped_object_size_preset",
                                                getattr(ui_defaults, "DEFAULT_OBJECT_SIZE_PRESET", "medium"),
                                            )
                                        ),
                                        label="Object Size",
                                        callback=self._set_var,
                                        user_data="grasped_object_size_preset",
                                        width=compact_combo_w,
                                        tag="ui_grasped_object_size_preset",
                                    )
                                    dpg.add_input_float(
                                        label="Object Mass (kg)",
                                        default_value=float(
                                            getattr(
                                                self.state,
                                                "grasped_object_mass_kg",
                                                getattr(ui_defaults, "DEFAULT_OBJECT_MASS_KG", 0.01),
                                            )
                                        ),
                                        min_value=float(getattr(ui_defaults, "OBJECT_MASS_MIN_KG", 0.001)),
                                        max_value=float(getattr(ui_defaults, "OBJECT_MASS_MAX_KG", 2.0)),
                                        min_clamped=True,
                                        max_clamped=True,
                                        format="%.4f",
                                        step=0.001,
                                        callback=self._set_var,
                                        user_data="grasped_object_mass_kg",
                                        width=compact_slider_w,
                                        tag="ui_grasped_object_mass_kg",
                                    )
                                    _mesh_options = list(_object_xml_library.available_object_meshes()) or [""]
                                    _mesh_default = str(
                                        getattr(
                                            self.state,
                                            "grasped_object_mesh",
                                            getattr(ui_defaults, "DEFAULT_OBJECT_MESH", ""),
                                        )
                                    )
                                    if _mesh_default and _mesh_default not in _mesh_options:
                                        _mesh_options = [_mesh_default, *_mesh_options]
                                    dpg.add_combo(
                                        _mesh_options,
                                        default_value=_mesh_default if _mesh_default in _mesh_options else (_mesh_options[0] if _mesh_options else ""),
                                        label="Object Mesh",
                                        callback=self._set_var,
                                        user_data="grasped_object_mesh",
                                        width=compact_combo_w,
                                        tag="ui_grasped_object_mesh",
                                    )
                                    with dpg.group(horizontal=True):
                                        dpg.add_button(label="Reset Gravity", callback=self._reset_gravity_scale, width=compact_action_btn_w)

                                # ── Setup Recipe ──
                                with dpg.collapsing_header(label="Setup Recipe", default_open=False, tag="ui_global_setup_recipe_header"):
                                    dpg.add_combo(
                                        recipe_items,
                                        default_value=default_setup_recipe if saved_setup_recipes else "",
                                        label="Setup Recipe",
                                        callback=self._load_setup_recipe,
                                        width=compact_combo_w,
                                        tag="ui_setup_recipe_combo",
                                    )
                                    dpg.add_input_text(
                                        default_value=str(getattr(self.state, "setup_recipe_name", ui_defaults.DEFAULT_SETUP_RECIPE_NAME)),
                                        width=compact_combo_w,
                                        callback=self._set_var,
                                        user_data="setup_recipe_name",
                                        tag="ui_setup_recipe_name",
                                    )
                                    with dpg.group(horizontal=True):
                                        dpg.add_button(label="Save", callback=self._save_setup_recipe, width=icon_btn_w)
                                        dpg.add_button(label="Load", callback=self._load_setup_recipe, width=icon_btn_w)
                                        dpg.add_button(label="Delete", callback=self._delete_setup_recipe, width=icon_btn_w)

                            with dpg.tab(label="Plot", tag="ui_sim_plot_tab"):
                                with dpg.collapsing_header(label="View Settings", default_open=True):
                                    dpg.add_slider_float(
                                        label="Time Window (s)",
                                        default_value=self.state.plot_time_window,
                                        tag="ui_plot_time_window",
                                        min_value=1.0,
                                        max_value=30.0,
                                        callback=self._set_var,
                                        user_data="plot_time_window",
                                        width=compact_slider_w,
                                    )
                                    dpg.add_slider_float(
                                        label="Auto Y Padding",
                                        default_value=float(getattr(self.state, "plot_auto_pad_ratio", ui_defaults.DEFAULT_PLOT_AUTO_PAD_RATIO)),
                                        tag="ui_plot_auto_pad_ratio",
                                        min_value=ui_defaults.PLOT_AUTO_PAD_RATIO_MIN,
                                        max_value=ui_defaults.PLOT_AUTO_PAD_RATIO_MAX,
                                        format="%.2f",
                                        callback=self._set_var,
                                        user_data="plot_auto_pad_ratio",
                                        width=compact_slider_w,
                                    )
                                    with dpg.group(horizontal=True):
                                        dpg.add_checkbox(
                                            label="Full History",
                                            default_value=bool(getattr(self.state, "plot_full_history", ui_defaults.DEFAULT_PLOT_FULL_HISTORY)),
                                            callback=self._set_var,
                                            user_data="plot_full_history",
                                            tag="ui_plot_full_history",
                                        )
                                        dpg.add_checkbox(
                                            label="Show Legends",
                                            default_value=bool(getattr(self.state, "plot_show_legends", ui_defaults.DEFAULT_PLOT_SHOW_LEGENDS)),
                                            callback=self._set_var,
                                            user_data="plot_show_legends",
                                            tag="ui_plot_show_legends",
                                        )
                                    with dpg.tree_node(label="Per-Axis Limits", default_open=False, tag="ui_plot_axis_limits_tree"):
                                        for axis_key, axis_label in self._PLOT_AXIS_CONTROL_SPECS:
                                            with dpg.tree_node(label=axis_label, default_open=False):
                                                self._build_plot_axis_controls(axis_key)

                                with dpg.collapsing_header(label="Overlay", default_open=False):
                                    with dpg.group(horizontal=True):
                                        dpg.add_checkbox(
                                            label="Show Previous Run",
                                            default_value=bool(getattr(self, "show_previous_run_overlay", False)),
                                            callback=self._toggle_previous_run_overlay,
                                            tag="ui_plot_prev_run_overlay",
                                        )
                                        dpg.add_checkbox(
                                            label="Pin Previous Run",
                                            default_value=bool(getattr(self, "pin_previous_run_mode", False)),
                                            callback=self._toggle_pin_previous_run_mode,
                                            tag="ui_pin_previous_run_mode",
                                        )
                                    dpg.add_button(
                                        label="Set As Prev",
                                        callback=self._pin_current_run_as_previous,
                                        width=compact_action_btn_w,
                                        show=bool(getattr(self, "pin_previous_run_mode", False)),
                                        tag=self.pin_previous_run_button_tag,
                                    )

                                with dpg.collapsing_header(label="Curve Visibility", default_open=False):
                                    curve_sections = [
                                        ("Force Tracking", "ui_curve_section_force", "show_force_plot", "force"),
                                        ("Raw Sensors", "ui_curve_section_adc", "show_adc_plot", "adc"),
                                        ("Joint Torques", "ui_curve_section_torque", "show_torque_plot", "torque"),
                                        ("Controller Diagnostics", "ui_curve_section_diag", "show_diag_plot", "diag"),
                                        ("Optimization", "ui_curve_section_optimization", "show_optimization_plot", "optimization"),
                                        ("Optimization Evolution", "ui_curve_section_optimization_evolution", "show_optimization_evolution_plot", "optimization_evolution"),
                                    ]
                                    for section_label, section_tag, state_attr, plot_key in curve_sections:
                                        with dpg.tree_node(
                                            label=section_label,
                                            default_open=False,
                                            tag=section_tag,
                                            show=bool(getattr(self.state, state_attr, True)),
                                        ):
                                            for series_tag, series_label in self._static_curves_for_plot(plot_key):
                                                dpg.add_checkbox(
                                                    label=series_label,
                                                    default_value=self._curve_default_visible(series_tag, fallback=True),
                                                    callback=self._toggle_plot_curve_visibility,
                                                    user_data=series_tag,
                                                    tag=self._curve_checkbox_tag(series_tag),
                                                )
                                            if plot_key == "adc":
                                                dpg.add_separator()
                                                dpg.add_text("Active Sensor Channels", color=(180, 180, 180, 255))
                                                dpg.add_group(tag=self._ADC_DYNAMIC_GROUP_TAG)
                                            elif plot_key == "torque":
                                                dpg.add_separator()
                                                dpg.add_text("Active Torque Channels", color=(180, 180, 180, 255))
                                                dpg.add_group(tag=self._TORQUE_DYNAMIC_GROUP_TAG)
                                            elif plot_key == "optimization_evolution":
                                                _evo_fam_items = ["all"] + [
                                                    ("ideal" if str(f).strip().lower() == "ideal" else str(f).strip().upper())
                                                    for f in self._sensor_family_items()
                                                ]
                                                dpg.add_combo(
                                                    _evo_fam_items,
                                                    default_value="all",
                                                    label="Family Filter",
                                                    callback=self._set_optimization_evo_family_filter,
                                                    width=compact_combo_w,
                                                    tag="ui_opt_evo_family_filter",
                                                )
                                                with dpg.tooltip(parent="ui_opt_evo_family_filter"):
                                                    dpg.add_text("Show only individuals from this sensor family.", wrap=260)
                                                dpg.add_separator()
                                                dpg.add_text("Evolved Parameters", color=(180, 180, 180, 255))
                                                dpg.add_group(tag=self._OPT_EVO_DYNAMIC_GROUP_TAG)

                                with dpg.collapsing_header(label="Plot Slots", default_open=True):
                                    slot_assignments = dict(getattr(self.state, "plot_slot_assignments", ui_defaults.DEFAULT_PLOT_SLOT_ASSIGNMENTS) or {})
                                    slot_items = list(self._plot_selection_items())
                                    for slot_idx, slot_key in enumerate(ui_defaults.PLOT_SLOT_KEYS, start=1):
                                        default_slot_plot = str(slot_assignments.get(slot_key, ui_defaults.DEFAULT_PLOT_SLOT_ASSIGNMENTS.get(slot_key, "force")))
                                        if default_slot_plot not in slot_items:
                                            default_slot_plot = slot_items[0]
                                        dpg.add_combo(
                                            slot_items,
                                            default_value=default_slot_plot,
                                            label=f"Slot {slot_idx}",
                                            callback=self._set_plot_slot_assignment,
                                            user_data=slot_key,
                                            width=compact_combo_w,
                                            tag=self.plot_slot_selector_tags.get(slot_key),
                                        )

                            # ── Manual tab ───────────────────────────────────
                            with dpg.tab(label="Manual", tag="ui_controller_tab"):

                                with dpg.collapsing_header(label="Environment", default_open=True, tag="ui_environment_rollup"):
                                    dpg.add_combo(self.available_xmls, default_value=self.state.xml_file,
                                                  label="XML Map", callback=self._set_var, user_data="xml_file", width=compact_combo_w, tag="ui_xml_file")
                                    dpg.add_combo(
                                        list_scenario_labels(),
                                        default_value=scenario_id_to_label(self.state.scenario_id),
                                        label="Scenario",
                                        callback=self._set_var,
                                        user_data="scenario_id",
                                        width=compact_combo_w,
                                        tag="ui_scenario_combo",
                                    )

                                with dpg.collapsing_header(label="Sensors", default_open=False, tag="ui_sensor_models_section"):
                                    dpg.add_checkbox(
                                        label="Remove Sensor Saturation Limits",
                                        default_value=not bool(getattr(self.state, "sensor_saturation_limits_enabled", ui_defaults.DEFAULT_SENSOR_SATURATION_LIMITS_ENABLED)),
                                        callback=self._set_remove_sensor_saturation_limits,
                                        tag="ui_chk_remove_sensor_saturation",
                                    )
                                    dpg.add_checkbox(
                                        label="Sync Tip Sensor Selectors",
                                        default_value=bool(getattr(self.state, "sensor_sync_all_tips", ui_defaults.DEFAULT_SENSOR_SYNC_ALL_TIPS)),
                                        callback=self._set_var,
                                        user_data="sensor_sync_all_tips",
                                        tag="ui_sensor_sync_all_tips",
                                    )
                                    dpg.add_text(
                                        "No MuJoCo sensors found for this XML.",
                                        color=(150, 150, 150, 255),
                                        tag=self.sensor_empty_text_tag,
                                    )
                                    dpg.add_group(tag=self.sensor_control_group_tag)

                                with dpg.collapsing_header(label="Controller Configuration", default_open=False):
                                    dpg.add_combo(list(ui_defaults.CONTROL_MODE_ITEMS), default_value=self.state.control_mode, label="Control Mode",
                                                  callback=self._set_var, user_data="control_mode", width=compact_combo_w, tag="ui_control_mode")
                                    dpg.add_combo(list(ui_defaults.CONTROLLER_TYPE_ITEMS), default_value=self.state.controller_type, label="Controller Type",
                                                  callback=self._set_var, user_data="controller_type", width=compact_combo_w, tag="ui_controller_type")
                                    with dpg.tooltip(parent="ui_control_mode"):
                                        dpg.add_text(f"Force Command Mode: {ui_defaults.DEFAULT_FORCE_COMMAND_MODE} (canonical)", wrap=300)
                                    dpg.add_slider_float(
                                        label="Controller Sampling Rate",
                                        default_value=float(getattr(self.state, "controller_sampling_rate_hz", ui_defaults.DEFAULT_CONTROLLER_SAMPLING_RATE_HZ)),
                                        min_value=float(ui_defaults.CONTROLLER_SAMPLING_RATE_MIN_HZ),
                                        max_value=float(ui_defaults.CONTROLLER_SAMPLING_RATE_MAX_HZ),
                                        format="%.1f Hz",
                                        callback=self._set_var,
                                        user_data="controller_sampling_rate_hz",
                                        width=compact_slider_w,
                                        tag="ui_controller_sampling_rate_hz",
                                    )
                                    dpg.add_button(
                                        label="Reset",
                                        callback=self._reset_controller_configuration_defaults,
                                        width=compact_action_btn_w,
                                    )

                                with dpg.collapsing_header(label="Input Filter", default_open=False, tag="ui_controller_input_filter_group"):
                                    dpg.add_checkbox(
                                        label="Enable",
                                        default_value=bool(getattr(self.state, "controller_input_filter_enabled", ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_ENABLED)),
                                        callback=self._set_var,
                                        user_data="controller_input_filter_enabled",
                                        tag="ui_controller_input_filter_enabled",
                                    )
                                    dpg.add_combo(
                                        list(getattr(ui_defaults, "CONTROLLER_INPUT_FILTER_METHOD_ITEMS", ("lpf", "abg", "robust_lpf"))),
                                        label="Method",
                                        default_value=str(
                                            getattr(self.state, "controller_input_filter_method", getattr(ui_defaults, "DEFAULT_CONTROLLER_INPUT_FILTER_METHOD", "lpf"))
                                        ),
                                        callback=self._set_var,
                                        user_data="controller_input_filter_method",
                                        width=compact_combo_w,
                                        tag="ui_controller_input_filter_method",
                                    )
                                    dpg.add_slider_float(
                                        label="Alpha (LPF weight)",
                                        default_value=float(getattr(self.state, "controller_input_filter_alpha", ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_ALPHA)),
                                        min_value=float(ui_defaults.CONTROLLER_INPUT_FILTER_ALPHA_MIN),
                                        max_value=float(ui_defaults.CONTROLLER_INPUT_FILTER_ALPHA_MAX),
                                        format="%.3f",
                                        callback=self._set_var,
                                        user_data="controller_input_filter_alpha",
                                        width=compact_slider_w,
                                        tag="ui_controller_input_filter_alpha",
                                    )
                                    dpg.add_slider_float(
                                        label="Beta (ABG/Robust)",
                                        default_value=float(getattr(self.state, "controller_input_filter_beta", getattr(ui_defaults, "DEFAULT_CONTROLLER_INPUT_FILTER_BETA", 0.10))),
                                        min_value=float(getattr(ui_defaults, "CONTROLLER_INPUT_FILTER_BETA_MIN", 0.0)),
                                        max_value=float(getattr(ui_defaults, "CONTROLLER_INPUT_FILTER_BETA_MAX", 1.0)),
                                        format="%.4f",
                                        callback=self._set_var,
                                        user_data="controller_input_filter_beta",
                                        width=compact_slider_w,
                                        tag="ui_controller_input_filter_beta",
                                    )
                                    dpg.add_slider_float(
                                        label="Gamma (ABG/Robust)",
                                        default_value=float(getattr(self.state, "controller_input_filter_gamma", getattr(ui_defaults, "DEFAULT_CONTROLLER_INPUT_FILTER_GAMMA", 0.01))),
                                        min_value=float(getattr(ui_defaults, "CONTROLLER_INPUT_FILTER_GAMMA_MIN", 0.0)),
                                        max_value=float(getattr(ui_defaults, "CONTROLLER_INPUT_FILTER_GAMMA_MAX", 1.0)),
                                        format="%.4f",
                                        callback=self._set_var,
                                        user_data="controller_input_filter_gamma",
                                        width=compact_slider_w,
                                        tag="ui_controller_input_filter_gamma",
                                    )
                                    with dpg.tooltip(parent="ui_controller_input_filter_group"):
                                        dpg.add_text("lpf: alpha-only smoothing. abg: bounded force+slope+curvature tracking. robust_lpf: bounded innovation + slew limit for stable CMA-ES search.", wrap=300)

                                with dpg.collapsing_header(label="Manual Commands", default_open=True):
                                    dpg.add_slider_float(
                                        label="Force Target",
                                        default_value=self.state.target_force,
                                        min_value=-5.0,
                                        max_value=5.0,
                                        format="%.2f N",
                                        callback=self._set_var,
                                        user_data="target_force",
                                        width=compact_slider_w,
                                        tag="ui_target_force",
                                    )
                                    dpg.add_slider_float(
                                        label="Pre-Contact Closing Scale",
                                        default_value=float(getattr(self.state, "pre_contact_velocity_scale", ui_defaults.DEFAULT_PRE_CONTACT_VELOCITY_SCALE)),
                                        min_value=float(ui_defaults.PRE_CONTACT_VELOCITY_SCALE_MIN),
                                        max_value=float(ui_defaults.PRE_CONTACT_VELOCITY_SCALE_MAX),
                                        format="%.3f",
                                        callback=self._set_var,
                                        user_data="pre_contact_velocity_scale",
                                        width=compact_slider_w,
                                        tag="ui_pre_contact_velocity_scale",
                                    )
                                    dpg.add_slider_float(
                                        label="Finger Target",
                                        default_value=float(getattr(self.state, "position_target", ui_defaults.DEFAULT_POSITION_TARGET)),
                                        min_value=-1.0,
                                        max_value=1.0,
                                        format="%.4f",
                                        callback=self._set_var,
                                        user_data="position_target",
                                        width=compact_slider_w,
                                        tag="ui_position_target",
                                    )
                                    dpg.add_slider_float(
                                        label="Lift Target",
                                        default_value=float(getattr(self.state, "lift_target", ui_defaults.DEFAULT_LIFT_TARGET)),
                                        min_value=float(getattr(self.state, "lift_target_min", ui_defaults.DEFAULT_LIFT_TARGET_MIN)),
                                        max_value=float(getattr(self.state, "lift_target_max", ui_defaults.DEFAULT_LIFT_TARGET_MAX)),
                                        format="%.4f m",
                                        callback=self._set_lift_slider,
                                        width=compact_slider_w,
                                        tag="ui_lift_target",
                                    )
                                    with dpg.group(horizontal=True):
                                        dpg.add_button(label="Reset", callback=self._trigger_reset_controls, width=198)

                                with dpg.collapsing_header(label="Additional Actuators", default_open=False, tag="ui_xml_control_section"):
                                    dpg.add_text("No additional actuator controls for this XML.", tag="ui_xml_control_empty")
                                    dpg.add_group(tag=self.xml_control_group_tag)

                                with dpg.collapsing_header(label="PID Gains", default_open=False, tag="ui_pid_group"):
                                    dpg.add_slider_float(label="Kp", default_value=self.state.pid_kp,
                                                         min_value=self.state.pid_kp_min, max_value=self.state.pid_kp_max,
                                                         format="%.5f", callback=self._set_var, user_data="pid_kp", width=compact_slider_w, tag="ui_pid_kp")
                                    dpg.add_slider_float(label="Ki", default_value=self.state.pid_ki,
                                                         min_value=self.state.pid_ki_min, max_value=self.state.pid_ki_max,
                                                         format="%.6f", callback=self._set_var, user_data="pid_ki", width=compact_slider_w, tag="ui_pid_ki")
                                    dpg.add_slider_float(label="Kd", default_value=self.state.pid_kd,
                                                         min_value=self.state.pid_kd_min, max_value=self.state.pid_kd_max,
                                                         format="%.6f", callback=self._set_var, user_data="pid_kd", width=compact_slider_w, tag="ui_pid_kd")
                                    dpg.add_button(label="Reset", callback=self._reset_controller, width=compact_action_btn_w)

                                with dpg.collapsing_header(label="MPC Params", default_open=False, tag="ui_mpc_group"):
                                    dpg.add_slider_float(
                                        label="Tracking Cost (Q, log10)",
                                        default_value=ui_defaults.mpc_q_to_log10(float(getattr(self.state, "mpc_q", ui_defaults.DEFAULT_MPC_Q))),
                                        min_value=ui_defaults.MPC_Q_LOG10_MIN,
                                        max_value=ui_defaults.MPC_Q_LOG10_MAX,
                                        format="%.2f",
                                        callback=self._set_mpc_q_log_slider,
                                        width=compact_slider_w,
                                        tag="ui_mpc_q",
                                    )
                                    dpg.add_slider_float(
                                        label="Slew Cost (R, log10)",
                                        default_value=ui_defaults.mpc_r_to_log10(float(getattr(self.state, "mpc_r", ui_defaults.DEFAULT_MPC_R))),
                                        min_value=ui_defaults.MPC_R_LOG10_MIN,
                                        max_value=ui_defaults.MPC_R_LOG10_MAX,
                                        format="%.2f",
                                        callback=self._set_mpc_r_log_slider,
                                        width=compact_slider_w,
                                        tag="ui_mpc_r",
                                    )
                                    dpg.add_slider_float(label="Observer L_f", default_value=float(getattr(self.state, "mpc_lf", ui_defaults.DEFAULT_MPC_LF)), min_value=ui_defaults.MPC_LF_MIN, max_value=ui_defaults.MPC_LF_MAX,
                                                         format="%.2f", callback=self._set_var, user_data="mpc_lf", width=compact_slider_w, tag="ui_mpc_lf")
                                    dpg.add_slider_float(label="Observer L_d", default_value=float(getattr(self.state, "mpc_ld", ui_defaults.DEFAULT_MPC_LD)), min_value=ui_defaults.MPC_LD_MIN, max_value=ui_defaults.MPC_LD_MAX,
                                                         format="%.4f", callback=self._set_var, user_data="mpc_ld", width=compact_slider_w, tag="ui_mpc_ld")
                                    dpg.add_input_float(label="Observer L_d (Exact)", default_value=float(getattr(self.state, "mpc_ld", ui_defaults.DEFAULT_MPC_LD)),
                                                        step=0.001, step_fast=0.01, format="%.5f",
                                                        callback=self._set_var, user_data="mpc_ld", width=compact_slider_w, tag="ui_mpc_ld_exact")
                                    dpg.add_slider_int(label="Horizon (N)", default_value=int(getattr(self.state, "mpc_horizon", ui_defaults.DEFAULT_MPC_HORIZON)), min_value=ui_defaults.MPC_HORIZON_MIN, max_value=ui_defaults.MPC_HORIZON_MAX,
                                                       callback=self._set_var, user_data="mpc_horizon", width=compact_slider_w, tag="ui_mpc_horizon")
                                    dpg.add_button(label="Reset", callback=self._reset_controller, width=compact_action_btn_w)

                                saved_configs = self.state.get_saved_configs()
                                if not saved_configs:
                                    saved_configs = [ui_defaults.DEFAULT_CONTROLLER_CONFIG_NAME]
                                selected_profile = self.state.active_profile if self.state.active_profile in saved_configs else saved_configs[0]

                                with dpg.collapsing_header(label="Profile I/O", default_open=False):
                                    dpg.add_combo(saved_configs, default_value=selected_profile, label="Load Profile",
                                                  callback=self._load_controller, width=compact_combo_w, tag="ui_config_combo")
                                    dpg.add_input_text(default_value=self.state.save_name, width=compact_combo_w,
                                                       callback=self._set_var, user_data="save_name", tag="ui_save_name")
                                    with dpg.group(horizontal=True):
                                        dpg.add_button(label="Save", callback=self._save_controller, width=icon_btn_w)
                                        dpg.add_button(label="Load", callback=self._load_selected_controller, width=icon_btn_w)
                                        dpg.add_button(label="Delete", callback=self._delete_controller, width=icon_btn_w)

                            with dpg.tab(label="Optimization", tag="ui_optimization_tab"):
                                optimization_range_input_w = max(120, int(compact_slider_w * 0.72))
                                with dpg.collapsing_header(label="Optimiser Configuration", default_open=True):
                                    dpg.add_combo(
                                        list(getattr(ui_defaults, "OPTIMIZATION_ALGORITHM_ITEMS", ("ga", "cmaes"))),
                                        default_value=str(getattr(self, "optimization_algorithm", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_ALGORITHM", "ga")) or getattr(ui_defaults, "DEFAULT_OPTIMIZATION_ALGORITHM", "ga")),
                                        label="Optimizer",
                                        callback=self._set_optimization_param,
                                        user_data="optimization_algorithm",
                                        width=compact_combo_w,
                                        tag="ui_opt_algorithm",
                                    )
                                    _init_workers = int(getattr(self, "optimization_parallel_workers", 1) or 1)
                                    _init_n_fam = self._optimization_population_family_divisor()
                                    _pop_items = [str(v) for v in self._valid_population_sizes(_init_workers, _init_n_fam)]
                                    _pop_default = str(int(getattr(self, "optimization_pop_size", 8)))
                                    if _pop_default not in _pop_items and _pop_items:
                                        _pop_default = _pop_items[0]
                                    dpg.add_combo(
                                        _pop_items,
                                        label="Population",
                                        default_value=_pop_default,
                                        callback=self._on_population_combo_changed,
                                        width=compact_combo_w,
                                        tag="ui_opt_population",
                                    )
                                    with dpg.tooltip(parent="ui_opt_population"):
                                        dpg.add_text("Split mode also requires divisibility by selected families; genome mode only requires divisibility by workers.", wrap=280)
                                    pop_size = int(
                                        getattr(
                                            self,
                                            "optimization_pop_size",
                                            ui_defaults.DEFAULT_OPTIMIZATION_POPULATION_SIZE,
                                        )
                                    )
                                    parallel_worker_items = [
                                        str(v)
                                        for v in self._optimization_parallel_worker_factors(pop_size)
                                    ]
                                    default_parallel_workers = str(
                                        self._normalize_optimization_parallel_workers(
                                            getattr(
                                                self,
                                                "optimization_parallel_workers",
                                                getattr(
                                                    ui_defaults,
                                                    "DEFAULT_OPTIMIZATION_PARALLEL_WORKERS",
                                                    1,
                                                ),
                                            ),
                                            pop_size,
                                        )
                                    )
                                    dpg.add_combo(
                                        parallel_worker_items,
                                        label="Parallel Workers",
                                        default_value=default_parallel_workers,
                                        callback=self._set_optimization_param,
                                        user_data="optimization_parallel_workers",
                                        width=compact_combo_w,
                                        tag="ui_opt_parallel_workers",
                                    )
                                    with dpg.tooltip(parent="ui_opt_parallel_workers"):
                                        dpg.add_text("Hidden process workers per batch (must divide population).", wrap=300)
                                    dpg.add_input_int(
                                        label="Generations",
                                        default_value=int(getattr(self, "optimization_generations", 5)),
                                        min_value=1,
                                        max_value=200,
                                        callback=self._set_optimization_param,
                                        user_data="optimization_generations",
                                        width=compact_slider_w,
                                        tag="ui_opt_generations",
                                    )
                                    with dpg.tooltip(parent="ui_opt_generations"):
                                        dpg.add_text("Eval Duration is auto-derived from selected scenario end-times.", wrap=300)
                                    with dpg.tree_node(label="Genetic Algorithm Params", default_open=False, tag="ui_opt_algorithm_ga_tree"):
                                        dpg.add_input_int(
                                            label="Elites",
                                            default_value=int(getattr(self, "optimization_elite_count", 2)),
                                            min_value=1,
                                            max_value=32,
                                            callback=self._set_optimization_param,
                                            user_data="optimization_elite_count",
                                            width=compact_slider_w,
                                            tag="ui_opt_elites",
                                        )
                                        dpg.add_slider_float(
                                            label="Mutation Std Ratio",
                                            default_value=float(getattr(self, "optimization_mutation_std_ratio", 0.15)),
                                            min_value=0.0,
                                            max_value=1.0,
                                            callback=self._set_optimization_param,
                                            user_data="optimization_mutation_std_ratio",
                                            width=compact_slider_w,
                                            format="%.3f",
                                            tag="ui_opt_mutation",
                                        )
                                    with dpg.tree_node(label="Covariance-ES Params", default_open=False, tag="ui_opt_algorithm_cma_tree"):
                                        dpg.add_slider_float(
                                            label="Elite Fraction",
                                            default_value=float(getattr(self, "optimization_cma_elite_frac", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_CMA_ELITE_FRAC", 0.35))),
                                            min_value=float(getattr(ui_defaults, "OPTIMIZATION_CMA_ELITE_FRAC_MIN", 0.05)),
                                            max_value=float(getattr(ui_defaults, "OPTIMIZATION_CMA_ELITE_FRAC_MAX", 0.9)),
                                            callback=self._set_optimization_param,
                                            user_data="optimization_cma_elite_frac",
                                            width=compact_slider_w,
                                            format="%.3f",
                                            tag="ui_opt_cma_elite_frac",
                                        )
                                        dpg.add_slider_float(
                                            label="Step Scale",
                                            default_value=float(getattr(self, "optimization_cma_step_scale", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_CMA_STEP_SCALE", 0.35))),
                                            min_value=float(getattr(ui_defaults, "OPTIMIZATION_CMA_STEP_SCALE_MIN", 0.05)),
                                            max_value=float(getattr(ui_defaults, "OPTIMIZATION_CMA_STEP_SCALE_MAX", 3.0)),
                                            callback=self._set_optimization_param,
                                            user_data="optimization_cma_step_scale",
                                            width=compact_slider_w,
                                            format="%.3f",
                                            tag="ui_opt_cma_step_scale",
                                        )
                                        dpg.add_slider_float(
                                            label="Mean LR",
                                            default_value=float(getattr(self, "optimization_cma_mean_lr", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_CMA_MEAN_LR", 0.60))),
                                            min_value=float(getattr(ui_defaults, "OPTIMIZATION_CMA_MEAN_LR_MIN", 0.05)),
                                            max_value=float(getattr(ui_defaults, "OPTIMIZATION_CMA_MEAN_LR_MAX", 1.0)),
                                            callback=self._set_optimization_param,
                                            user_data="optimization_cma_mean_lr",
                                            width=compact_slider_w,
                                            format="%.3f",
                                            tag="ui_opt_cma_mean_lr",
                                        )
                                        dpg.add_slider_float(
                                            label="Cov LR",
                                            default_value=float(getattr(self, "optimization_cma_cov_lr", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_CMA_COV_LR", 0.30))),
                                            min_value=float(getattr(ui_defaults, "OPTIMIZATION_CMA_COV_LR_MIN", 0.01)),
                                            max_value=float(getattr(ui_defaults, "OPTIMIZATION_CMA_COV_LR_MAX", 1.0)),
                                            callback=self._set_optimization_param,
                                            user_data="optimization_cma_cov_lr",
                                            width=compact_slider_w,
                                            format="%.3f",
                                            tag="ui_opt_cma_cov_lr",
                                        )
                                        dpg.add_input_float(
                                            label="Cov Regularization",
                                            default_value=float(getattr(self, "optimization_cma_cov_reg", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_CMA_COV_REG", 1e-5))),
                                            min_value=float(getattr(ui_defaults, "OPTIMIZATION_CMA_COV_REG_MIN", 1e-8)),
                                            max_value=float(getattr(ui_defaults, "OPTIMIZATION_CMA_COV_REG_MAX", 1e-2)),
                                            min_clamped=True,
                                            max_clamped=True,
                                            step=1e-7,
                                            step_fast=1e-6,
                                            callback=self._set_optimization_param,
                                            user_data="optimization_cma_cov_reg",
                                            width=compact_slider_w,
                                            format="%.6g",
                                            tag="ui_opt_cma_cov_reg",
                                        )
                                        dpg.add_slider_float(
                                            label="Cat. Mutation Prob",
                                            default_value=float(getattr(self, "optimization_cma_category_mutation_prob", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_CMA_CATEGORY_MUTATION_PROB", 0.20))),
                                            min_value=float(getattr(ui_defaults, "OPTIMIZATION_CMA_CATEGORY_MUTATION_PROB_MIN", 0.0)),
                                            max_value=float(getattr(ui_defaults, "OPTIMIZATION_CMA_CATEGORY_MUTATION_PROB_MAX", 1.0)),
                                            callback=self._set_optimization_param,
                                            user_data="optimization_cma_category_mutation_prob",
                                            width=compact_slider_w,
                                            format="%.3f",
                                            tag="ui_opt_cma_category_mut_prob",
                                        )
                                    with dpg.collapsing_header(label="Fitness Tuning", default_open=False, tag="ui_opt_fitness_tuning_tree"):
                                        with dpg.tooltip(parent="ui_opt_fitness_tuning_tree"):
                                            dpg.add_text("Fitness formula: -(tracking_w*mean_abs_error + overshoot_w*mean_overshoot + smoothness_w*(std_abs_error + mean_abs_consecutive_diff) + effort_w*mean_abs_cmd + cost_w*normalized_manufacturing_cost)", wrap=300)
                                        dpg.add_checkbox(
                                            label="Grid Search",
                                            default_value=bool(getattr(self, "optimization_fitness_grid_enabled", False)),
                                            callback=self._set_optimization_param,
                                            user_data="optimization_fitness_grid_enabled",
                                            tag="ui_opt_fitness_grid_enabled",
                                        )
                                        with dpg.group(tag="ui_opt_fitness_fixed_group", show=(not bool(getattr(self, "optimization_fitness_grid_enabled", False)))):
                                            dpg.add_slider_float(
                                                label="Tracking Weight",
                                                default_value=float(getattr(self, "optimization_fitness_tracking_weight", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_TRACKING_WEIGHT", 1.0))),
                                                min_value=float(getattr(ui_defaults, "OPTIMIZATION_FITNESS_TRACKING_WEIGHT_MIN", 0.0)),
                                                max_value=float(getattr(ui_defaults, "OPTIMIZATION_FITNESS_TRACKING_WEIGHT_MAX", 10.0)),
                                                callback=self._set_optimization_param,
                                                user_data="optimization_fitness_tracking_weight",
                                                width=compact_slider_w,
                                                format="%.3f",
                                                tag="ui_opt_fit_tracking_weight",
                                            )
                                            with dpg.tooltip(parent="ui_opt_fit_tracking_weight"):
                                                dpg.add_text("Tracking Weight: Penalizes force-tracking error (|target - measured|). This is the primary grasp-performance objective.", wrap=300)
                                            dpg.add_slider_float(
                                                label="Overshoot Weight",
                                                default_value=float(getattr(self, "optimization_fitness_overshoot_weight", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_OVERSHOOT_WEIGHT", 0.60))),
                                                min_value=float(getattr(ui_defaults, "OPTIMIZATION_FITNESS_OVERSHOOT_WEIGHT_MIN", 0.0)),
                                                max_value=float(getattr(ui_defaults, "OPTIMIZATION_FITNESS_OVERSHOOT_WEIGHT_MAX", 10.0)),
                                                callback=self._set_optimization_param,
                                                user_data="optimization_fitness_overshoot_weight",
                                                width=compact_slider_w,
                                                format="%.3f",
                                                tag="ui_opt_fit_overshoot_weight",
                                            )
                                            with dpg.tooltip(parent="ui_opt_fit_overshoot_weight"):
                                                dpg.add_text("Overshoot Weight: Penalizes measured force exceeding target magnitude, reducing aggressive transients during contact.", wrap=300)
                                            dpg.add_slider_float(
                                                label="Smoothness Weight",
                                                default_value=float(getattr(self, "optimization_fitness_smoothness_weight", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_SMOOTHNESS_WEIGHT", 0.25))),
                                                min_value=float(getattr(ui_defaults, "OPTIMIZATION_FITNESS_SMOOTHNESS_WEIGHT_MIN", 0.0)),
                                                max_value=float(getattr(ui_defaults, "OPTIMIZATION_FITNESS_SMOOTHNESS_WEIGHT_MAX", 10.0)),
                                                callback=self._set_optimization_param,
                                                user_data="optimization_fitness_smoothness_weight",
                                                width=compact_slider_w,
                                                format="%.3f",
                                                tag="ui_opt_fit_smoothness_weight",
                                            )
                                            with dpg.tooltip(parent="ui_opt_fit_smoothness_weight"):
                                                dpg.add_text("Smoothness Weight: Combines tracking-error variation and step-to-step jitter, replacing separate stability/noise weights.", wrap=300)
                                            dpg.add_slider_float(
                                                label="Effort Weight",
                                                default_value=float(getattr(self, "optimization_fitness_effort_weight", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_EFFORT_WEIGHT", 0.05))),
                                                min_value=float(getattr(ui_defaults, "OPTIMIZATION_FITNESS_EFFORT_WEIGHT_MIN", 0.0)),
                                                max_value=float(getattr(ui_defaults, "OPTIMIZATION_FITNESS_EFFORT_WEIGHT_MAX", 5.0)),
                                                callback=self._set_optimization_param,
                                                user_data="optimization_fitness_effort_weight",
                                                width=compact_slider_w,
                                                format="%.3f",
                                                tag="ui_opt_fit_effort_weight",
                                            )
                                            with dpg.tooltip(parent="ui_opt_fit_effort_weight"):
                                                dpg.add_text("Effort Weight: Penalizes actuator command magnitude, preferring lower-control-effort settings when tracking is comparable.", wrap=300)
                                            dpg.add_slider_float(
                                                label="Manufacturing Cost Weight",
                                                default_value=float(getattr(self, "optimization_fitness_cost_weight", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_COST_WEIGHT", 0.0))),
                                                min_value=float(getattr(ui_defaults, "OPTIMIZATION_FITNESS_COST_WEIGHT_MIN", 0.0)),
                                                max_value=float(getattr(ui_defaults, "OPTIMIZATION_FITNESS_COST_WEIGHT_MAX", 10.0)),
                                                callback=self._set_optimization_param,
                                                user_data="optimization_fitness_cost_weight",
                                                width=compact_slider_w,
                                                format="%.3f",
                                                tag="ui_opt_fit_cost_weight",
                                            )
                                            with dpg.tooltip(parent="ui_opt_fit_cost_weight"):
                                                dpg.add_text("Manufacturing Cost Weight: Penalizes the estimated hardware cost of the candidate fingertip sensor family plus noise-quality preset.", wrap=300)
                                        with dpg.group(tag="ui_opt_fitness_grid_group", show=bool(getattr(self, "optimization_fitness_grid_enabled", False))):
                                            for component in FITNESS_GRID_COMPONENTS:
                                                dpg.add_separator()
                                                dpg.add_text(component.label)
                                                with dpg.group(horizontal=True):
                                                    sample_default = int(getattr(self, component.sample_count_field, 1))
                                                    sample_default = max(
                                                        int(FITNESS_GRID_SAMPLE_COUNT_MIN),
                                                        min(int(FITNESS_GRID_SAMPLE_UI_MAX), sample_default),
                                                    )
                                                    dpg.add_input_float(
                                                        label="Min",
                                                        default_value=float(getattr(self, component.min_field, component.default_value)),
                                                        min_value=float(component.hard_min),
                                                        max_value=float(component.hard_max),
                                                        min_clamped=True,
                                                        max_clamped=True,
                                                        step=0.0,
                                                        step_fast=0.0,
                                                        callback=self._set_optimization_param,
                                                        user_data=component.min_field,
                                                        width=130,
                                                        format="%.3f",
                                                        tag=f"ui_opt_fit_{component.key}_min",
                                                    )
                                                    dpg.add_input_float(
                                                        label="Max",
                                                        default_value=float(getattr(self, component.max_field, component.default_value)),
                                                        min_value=float(component.hard_min),
                                                        max_value=float(component.hard_max),
                                                        min_clamped=True,
                                                        max_clamped=True,
                                                        step=0.0,
                                                        step_fast=0.0,
                                                        callback=self._set_optimization_param,
                                                        user_data=component.max_field,
                                                        width=130,
                                                        format="%.3f",
                                                        tag=f"ui_opt_fit_{component.key}_max",
                                                    )
                                                    dpg.add_combo(
                                                        label="Samples",
                                                        items=FITNESS_GRID_SAMPLE_CHOICES,
                                                        default_value=str(sample_default),
                                                        callback=self._set_optimization_param,
                                                        user_data=component.sample_count_field,
                                                        width=40,
                                                        tag=f"ui_opt_fit_{component.key}_samples",
                                                    )
                                        dpg.add_input_float(
                                            label="Warmup Skip (s)",
                                            default_value=float(getattr(self, "optimization_fitness_warmup_skip_s", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_WARMUP_SKIP_S", 0.05))),
                                            step=0.0,
                                            step_fast=0.0,
                                            callback=self._set_optimization_param,
                                            user_data="optimization_fitness_warmup_skip_s",
                                            width=compact_slider_w,
                                            format="%.3f",
                                            tag="ui_opt_fit_warmup_skip",
                                        )
                                        with dpg.tooltip(parent="ui_opt_fit_warmup_skip"):
                                            dpg.add_text("Warmup Skip (s): Fixed duration (sim seconds) at the start of each evaluation ignored before scoring begins, removing transient startup dynamics.", wrap=300)

                                    with dpg.collapsing_header(label="Run", default_open=True):
                                        with dpg.group(horizontal=True):
                                            dpg.add_button(label="Start", callback=self._start_optimization, width=icon_btn_w, tag="ui_btn_opt_start")
                                            dpg.add_button(label="Stop", callback=self._stop_optimization, width=icon_btn_w, tag="ui_btn_opt_stop")
                                        dpg.add_text("idle", tag="ui_opt_status")
                                        dpg.add_text("eta: -", tag="ui_opt_eta", color=(180, 220, 255, 255))
                                        dpg.add_text("generation: 0", tag="ui_opt_generation")
                                        dpg.add_text("best fitness: -", tag="ui_opt_best")
                                        with dpg.tree_node(label="Best Individual", default_open=False, tag="ui_opt_best_individual_tree"):
                                            dpg.add_text("-", tag="ui_opt_best_ind_header", color=(200, 230, 200, 255))
                                            dpg.add_text("-", tag="ui_opt_best_ind_cost", color=(220, 200, 180, 255))
                                            dpg.add_separator()
                                            with dpg.tree_node(label="Controller", default_open=True, tag="ui_opt_best_ind_ctrl_tree"):
                                                dpg.add_text("-", tag="ui_opt_best_ind_ctrl", wrap=360)
                                            with dpg.tree_node(label="Material", default_open=True, tag="ui_opt_best_ind_mat_tree"):
                                                dpg.add_text("-", tag="ui_opt_best_ind_mat", wrap=360)
                                            with dpg.tree_node(label="Fitness Breakdown", default_open=False, tag="ui_opt_best_ind_metrics_tree"):
                                                dpg.add_text("-", tag="ui_opt_best_ind_metrics", wrap=360)
                                        with dpg.tree_node(label="Per-Family Progress", default_open=True, tag="ui_opt_per_family_tree"):
                                            _fam_items = self._sensor_family_items()
                                            self.optimization_per_family_widget_tags = {}
                                            for _fam in _fam_items:
                                                _fam_key = "ideal" if str(_fam).strip().lower() == "ideal" else str(_fam).strip().upper()
                                                with dpg.group(horizontal=False, tag=f"ui_opt_fam_group_{_fam_key}", show=False):
                                                    dpg.add_text(
                                                        f"[{_fam_key}]  best: -  gen: -  eval: -  var: -",
                                                        tag=f"ui_opt_fam_{_fam_key}",
                                                        color=(180, 220, 255, 255),
                                                    )
                                                self.optimization_per_family_widget_tags[_fam_key] = f"ui_opt_fam_{_fam_key}"
                                        with dpg.tree_node(label="Run Settings", default_open=False, tag="ui_opt_run_settings_header"):
                                            dpg.add_input_text(
                                                label="Result Name",
                                                default_value=str(getattr(self, "optimization_result_name", "")),
                                                width=compact_combo_w,
                                                callback=self._set_optimization_param,
                                                user_data="optimization_result_name",
                                                tag="ui_opt_result_name",
                                            )
                                            dpg.add_checkbox(
                                                label="Headless",
                                                default_value=bool(getattr(self, "optimization_run_headless", False)),
                                                callback=self._set_optimization_param,
                                                user_data="optimization_run_headless",
                                                tag="ui_opt_run_headless",
                                            )
                                            dpg.add_checkbox(
                                                label="Use Noisy Fitness",
                                                default_value=bool(getattr(self, "optimization_use_noisy_measurement", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_USE_NOISY_MEASUREMENT", True))),
                                                callback=self._set_optimization_param,
                                                user_data="optimization_use_noisy_measurement",
                                                tag="ui_opt_use_noisy_measurement",
                                            )
                                            dpg.add_checkbox(
                                                label="Smooth Evolution Plot",
                                                default_value=bool(getattr(self, "optimization_evolution_use_moving_average", False)),
                                                callback=self._set_optimization_param,
                                                user_data="optimization_evolution_use_moving_average",
                                                tag="ui_opt_evo_moving_avg",
                                            )
                                            with dpg.tree_node(label="Reset", default_open=False, tag="ui_opt_reset_tree"):
                                                dpg.add_text("This resets all optimization parameters to defaults.", color=(180, 140, 140, 255), wrap=compact_slider_w)
                                                dpg.add_button(
                                                    label="Reset to Defaults",
                                                    callback=self._reset_optimization_profile_defaults,
                                                    width=compact_action_btn_w,
                                                    tag="ui_btn_opt_reset_profile",
                                                )
                                        with dpg.tree_node(label="Current Simulated Parameters", default_open=False, tag="ui_opt_sim_params_tree"):
                                            dpg.add_text("simulator parameters will appear while running", wrap=360, tag="ui_opt_current_sim_params")

                                with dpg.collapsing_header(label="Parameters", default_open=False):
                                    with dpg.tree_node(label="Additional Settings", default_open=False):
                                        dpg.add_checkbox(
                                            label="Material Coevolution",
                                            default_value=bool(getattr(self, "optimization_coevolve_material", True)),
                                            callback=self._set_optimization_param,
                                            user_data="optimization_coevolve_material",
                                            tag="ui_opt_coevolve_material",
                                        )
                                        dpg.add_checkbox(
                                            label="Controller Coevolution",
                                            default_value=bool(getattr(self, "optimization_coevolve_controller", True)),
                                            callback=self._set_optimization_param,
                                            user_data="optimization_coevolve_controller",
                                            tag="ui_opt_coevolve_controller",
                                        )
                                        dpg.add_checkbox(
                                            label="Strict Sensor Models",
                                            default_value=bool(getattr(self, "optimization_sensor_model_strict_mode", True)),
                                            callback=self._set_optimization_param,
                                            user_data="optimization_sensor_model_strict_mode",
                                            tag="ui_opt_sensor_model_strict_mode",
                                        )

                                    with dpg.tree_node(label="Sensor", default_open=False):
                                        dpg.add_button(
                                            label=self._optimization_sensor_family_mode_button_label(),
                                            callback=self._toggle_optimization_sensor_family_mode,
                                            width=compact_combo_w,
                                            tag="ui_opt_sensor_family_evolution_mode",
                                        )
                                        with dpg.tooltip(parent="ui_opt_sensor_family_evolution_mode"):
                                            dpg.add_text("Split mode gives each selected family its own population. Genome mode evolves the family choice as a categorical gene.", wrap=300)
                                        dpg.add_separator()
                                        selected_families = set(self._selected_sensor_families(getattr(self, "optimization_sensor_families_text", "")))
                                        self.optimization_sensor_family_checkbox_tags = {}
                                        dpg.add_text("Fingertip Sensor Families", color=(180, 180, 180, 255))
                                        for idx, family_name in enumerate(self._sensor_family_items()):
                                            family_value = "ideal" if str(family_name).strip().lower() == "ideal" else str(family_name).strip().upper()
                                            tag = f"ui_opt_sensor_family_cb_{idx}"
                                            self.optimization_sensor_family_checkbox_tags[family_value] = tag
                                            dpg.add_checkbox(
                                                label=str(family_value),
                                                default_value=(family_value in selected_families),
                                                callback=self._set_optimization_selector_checkbox,
                                                user_data={"kind": "sensor_family", "value": family_value},
                                                tag=tag,
                                            )

                                        dpg.add_separator()
                                        selected_noise_presets = set(self._selected_noise_presets(getattr(self, "optimization_noise_quality_presets_text", ui_defaults.DEFAULT_OPTIMIZATION_NOISE_QUALITY_PRESETS_TEXT)))
                                        self.optimization_noise_preset_checkbox_tags = {}
                                        dpg.add_text("Noise Quality Presets", color=(180, 180, 180, 255))
                                        for idx, preset_name in enumerate(ui_defaults.NOISE_QUALITY_PRESET_OPTIONS):
                                            preset_value = str(preset_name)
                                            tag = f"ui_opt_noise_preset_cb_{idx}"
                                            self.optimization_noise_preset_checkbox_tags[preset_value] = tag
                                            dpg.add_checkbox(
                                                label=preset_value,
                                                default_value=(preset_value in selected_noise_presets),
                                                callback=self._set_optimization_selector_checkbox,
                                                user_data={"kind": "noise_preset", "value": preset_value},
                                                tag=tag,
                                            )

                                    with dpg.tree_node(label="Controller", default_open=False):
                                        selected_controller_types = self._selected_controller_types(getattr(self, "optimization_controller_types_text", ui_defaults.DEFAULT_OPTIMIZATION_CONTROLLER_TYPES))
                                        dpg.add_combo(
                                            list(ui_defaults.CONTROLLER_TYPE_ITEMS),
                                            default_value=str((selected_controller_types or [ui_defaults.DEFAULT_CONTROLLER_TYPE])[0]),
                                            label="Controller Type",
                                            callback=self._set_optimization_param,
                                            user_data="optimization_controller_types_text",
                                            width=compact_combo_w,
                                            tag="ui_opt_controller_types",
                                        )
                                        with dpg.group(tag="ui_opt_controller_shared_group"):
                                            dpg.add_separator()
                                            dpg.add_text("Sampling Freq (Hz) | (min,max)", color=(180, 180, 180, 255))
                                            with dpg.group(horizontal=True):
                                                dpg.add_input_float(label="", default_value=float(getattr(self, "optimization_ctrl_rate_min_hz", ui_defaults.DEFAULT_OPTIMIZATION_CTRL_RATE_MIN_HZ)), callback=self._set_optimization_param, user_data="optimization_ctrl_rate_min_hz", width=optimization_range_input_w, format="%.3f", tag="ui_opt_ctrl_rate_min_hz")
                                                dpg.add_input_float(label="", default_value=float(getattr(self, "optimization_ctrl_rate_max_hz", ui_defaults.DEFAULT_OPTIMIZATION_CTRL_RATE_MAX_HZ)), callback=self._set_optimization_param, user_data="optimization_ctrl_rate_max_hz", width=optimization_range_input_w, format="%.3f", tag="ui_opt_ctrl_rate_max_hz")
                                            dpg.add_separator()
                                            dpg.add_text("Pre-Contact Closing Scale | (min,max)", color=(180, 180, 180, 255))
                                            with dpg.group(horizontal=True):
                                                dpg.add_input_float(label="", default_value=float(getattr(self, "optimization_pre_contact_velocity_scale_min", ui_defaults.DEFAULT_OPTIMIZATION_PRE_CONTACT_VELOCITY_SCALE_MIN)), callback=self._set_optimization_param, user_data="optimization_pre_contact_velocity_scale_min", width=optimization_range_input_w, format="%.3f", tag="ui_opt_pre_contact_vel_scale_min")
                                                dpg.add_input_float(label="", default_value=float(getattr(self, "optimization_pre_contact_velocity_scale_max", ui_defaults.DEFAULT_OPTIMIZATION_PRE_CONTACT_VELOCITY_SCALE_MAX)), callback=self._set_optimization_param, user_data="optimization_pre_contact_velocity_scale_max", width=optimization_range_input_w, format="%.3f", tag="ui_opt_pre_contact_vel_scale_max")
                                        with dpg.group(tag="ui_opt_controller_pid_group"):
                                            dpg.add_separator()
                                            dpg.add_text("Kp | (min,max)", color=(180, 180, 180, 255))
                                            with dpg.group(horizontal=True):
                                                dpg.add_input_float(label="", default_value=float(getattr(self, "optimization_pid_kp_min", ui_defaults.DEFAULT_PID_KP_MIN)), callback=self._set_optimization_param, user_data="optimization_pid_kp_min", width=optimization_range_input_w, format="%.6f", tag="ui_opt_pid_kp_min")
                                                dpg.add_input_float(label="", default_value=float(getattr(self, "optimization_pid_kp_max", ui_defaults.DEFAULT_PID_KP_MAX)), callback=self._set_optimization_param, user_data="optimization_pid_kp_max", width=optimization_range_input_w, format="%.6f", tag="ui_opt_pid_kp_max")
                                            dpg.add_separator()
                                            dpg.add_text("Ki | (min,max)", color=(180, 180, 180, 255))
                                            with dpg.group(horizontal=True):
                                                dpg.add_input_float(label="", default_value=float(getattr(self, "optimization_pid_ki_min", ui_defaults.DEFAULT_PID_KI_MIN)), callback=self._set_optimization_param, user_data="optimization_pid_ki_min", width=optimization_range_input_w, format="%.6f", tag="ui_opt_pid_ki_min")
                                                dpg.add_input_float(label="", default_value=float(getattr(self, "optimization_pid_ki_max", ui_defaults.DEFAULT_PID_KI_MAX)), callback=self._set_optimization_param, user_data="optimization_pid_ki_max", width=optimization_range_input_w, format="%.6f", tag="ui_opt_pid_ki_max")
                                            dpg.add_separator()
                                            dpg.add_text("Kd | (min,max)", color=(180, 180, 180, 255))
                                            with dpg.group(horizontal=True):
                                                dpg.add_input_float(label="", default_value=float(getattr(self, "optimization_pid_kd_min", ui_defaults.DEFAULT_PID_KD_MIN)), callback=self._set_optimization_param, user_data="optimization_pid_kd_min", width=optimization_range_input_w, format="%.6f", tag="ui_opt_pid_kd_min")
                                                dpg.add_input_float(label="", default_value=float(getattr(self, "optimization_pid_kd_max", ui_defaults.DEFAULT_PID_KD_MAX)), callback=self._set_optimization_param, user_data="optimization_pid_kd_max", width=optimization_range_input_w, format="%.6f", tag="ui_opt_pid_kd_max")

                                        with dpg.group(tag="ui_opt_controller_mpc_group"):
                                            dpg.add_separator()
                                            dpg.add_text("Q | (min,max)", color=(180, 180, 180, 255))
                                            with dpg.group(horizontal=True):
                                                dpg.add_input_float(label="", default_value=float(getattr(self, "optimization_mpc_q_min", ui_defaults.MPC_Q_MIN)), callback=self._set_optimization_param, user_data="optimization_mpc_q_min", width=optimization_range_input_w, format="%.6f", tag="ui_opt_mpc_q_min")
                                                dpg.add_input_float(label="", default_value=float(getattr(self, "optimization_mpc_q_max", ui_defaults.MPC_Q_MAX)), callback=self._set_optimization_param, user_data="optimization_mpc_q_max", width=optimization_range_input_w, format="%.6f", tag="ui_opt_mpc_q_max")
                                            dpg.add_separator()
                                            dpg.add_text("R | (min,max)", color=(180, 180, 180, 255))
                                            with dpg.group(horizontal=True):
                                                dpg.add_input_float(label="", default_value=float(getattr(self, "optimization_mpc_r_min", ui_defaults.MPC_R_MIN)), callback=self._set_optimization_param, user_data="optimization_mpc_r_min", width=optimization_range_input_w, format="%.6f", tag="ui_opt_mpc_r_min")
                                                dpg.add_input_float(label="", default_value=float(getattr(self, "optimization_mpc_r_max", ui_defaults.MPC_R_MAX)), callback=self._set_optimization_param, user_data="optimization_mpc_r_max", width=optimization_range_input_w, format="%.6f", tag="ui_opt_mpc_r_max")
                                            dpg.add_separator()
                                            dpg.add_text("L_f | (min,max)", color=(180, 180, 180, 255))
                                            with dpg.group(horizontal=True):
                                                dpg.add_input_float(label="", default_value=float(getattr(self, "optimization_mpc_lf_min", ui_defaults.MPC_LF_MIN)), callback=self._set_optimization_param, user_data="optimization_mpc_lf_min", width=optimization_range_input_w, format="%.4f", tag="ui_opt_mpc_lf_min")
                                                dpg.add_input_float(label="", default_value=float(getattr(self, "optimization_mpc_lf_max", ui_defaults.MPC_LF_MAX)), callback=self._set_optimization_param, user_data="optimization_mpc_lf_max", width=optimization_range_input_w, format="%.4f", tag="ui_opt_mpc_lf_max")
                                            dpg.add_separator()
                                            dpg.add_text("L_d | (min,max)", color=(180, 180, 180, 255))
                                            with dpg.group(horizontal=True):
                                                dpg.add_input_float(label="", default_value=float(getattr(self, "optimization_mpc_ld_min", ui_defaults.MPC_LD_MIN)), callback=self._set_optimization_param, user_data="optimization_mpc_ld_min", width=optimization_range_input_w, format="%.5f", tag="ui_opt_mpc_ld_min")
                                                dpg.add_input_float(label="", default_value=float(getattr(self, "optimization_mpc_ld_max", ui_defaults.MPC_LD_MAX)), callback=self._set_optimization_param, user_data="optimization_mpc_ld_max", width=optimization_range_input_w, format="%.5f", tag="ui_opt_mpc_ld_max")
                                            dpg.add_separator()
                                            dpg.add_text("Horizon | (min,max)", color=(180, 180, 180, 255))
                                            with dpg.group(horizontal=True):
                                                dpg.add_input_int(label="", default_value=int(getattr(self, "optimization_mpc_horizon_min", ui_defaults.MPC_HORIZON_MIN)), callback=self._set_optimization_param, user_data="optimization_mpc_horizon_min", width=optimization_range_input_w, tag="ui_opt_mpc_horizon_min")
                                                dpg.add_input_int(label="", default_value=int(getattr(self, "optimization_mpc_horizon_max", ui_defaults.MPC_HORIZON_MAX)), callback=self._set_optimization_param, user_data="optimization_mpc_horizon_max", width=optimization_range_input_w, tag="ui_opt_mpc_horizon_max")
                                        with dpg.group(tag="ui_opt_controller_fixed_group"):
                                            with dpg.tooltip(parent="ui_opt_controller_fixed_group"):
                                                dpg.add_text("Controller coevolution disabled: optimization uses manual controller values from the active configuration.", wrap=300)

                                    with dpg.tree_node(label="Filtering", default_open=False):
                                        selected_filter_methods = self._selected_input_filter_methods(getattr(self, "optimization_input_filter_methods_text", ""))
                                        with dpg.group(tag="ui_opt_filtering_group"):
                                            dpg.add_combo(
                                                list(getattr(ui_defaults, "CONTROLLER_INPUT_FILTER_METHOD_ITEMS", ("lpf", "abg", "robust_lpf"))),
                                                default_value=str(
                                                    (selected_filter_methods or [getattr(ui_defaults, "DEFAULT_CONTROLLER_INPUT_FILTER_METHOD", "lpf")])[0]
                                                ),
                                                label="Input Filter Method",
                                                callback=self._set_optimization_param,
                                                user_data="optimization_input_filter_methods_text",
                                                width=compact_combo_w,
                                                tag="ui_opt_input_filter_methods",
                                            )
                                            dpg.add_separator()
                                            dpg.add_text("Input Alpha | (min,max)", color=(180, 180, 180, 255))
                                            with dpg.group(horizontal=True):
                                                dpg.add_input_float(label="", default_value=float(getattr(self, "optimization_input_alpha_min", ui_defaults.DEFAULT_OPTIMIZATION_INPUT_ALPHA_MIN)), callback=self._set_optimization_param, user_data="optimization_input_alpha_min", width=optimization_range_input_w, format="%.4f", tag="ui_opt_input_alpha_min")
                                                dpg.add_input_float(label="", default_value=float(getattr(self, "optimization_input_alpha_max", ui_defaults.DEFAULT_OPTIMIZATION_INPUT_ALPHA_MAX)), callback=self._set_optimization_param, user_data="optimization_input_alpha_max", width=optimization_range_input_w, format="%.4f", tag="ui_opt_input_alpha_max")
                                            dpg.add_separator()
                                            dpg.add_text("Input Beta | (min,max)", color=(180, 180, 180, 255))
                                            with dpg.group(horizontal=True):
                                                dpg.add_input_float(label="", default_value=float(getattr(self, "optimization_input_beta_min", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_INPUT_BETA_MIN", 0.0))), callback=self._set_optimization_param, user_data="optimization_input_beta_min", width=optimization_range_input_w, format="%.4f", tag="ui_opt_input_beta_min")
                                                dpg.add_input_float(label="", default_value=float(getattr(self, "optimization_input_beta_max", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_INPUT_BETA_MAX", 1.0))), callback=self._set_optimization_param, user_data="optimization_input_beta_max", width=optimization_range_input_w, format="%.4f", tag="ui_opt_input_beta_max")
                                            dpg.add_separator()
                                            dpg.add_text("Input Gamma | (min,max)", color=(180, 180, 180, 255))
                                            with dpg.group(horizontal=True):
                                                dpg.add_input_float(label="", default_value=float(getattr(self, "optimization_input_gamma_min", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_INPUT_GAMMA_MIN", 0.0))), callback=self._set_optimization_param, user_data="optimization_input_gamma_min", width=optimization_range_input_w, format="%.4f", tag="ui_opt_input_gamma_min")
                                                dpg.add_input_float(label="", default_value=float(getattr(self, "optimization_input_gamma_max", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_INPUT_GAMMA_MAX", 1.0))), callback=self._set_optimization_param, user_data="optimization_input_gamma_max", width=optimization_range_input_w, format="%.4f", tag="ui_opt_input_gamma_max")

                                    with dpg.tree_node(label="Material", default_open=False):
                                        material_body_items = list(self._sensor_tip_body_items())
                                        selected_material_body = self._normalize_tip_body_type(
                                            getattr(self, "optimization_material_backend_body_type", sensor_defaults.DEFAULT_TIP_BODY_TYPE)
                                        )
                                        dpg.add_combo(
                                            material_body_items,
                                            default_value=selected_material_body,
                                            label="Body Backend",
                                            callback=self._set_optimization_param,
                                            user_data="optimization_material_backend_body_type",
                                            width=compact_combo_w,
                                            tag="ui_opt_material_backend_body",
                                        )
                                        dpg.add_combo(
                                            ["continuous", "preset_subset"],
                                            default_value=str(getattr(self, "optimization_material_mode", "continuous")),
                                            label="Mode",
                                            callback=self._set_optimization_param,
                                            user_data="optimization_material_mode",
                                            width=compact_combo_w,
                                            tag="ui_opt_material_mode",
                                        )
                                        dpg.add_button(
                                            label=self._optimization_material_range_scope_button_label(),
                                            callback=self._toggle_optimization_material_range_scope,
                                            width=max(compact_combo_w, 260),
                                            tag="ui_opt_material_range_scope_toggle",
                                        )
                                        dpg.add_button(
                                            label=self._optimization_material_preset_scope_button_label(),
                                            callback=self._toggle_optimization_material_preset_scope,
                                            width=max(compact_combo_w, 260),
                                            tag="ui_opt_material_preset_scope_toggle",
                                        )
                                        with dpg.group(tag="ui_opt_material_presets_tree"):
                                            dpg.add_text("Preset Families", color=(180, 180, 180, 255))
                                            selected_presets = set(self._selected_material_presets(getattr(self, "optimization_material_presets_text", "")))
                                            profile_options = list(self._tip_profile_items_for_body(selected_material_body))
                                            self.optimization_material_preset_checkbox_tags = {}
                                            with dpg.group(tag="ui_opt_material_presets_group"):
                                                for idx, preset in enumerate(profile_options):
                                                    preset_name = str(preset)
                                                    tag = f"ui_opt_material_preset_cb_{idx}"
                                                    self.optimization_material_preset_checkbox_tags[preset_name] = tag
                                                    dpg.add_checkbox(
                                                        label=preset_name,
                                                        default_value=(preset_name in selected_presets),
                                                        callback=self._set_optimization_selector_checkbox,
                                                        user_data={"kind": "material_preset", "value": preset_name},
                                                        tag=tag,
                                                    )
                                        with dpg.group(tag="ui_opt_material_family_presets_group"):
                                            pass
                                        self._sync_optimization_material_family_preset_controls()
                                        with dpg.group(tag="ui_opt_object_material_presets_tree"):
                                            dpg.add_text("Object Material Presets (Fixed Anchor)", color=(180, 180, 180, 255))
                                            selected_object_presets = set(self._selected_object_material_presets(getattr(self, "optimization_object_material_presets_text", "")))
                                            object_preset_options = [
                                                str(v)
                                                for v in list(getattr(ui_defaults, "OBJECT_MATERIAL_PRESET_OPTIONS", ("balanced",)))
                                            ]
                                            self.optimization_object_material_preset_checkbox_tags = {}
                                            with dpg.group(tag="ui_opt_object_material_presets_group"):
                                                for idx, preset in enumerate(object_preset_options):
                                                    preset_name = str(preset)
                                                    tag = f"ui_opt_object_material_preset_cb_{idx}"
                                                    self.optimization_object_material_preset_checkbox_tags[preset_name] = tag
                                                    dpg.add_checkbox(
                                                        label=preset_name,
                                                        default_value=(preset_name in selected_object_presets),
                                                        callback=self._set_optimization_selector_checkbox,
                                                        user_data={"kind": "object_material_preset", "value": preset_name},
                                                        tag=tag,
                                                    )
                                        with dpg.group(tag="ui_opt_material_fixed_family_group"):
                                            profile_options = list(self._tip_profile_items_for_body(selected_material_body))
                                            dpg.add_combo(
                                                profile_options,
                                                default_value=str(getattr(self, "optimization_material_fixed_family", profile_options[0] if profile_options else "balanced") or "balanced"),
                                                label="Fixed Preset",
                                                callback=self._set_optimization_param,
                                                user_data="optimization_material_fixed_family",
                                                width=compact_combo_w,
                                                tag="ui_opt_material_fixed_family",
                                            )
                                        with dpg.group(tag="ui_opt_material_ranges_group"):
                                            dpg.add_separator()
                                            dpg.add_text("Young | (min,max)", color=(180, 180, 180, 255))
                                            with dpg.group(horizontal=True):
                                                dpg.add_input_float(
                                                    label="",
                                                    default_value=float(getattr(self, "optimization_young_min", 1e3)),
                                                    callback=self._set_optimization_param,
                                                    user_data="optimization_young_min",
                                                    width=optimization_range_input_w,
                                                    format="%.0f",
                                                    tag="ui_opt_young_min",
                                                )
                                                dpg.add_input_float(
                                                    label="",
                                                    default_value=float(getattr(self, "optimization_young_max", 2e5)),
                                                    callback=self._set_optimization_param,
                                                    user_data="optimization_young_max",
                                                    width=optimization_range_input_w,
                                                    format="%.0f",
                                                    tag="ui_opt_young_max",
                                                )
                                            dpg.add_separator()
                                            dpg.add_text("Damping | (min,max)", color=(180, 180, 180, 255))
                                            with dpg.group(horizontal=True):
                                                dpg.add_input_float(
                                                    label="",
                                                    default_value=float(getattr(self, "optimization_damping_min", 0.0)),
                                                    callback=self._set_optimization_param,
                                                    user_data="optimization_damping_min",
                                                    width=optimization_range_input_w,
                                                    format="%.4f",
                                                    tag="ui_opt_damping_min",
                                                )
                                                dpg.add_input_float(
                                                    label="",
                                                    default_value=float(getattr(self, "optimization_damping_max", 0.35)),
                                                    callback=self._set_optimization_param,
                                                    user_data="optimization_damping_max",
                                                    width=optimization_range_input_w,
                                                    format="%.4f",
                                                    tag="ui_opt_damping_max",
                                                )
                                            dpg.add_separator()
                                            dpg.add_text("Poisson | (min,max)", color=(180, 180, 180, 255))
                                            with dpg.group(horizontal=True):
                                                dpg.add_input_float(
                                                    label="",
                                                    default_value=float(getattr(self, "optimization_poisson_min", 0.0)),
                                                    callback=self._set_optimization_param,
                                                    user_data="optimization_poisson_min",
                                                    width=optimization_range_input_w,
                                                    format="%.4f",
                                                    tag="ui_opt_poisson_min",
                                                )
                                                dpg.add_input_float(
                                                    label="",
                                                    default_value=float(getattr(self, "optimization_poisson_max", 0.49)),
                                                    callback=self._set_optimization_param,
                                                    user_data="optimization_poisson_max",
                                                    width=optimization_range_input_w,
                                                    format="%.4f",
                                                    tag="ui_opt_poisson_max",
                                                )
                                        with dpg.group(tag="ui_opt_material_family_ranges_group"):
                                            pass
                                        self._sync_optimization_material_family_range_controls()
                                        with dpg.group(tag="ui_opt_material_fixed_cont_group"):
                                            dpg.add_input_float(
                                                label="Fixed Young",
                                                default_value=float(getattr(self, "optimization_material_fixed_young", ui_defaults.OPT_YOUNG_MIN)),
                                                callback=self._set_optimization_param,
                                                user_data="optimization_material_fixed_young",
                                                width=compact_slider_w,
                                                format="%.0f",
                                                tag="ui_opt_material_fixed_young",
                                            )
                                            dpg.add_input_float(
                                                label="Fixed Damping",
                                                default_value=float(getattr(self, "optimization_material_fixed_damping", ui_defaults.OPT_DAMPING_MIN)),
                                                callback=self._set_optimization_param,
                                                user_data="optimization_material_fixed_damping",
                                                width=compact_slider_w,
                                                format="%.4f",
                                                tag="ui_opt_material_fixed_damping",
                                            )
                                            dpg.add_input_float(
                                                label="Fixed Poisson",
                                                default_value=float(getattr(self, "optimization_material_fixed_poisson", ui_defaults.OPT_POISSON_MIN)),
                                                callback=self._set_optimization_param,
                                                user_data="optimization_material_fixed_poisson",
                                                width=compact_slider_w,
                                                format="%.4f",
                                                tag="ui_opt_material_fixed_poisson",
                                            )

                                    with dpg.tree_node(label="Scenarios", default_open=False):
                                        selected_scenario_ids = set(self._selected_scenario_ids(getattr(self, "optimization_scenarios_text", "")))
                                        self.optimization_scenario_checkbox_tags = {}
                                        for idx, scenario_label in enumerate(list_scenario_labels()):
                                            scenario_id = scenario_label
                                            try:
                                                scenario_id = str(scenario_label_to_id(scenario_label))
                                            except (KeyError, ValueError):
                                                scenario_id = str(scenario_label)
                                            if is_position_trajectory_scenario(scenario_id):
                                                continue
                                            tag = f"ui_opt_scenario_cb_{idx}"
                                            self.optimization_scenario_checkbox_tags[scenario_id] = tag
                                            dpg.add_checkbox(
                                                label=str(scenario_label),
                                                default_value=(scenario_id in selected_scenario_ids),
                                                callback=self._set_optimization_selector_checkbox,
                                                user_data={"kind": "scenario", "value": scenario_id},
                                                tag=tag,
                                            )

                                with dpg.collapsing_header(label="Results", default_open=False):
                                    dpg.add_combo(
                                        [],
                                        default_value="",
                                        label="Current Best",
                                        callback=self._on_select_best_candidate,
                                        width=compact_combo_w,
                                        tag="ui_opt_best_candidate_combo",
                                    )
                                    dpg.add_button(
                                        label="Apply Best",
                                        callback=self._apply_selected_best_candidate,
                                        width=compact_action_btn_w,
                                        tag="ui_btn_opt_apply_best",
                                    )
                                    dpg.add_combo(
                                        self.state.get_saved_optimization_results(),
                                        default_value="",
                                        label="Saved Results",
                                        callback=self._on_select_saved_optimization_result,
                                        width=compact_combo_w,
                                        tag="ui_opt_saved_result_combo",
                                    )
                                    dpg.add_button(
                                        label="Import Bests",
                                        callback=self._import_saved_optimization_result,
                                        width=compact_action_btn_w,
                                        tag="ui_btn_opt_import_saved",
                                    )

                            # ── Advanced tab ─────────────────────────────────
                            with dpg.tab(label="Advanced", tag="ui_advanced_tab"):
                                with dpg.collapsing_header(label="Performance", default_open=True):
                                    dpg.add_slider_float(
                                        label="UI Update FPS",
                                        default_value=float(getattr(self.state, "ui_target_fps", ui_defaults.DEFAULT_UI_TARGET_FPS)),
                                        min_value=float(ui_defaults.UI_TARGET_FPS_MIN),
                                        max_value=float(ui_defaults.UI_TARGET_FPS_MAX),
                                        format="%.0f fps",
                                        callback=self._set_var,
                                        user_data="ui_target_fps",
                                        width=compact_slider_w,
                                        tag="ui_perf_ui_target_fps",
                                    )
                                    dpg.add_slider_float(
                                        label="Camera Render FPS",
                                        default_value=float(getattr(self.state, "camera_render_max_fps", ui_defaults.DEFAULT_CAMERA_RENDER_MAX_FPS)),
                                        min_value=float(ui_defaults.CAMERA_RENDER_MAX_FPS_MIN),
                                        max_value=float(ui_defaults.CAMERA_RENDER_MAX_FPS_MAX),
                                        format="%.0f fps",
                                        callback=self._set_var,
                                        user_data="camera_render_max_fps",
                                        width=compact_slider_w,
                                        tag="ui_perf_camera_render_max_fps",
                                    )
                                    dpg.add_checkbox(
                                        label="Live Preview",
                                        default_value=bool(getattr(self.state, "live_preview_enabled", ui_defaults.DEFAULT_LIVE_PREVIEW_ENABLED)),
                                        callback=self._set_var,
                                        user_data="live_preview_enabled",
                                        tag="ui_perf_live_preview_enabled",
                                    )

                                with dpg.collapsing_header(label="Signal Processing", default_open=False):
                                    dpg.add_combo(list(ui_defaults.SENSOR_SIGN_MODE_ITEMS), default_value=str(getattr(self.state, "sensor_sign_mode", ui_defaults.DEFAULT_SENSOR_SIGN_MODE_FALLBACK) or ui_defaults.DEFAULT_SENSOR_SIGN_MODE_FALLBACK), label="Sensor Sign Mode",
                                                  callback=self._set_var, user_data="sensor_sign_mode", width=compact_combo_w, tag="ui_sensor_sign_mode")
                                    dpg.add_slider_float(label="Proximal Weight", default_value=float(getattr(self.state, "topology_prox_weight", ui_defaults.DEFAULT_TOPOLOGY_PROX_WEIGHT)), min_value=0.0, max_value=1.0,
                                                         format="%.2f", callback=self._set_var, user_data="topology_prox_weight", width=compact_slider_w, tag="ui_topology_prox")
                                    dpg.add_slider_float(label="Distal Weight", default_value=float(getattr(self.state, "topology_dist_weight", ui_defaults.DEFAULT_TOPOLOGY_DIST_WEIGHT)), min_value=0.0, max_value=1.0,
                                                         format="%.2f", callback=self._set_var, user_data="topology_dist_weight", width=compact_slider_w, tag="ui_topology_dist")
                                    dpg.add_slider_float(label="Balance Gain", default_value=float(getattr(self.state, "topology_balance_gain", ui_defaults.DEFAULT_TOPOLOGY_BALANCE_GAIN)), min_value=0.0, max_value=1.0,
                                                         format="%.2f", callback=self._set_var, user_data="topology_balance_gain", width=compact_slider_w, tag="ui_topology_bal")
                                    dpg.add_slider_float(label="Cross Coupling", default_value=float(getattr(self.state, "topology_cross_coupling", ui_defaults.DEFAULT_TOPOLOGY_CROSS_COUPLING)), min_value=0.0, max_value=1.0,
                                                         format="%.2f", callback=self._set_var, user_data="topology_cross_coupling", width=compact_slider_w, tag="ui_topology_cross")

                                with dpg.collapsing_header(label="Camera", default_open=False):
                                    dpg.add_combo(["auto", "free", "fixed"], default_value=self.state.camera_mode, label="Mode",
                                                  callback=self._set_var, user_data="camera_mode", width=compact_combo_w, tag="ui_camera_mode")
                                    dpg.add_slider_int(label="Fixed Camera ID", default_value=self.state.camera_id, min_value=0, max_value=32,
                                                       callback=self._set_var, user_data="camera_id", width=compact_slider_w)
                                    with dpg.tree_node(label="Pose", default_open=False):
                                        dpg.add_slider_float(label="Azimuth", default_value=self.state.camera_azimuth, min_value=-180.0, max_value=180.0,
                                                             callback=self._set_var, user_data="camera_azimuth", width=compact_slider_w, tag="ui_camera_azimuth")
                                        dpg.add_slider_float(label="Elevation", default_value=self.state.camera_elevation, min_value=-89.0, max_value=89.0,
                                                             callback=self._set_var, user_data="camera_elevation", width=compact_slider_w, tag="ui_camera_elevation")
                                        dpg.add_slider_float(label="Distance", default_value=self.state.camera_distance, min_value=0.05, max_value=3.0,
                                                             callback=self._set_var, user_data="camera_distance", width=compact_slider_w, tag="ui_camera_distance")
                                    with dpg.tree_node(label="LookAt", default_open=False):
                                        dpg.add_slider_float(label="LookAt X", default_value=self.state.camera_lookat_x, min_value=-1.0, max_value=1.0,
                                                             callback=self._set_var, user_data="camera_lookat_x", width=compact_slider_w, tag="ui_camera_lookat_x")
                                        dpg.add_slider_float(label="LookAt Y", default_value=self.state.camera_lookat_y, min_value=-1.0, max_value=1.0,
                                                             callback=self._set_var, user_data="camera_lookat_y", width=compact_slider_w, tag="ui_camera_lookat_y")
                                        dpg.add_slider_float(label="LookAt Z", default_value=self.state.camera_lookat_z, min_value=-1.0, max_value=1.0,
                                                             callback=self._set_var, user_data="camera_lookat_z", width=compact_slider_w, tag="ui_camera_lookat_z")

                                with dpg.collapsing_header(label="Debug", default_open=False):
                                    dpg.add_button(
                                        label="Show Debug",
                                        callback=self._toggle_debug_window,
                                        width=compact_action_btn_w,
                                        tag="ui_btn_toggle_debug",
                                    )

                with dpg.child_window(border=False, width=-1, height=-1, no_scrollbar=True, no_scroll_with_mouse=True, horizontal_scrollbar=False, tag=self.right_panel_tag):
                    dpg.bind_item_theme(self.right_panel_tag, self._right_panel_theme)
                    adc_plot_label, adc_axis_label, adc_prev_label = self._sensor_measurement_labels()
                    with dpg.group(horizontal=True):
                        with dpg.group(tag="ui_plot_slot_1"):
                            with dpg.plot(label="Force Tracking", height=400, width=540, tag="plot_force_tracking", show=self.state.show_force_plot):
                                dpg.add_plot_legend(tag="legend_force", show=bool(getattr(self.state, "plot_show_legends", True)))
                                dpg.add_plot_axis(dpg.mvXAxis, label="Time (s)", tag="x_axis_f")
                                dpg.add_plot_axis(dpg.mvYAxis, label="Force (N)", tag="y_axis_f")
                                dpg.set_axis_limits("y_axis_f", self.state.force_y_min, self.state.force_y_max)
                                dpg.add_line_series([], [], label="Target", parent="y_axis_f", tag="s_target")
                                dpg.add_line_series([], [], label="Controller Input (Filtered Aggregate)", parent="y_axis_f", tag="s_force_filt")
                                dpg.add_line_series([], [], label="Tip Aggregate (Raw)", parent="y_axis_f", tag="s_force_raw_agg")
                                dpg.add_line_series([], [], label="Tip Peak (Raw Max)", parent="y_axis_f", tag="s_force_raw_peak")
                                dpg.add_line_series([], [], label="Ideal Aggregate (Raw MuJoCo)", parent="y_axis_f", tag="s_force_ideal")
                                dpg.add_line_series([], [], label="Prev Target", parent="y_axis_f", tag="s_prev_target", show=False)
                                dpg.add_line_series([], [], label="Prev Controller Input", parent="y_axis_f", tag="s_prev_force_filt", show=False)
                                dpg.add_line_series([], [], label="Prev Tip Aggregate", parent="y_axis_f", tag="s_prev_force_raw_agg", show=False)
                                dpg.add_line_series([], [], label="Prev Tip Peak", parent="y_axis_f", tag="s_prev_force_raw_peak", show=False)
                                dpg.add_line_series([], [], label="Prev Ideal Aggregate", parent="y_axis_f", tag="s_prev_force_ideal", show=False)

                        with dpg.group(tag="ui_plot_slot_2"):
                            with dpg.plot(label=adc_plot_label, height=400, width=540, tag="plot_adc", show=self.state.show_adc_plot):
                                dpg.add_plot_legend(tag="legend_adc", show=bool(getattr(self.state, "plot_show_legends", True)))
                                dpg.add_plot_axis(dpg.mvXAxis, label="Time (s)", tag="x_axis_a")
                                dpg.add_plot_axis(dpg.mvYAxis, label=adc_axis_label, tag="y_axis_a")
                                dpg.set_axis_limits("y_axis_a", self.state.adc_y_min, self.state.adc_y_max)
                                dpg.add_line_series([], [], label=adc_prev_label, parent="y_axis_a", tag="s_prev_adc_mean", show=False)

                    with dpg.group(horizontal=True):
                        with dpg.group(tag="ui_plot_slot_3"):
                            with dpg.plot(label="Joint Torques", height=400, width=540, tag="plot_torque", show=self.state.show_torque_plot):
                                dpg.add_plot_legend(tag="legend_torque", show=bool(getattr(self.state, "plot_show_legends", True)))
                                dpg.add_plot_axis(dpg.mvXAxis, label="Time (s)", tag="x_axis_t")
                                dpg.add_plot_axis(dpg.mvYAxis, label="Torque (Nm)", tag="y_axis_t")
                                dpg.set_axis_limits("y_axis_t", self.state.torque_y_min, self.state.torque_y_max)
                                dpg.add_line_series([], [], label="Prev Mean Torque", parent="y_axis_t", tag="s_prev_torque_mean", show=False)

                        with dpg.group(tag="ui_plot_slot_4"):
                            with dpg.plot(label="Controller Diagnostics", height=400, width=540, tag="plot_diag", show=self.state.show_diag_plot):
                                dpg.add_plot_legend(tag="legend_diag", show=bool(getattr(self.state, "plot_show_legends", True)))
                                dpg.add_plot_axis(dpg.mvXAxis, label="Time (s)", tag="x_axis_diag")
                                dpg.add_plot_axis(dpg.mvYAxis, label="Cmd / Error", tag="y_axis_diag")
                                dpg.set_axis_limits("y_axis_diag", -0.7, 0.7)
                                dpg.add_line_series([], [], label="Error", parent="y_axis_diag", tag="s_err")
                                dpg.add_line_series([], [], label="Total Output", parent="y_axis_diag", tag="s_tot")
                                dpg.add_line_series([], [], label="P / dU", parent="y_axis_diag", tag="s_p")
                                dpg.add_line_series([], [], label="I / d_est", parent="y_axis_diag", tag="s_i")
                                dpg.add_line_series([], [], label="D Component", parent="y_axis_diag", tag="s_d")
                                dpg.add_line_series([], [], label="Prev Error", parent="y_axis_diag", tag="s_prev_err", show=False)
                                dpg.add_line_series([], [], label="Prev Total Output", parent="y_axis_diag", tag="s_prev_tot", show=False)
                                dpg.add_line_series([], [], label="Prev P / dU", parent="y_axis_diag", tag="s_prev_p", show=False)
                                dpg.add_line_series([], [], label="Prev I / d_est", parent="y_axis_diag", tag="s_prev_i", show=False)
                                dpg.add_line_series([], [], label="Prev D Component", parent="y_axis_diag", tag="s_prev_d", show=False)

                    # Keep non-default plots off-layout and move them into slots when selected.
                    with dpg.group(show=False, tag="ui_plot_staging"):
                        with dpg.plot(label="Force Location (Capped Surface Projection)", height=400, width=540, tag="plot_force_location", show=bool(getattr(self.state, "show_force_location_plot", ui_defaults.DEFAULT_SHOW_FORCE_LOCATION_PLOT))):
                            dpg.add_plot_legend(tag="legend_force_location", show=bool(getattr(self.state, "plot_show_legends", True)))
                            dpg.add_plot_axis(dpg.mvXAxis, label="Arc Length s (m)", tag="x_axis_force_loc")
                            dpg.add_plot_axis(dpg.mvYAxis, label="Unwrapped Axial u (m)", tag="y_axis_force_loc")
                            dpg.set_axis_limits("x_axis_force_loc", -0.02, 0.02)
                            dpg.set_axis_limits("y_axis_force_loc", -0.02, 0.02)
                            dpg.add_line_series([], [], label="Unwrapped Capped Surface", parent="y_axis_force_loc", tag="s_force_loc_geom")

                        with dpg.plot(label="Optimization Fitness", height=400, width=540, tag="plot_optimization", show=False):
                            dpg.add_plot_legend(tag="legend_optimization", show=bool(getattr(self.state, "plot_show_legends", True)))
                            dpg.add_plot_axis(dpg.mvXAxis, label="Generation", tag="x_axis_opt")
                            dpg.add_plot_axis(dpg.mvYAxis, label="Fitness", tag="y_axis_opt")
                            dpg.set_axis_limits("x_axis_opt", 1.0, 2.0)
                            dpg.set_axis_limits("y_axis_opt", -1.0, 1.0)
                            dpg.add_line_series([], [], label="Best Fitness (all)", parent="y_axis_opt", tag="s_opt_best")
                            dpg.add_line_series([], [], label="Mean Fitness", parent="y_axis_opt", tag="s_opt_avg")
                            for _fam in self._sensor_family_items():
                                _fam_key = "ideal" if str(_fam).strip().lower() == "ideal" else str(_fam).strip().upper()
                                dpg.add_line_series(
                                    [], [], label=f"Best ({_fam_key})",
                                    parent="y_axis_opt", tag=f"s_opt_best_{_fam_key}",
                                )

                        with dpg.plot(label="Optimization Evolution (Per Individual)", height=400, width=540, tag="plot_optimization_evolution", show=False):
                            dpg.add_plot_legend(tag="legend_optimization_evolution", show=bool(getattr(self.state, "plot_show_legends", True)))
                            dpg.add_plot_axis(dpg.mvXAxis, label="Evaluated Individual Index", tag="x_axis_opt_evo")
                            dpg.add_plot_axis(dpg.mvYAxis, label="Normalized Value / Category Fraction", tag="y_axis_opt_evo")
                            dpg.set_axis_limits("x_axis_opt_evo", 1.0, 2.0)
                            dpg.set_axis_limits("y_axis_opt_evo", 0.0, 1.0)

        with dpg.window(
            label="Debug Panel",
            tag="ui_debug_window",
            width=420,
            height=600,
            pos=(10, 280),
            show=False,
            no_collapse=True,
            on_close=self._on_debug_window_close,
        ):
            dpg.add_text("Live diagnostics are throttled to reduce runtime overhead.", wrap=400, color=(170, 170, 170, 255))
            dpg.add_spacer(height=2)
            with dpg.tree_node(label="Overview", default_open=True, tag="ui_dbg_group_overview"):
                for idx in range(10):
                    dpg.add_text("-", tag=f"ui_dbg_overview_row_{idx:02d}")
            with dpg.tree_node(label="Runtime", default_open=False, tag="ui_dbg_group_runtime"):
                for idx in range(24):
                    dpg.add_text("-", tag=f"ui_dbg_runtime_row_{idx:02d}")
            with dpg.tree_node(label="Force + Sensors", default_open=False, tag="ui_dbg_group_force_sensors"):
                for idx in range(24):
                    dpg.add_text("-", tag=f"ui_dbg_force_sensors_row_{idx:02d}")
            with dpg.tree_node(label="Control", default_open=False, tag="ui_dbg_group_control"):
                for idx in range(20):
                    dpg.add_text("-", tag=f"ui_dbg_control_row_{idx:02d}")
            with dpg.tree_node(label="Compatibility + Plugin", default_open=False, tag="ui_dbg_group_compatibility"):
                for idx in range(14):
                    dpg.add_text("-", tag=f"ui_dbg_compatibility_row_{idx:02d}")
            with dpg.tree_node(label="Joint Offsets", default_open=False, tag="ui_dbg_group_offsets"):
                for idx in range(24):
                    dpg.add_text("-", tag=f"ui_dbg_offsets_row_{idx:02d}")
            with dpg.tree_node(label="Optimization Run Parameters", default_open=False, tag="ui_opt_run_params_tree"):
                dpg.add_text("run parameters will appear after Start", wrap=360, tag="ui_opt_current_run_params_advanced")

    def _finalize_build(self):
        dpg.show_viewport()
        self._apply_responsive_layout(force=True)
        self._refresh_xml_control_schema(self.state.xml_file, reset_values=False)
        self._refresh_setup_recipe_list()
        self._sync_ui_from_state()
        self._sync_plot_visibility()

    def build(self):
        """Initialize DearPyGui context and construct all dashboard UI elements."""
        dpg.create_context()
        dpg.create_viewport(title='OPT Control Tuning Dashboard', width=1600, height=900)
        dpg.setup_dearpygui()
        compact_slider_w = 220
        compact_combo_w = 220
        compact_action_btn_w = 170

        self._build_global_theme()
        self._build_texture_registry()
        self._build_dashboard_window(compact_slider_w, compact_combo_w, compact_action_btn_w)
        self._finalize_build()
