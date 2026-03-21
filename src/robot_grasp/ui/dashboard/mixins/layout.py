import dearpygui.dearpygui as dpg
import numpy as np

from robot_grasp.config.scenarios import list_scenario_labels, scenario_id_to_label
import robot_grasp.ui.runtime.shared.defaults as ui_defaults


class UILayoutMixin:
    _PLOT_AXIS_CONTROL_SPECS = (
        ("force", "Force Axis"),
        ("adc", "ADC Axis"),
        ("torque", "Torque Axis"),
        ("diag", "Diag Axis"),
    )

    def _build_plot_axis_controls(self, axis_key):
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

    def _get_viewport_height(self):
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
                except Exception:
                    continue
        return 900

    def _get_viewport_width(self):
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
                except Exception:
                    continue
        return 1600

    def _apply_responsive_layout(self, force=False):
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
            except Exception:
                pass

        camera_panel_w = left_inner_w
        if dpg.does_item_exist(self.camera_panel_tag):
            try:
                rect_w, _ = dpg.get_item_rect_size(self.camera_panel_tag)
                if rect_w > 64:
                    camera_panel_w = int(rect_w)
            except Exception:
                pass

        image_cap = self.camera_image_size_regular
        image_available_w = max(240, camera_panel_w - (2 * camera_pad))
        image_s = int(np.clip(image_available_w, 240, max(image_cap, image_available_w)))
        panel_target_h = image_s + 88
        panel_h = int(np.clip(panel_target_h, 320, max(340, int(vh * 0.62))))
        helper_wrap = max(220, image_s)
        button_w = max(120, int((camera_panel_w - (2 * camera_pad) - button_gap) / 2))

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
            except Exception:
                pass

        plot_w = max(280, int(right_w / 2))
        plot_h = max(220, int(right_h / 2))

        sig = (vw, vh, left_w, left_inner_w, camera_panel_w, right_w, right_h, plot_w, plot_h, panel_h, image_s, button_w, camera_pad)
        if (not force) and (sig == self._responsive_layout_sig):
            return

        if dpg.does_item_exist(self.dashboard_window_tag):
            dpg.configure_item(self.dashboard_window_tag, width=vw, height=vh)
        if dpg.does_item_exist(self.left_panel_tag):
            dpg.configure_item(self.left_panel_tag, width=left_w)
        if dpg.does_item_exist(self.camera_panel_tag):
            dpg.configure_item(self.camera_panel_tag, height=panel_h)
        if dpg.does_item_exist(self.camera_image_tag):
            dpg.configure_item(self.camera_image_tag, width=image_s, height=image_s)
        if dpg.does_item_exist("ui_camera_help"):
            dpg.configure_item("ui_camera_help", wrap=helper_wrap)
        if dpg.does_item_exist("ui_btn_pause"):
            dpg.configure_item("ui_btn_pause", width=button_w)
        if dpg.does_item_exist("ui_btn_reset_env"):
            dpg.configure_item("ui_btn_reset_env", width=button_w)

        for plot_tag in ("plot_force_tracking", "plot_adc", "plot_torque", "plot_diag", "plot_force_location"):
            if dpg.does_item_exist(plot_tag):
                dpg.configure_item(plot_tag, width=plot_w, height=plot_h)

        self._responsive_layout_sig = sig

    def _build_global_theme(self):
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

    def _build_texture_registry(self):
        h, w = self.state.render_h, self.state.render_w
        with dpg.texture_registry(show=False):
            dummy_tex = np.zeros(w * h * 4, dtype=np.float32)
            dpg.add_dynamic_texture(width=w, height=h, default_value=dummy_tex, tag=self.tex_tag)

    def _build_dashboard_window(self, compact_slider_w, compact_combo_w, compact_action_btn_w):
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

                    with dpg.child_window(height=-1, autosize_x=True, border=False, horizontal_scrollbar=False, tag="ui_controls_scroll"):
                        self._refresh_xml_control_schema(self.state.xml_file, reset_values=False)

                        with dpg.tab_bar(tag="ui_sim_config_tab_bar"):
                            with dpg.tab(label="Simumlation", tag="ui_sim_config_tab"):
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

                                with dpg.collapsing_header(label="Setup", default_open=False, tag="ui_env_setup_sim_section"):
                                    saved_setup_recipes = self.state.get_saved_setup_recipes()
                                    default_setup_recipe = self.state.get_last_used_setup_recipe()
                                    if default_setup_recipe not in saved_setup_recipes and saved_setup_recipes:
                                        default_setup_recipe = saved_setup_recipes[0]
                                    if default_setup_recipe:
                                        self.state.active_setup_recipe = default_setup_recipe
                                    recipe_items = saved_setup_recipes if saved_setup_recipes else [""]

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
                                    dpg.add_button(label="Reset Gravity", callback=self._reset_gravity_scale, width=compact_action_btn_w)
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
                                    dpg.add_checkbox(
                                        label="Show Previous Run on Plots",
                                        default_value=bool(getattr(self, "show_previous_run_overlay", False)),
                                        callback=self._toggle_previous_run_overlay,
                                        tag="ui_plot_prev_run_overlay",
                                    )
                                    dpg.add_checkbox(
                                        label="Fix Previous Run Manually",
                                        default_value=bool(getattr(self, "pin_previous_run_mode", False)),
                                        callback=self._toggle_pin_previous_run_mode,
                                        tag="ui_pin_previous_run_mode",
                                    )
                                    dpg.add_button(
                                        label="Set Current Run As Prev.",
                                        callback=self._pin_current_run_as_previous,
                                        width=compact_action_btn_w,
                                        show=bool(getattr(self, "pin_previous_run_mode", False)),
                                        tag=self.pin_previous_run_button_tag,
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

                                with dpg.collapsing_header(label="Plots", default_open=False, tag="ui_env_plotted_curves_section"):
                                    curve_sections = [
                                        ("Force Tracking", "ui_curve_section_force", "show_force_plot", "force"),
                                        ("Raw Sensors", "ui_curve_section_adc", "show_adc_plot", "adc"),
                                        ("Joint Torques", "ui_curve_section_torque", "show_torque_plot", "torque"),
                                        ("Controller Diagnostics", "ui_curve_section_diag", "show_diag_plot", "diag"),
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
                                    dpg.add_separator()
                                    dpg.add_text("Plot Slots", color=(180, 180, 180, 255))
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

                        with dpg.tab_bar(tag="ui_controller_tab_bar"):
                            with dpg.tab(label="Controller", tag="ui_controller_tab"):
                                with dpg.collapsing_header(label="Configuration", default_open=False):
                                    dpg.add_combo(list(ui_defaults.CONTROL_MODE_ITEMS), default_value=self.state.control_mode, label="Control Mode",
                                                  callback=self._set_var, user_data="control_mode", width=compact_combo_w, tag="ui_control_mode")
                                    dpg.add_combo(list(ui_defaults.FORCE_COMMAND_MODE_ITEMS), default_value=str(getattr(self.state, "force_command_mode", ui_defaults.DEFAULT_FORCE_COMMAND_MODE) or ui_defaults.DEFAULT_FORCE_COMMAND_MODE), label="Force Command",
                                                  callback=self._set_var, user_data="force_command_mode", width=compact_combo_w, tag="ui_force_command_mode")
                                    dpg.add_combo(list(ui_defaults.CONTROLLER_TYPE_ITEMS), default_value=self.state.controller_type, label="Controller Type",
                                                  callback=self._set_var, user_data="controller_type", width=compact_combo_w, tag="ui_controller_type")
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
                                    with dpg.tree_node(label="Controller Input Filter", default_open=False, tag="ui_controller_input_filter_group"):
                                        dpg.add_checkbox(
                                            label="Enable",
                                            default_value=bool(getattr(self.state, "controller_input_filter_enabled", ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_ENABLED)),
                                            callback=self._set_var,
                                            user_data="controller_input_filter_enabled",
                                            tag="ui_controller_input_filter_enabled",
                                        )
                                        dpg.add_slider_float(
                                            label="LPF (1.0 = no filter)",
                                            default_value=float(getattr(self.state, "controller_input_filter_alpha", ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_ALPHA)),
                                            min_value=float(ui_defaults.CONTROLLER_INPUT_FILTER_ALPHA_MIN),
                                            max_value=float(ui_defaults.CONTROLLER_INPUT_FILTER_ALPHA_MAX),
                                            format="%.3f",
                                            callback=self._set_var,
                                            user_data="controller_input_filter_alpha",
                                            width=compact_slider_w,
                                            tag="ui_controller_input_filter_alpha",
                                        )
                                    dpg.add_button(
                                        label="Reset",
                                        callback=self._reset_controller_configuration_defaults,
                                        width=compact_action_btn_w,
                                    )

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

                        with dpg.collapsing_header(label="Advanced", default_open=False):
                            with dpg.tree_node(label="Sensor Sign", default_open=False):
                                dpg.add_combo(list(ui_defaults.SENSOR_SIGN_MODE_ITEMS), default_value=str(getattr(self.state, "sensor_sign_mode", ui_defaults.DEFAULT_SENSOR_SIGN_MODE_FALLBACK) or ui_defaults.DEFAULT_SENSOR_SIGN_MODE_FALLBACK), label="Mode",
                                              callback=self._set_var, user_data="sensor_sign_mode", width=compact_combo_w, tag="ui_sensor_sign_mode")

                            with dpg.tree_node(label="Topology Model", default_open=False):
                                with dpg.tree_node(label="Joint Distribution", default_open=False):
                                    dpg.add_slider_float(label="Proximal Weight", default_value=float(getattr(self.state, "topology_prox_weight", ui_defaults.DEFAULT_TOPOLOGY_PROX_WEIGHT)), min_value=0.0, max_value=1.0,
                                                         format="%.2f", callback=self._set_var, user_data="topology_prox_weight", width=compact_slider_w, tag="ui_topology_prox")
                                    dpg.add_slider_float(label="Distal Weight", default_value=float(getattr(self.state, "topology_dist_weight", ui_defaults.DEFAULT_TOPOLOGY_DIST_WEIGHT)), min_value=0.0, max_value=1.0,
                                                         format="%.2f", callback=self._set_var, user_data="topology_dist_weight", width=compact_slider_w, tag="ui_topology_dist")

                                with dpg.tree_node(label="Finger Coupling", default_open=False):
                                    dpg.add_slider_float(label="Balance Gain", default_value=float(getattr(self.state, "topology_balance_gain", ui_defaults.DEFAULT_TOPOLOGY_BALANCE_GAIN)), min_value=0.0, max_value=1.0,
                                                         format="%.2f", callback=self._set_var, user_data="topology_balance_gain", width=compact_slider_w, tag="ui_topology_bal")
                                    dpg.add_slider_float(label="Cross Coupling", default_value=float(getattr(self.state, "topology_cross_coupling", ui_defaults.DEFAULT_TOPOLOGY_CROSS_COUPLING)), min_value=0.0, max_value=1.0,
                                                         format="%.2f", callback=self._set_var, user_data="topology_cross_coupling", width=compact_slider_w, tag="ui_topology_cross")

                            with dpg.tree_node(label="Visualization", default_open=False):
                                with dpg.tree_node(label="Camera", default_open=False):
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

                                with dpg.tree_node(label="Plot View", default_open=False):
                                    dpg.add_slider_float(label="Time Window (s)", default_value=self.state.plot_time_window, tag="ui_plot_time_window",
                                                         min_value=1.0, max_value=30.0,
                                                         callback=self._set_var, user_data="plot_time_window", width=compact_slider_w)
                                    dpg.add_slider_float(label="Auto Y Padding", default_value=float(getattr(self.state, "plot_auto_pad_ratio", ui_defaults.DEFAULT_PLOT_AUTO_PAD_RATIO)), tag="ui_plot_auto_pad_ratio",
                                                         min_value=ui_defaults.PLOT_AUTO_PAD_RATIO_MIN, max_value=ui_defaults.PLOT_AUTO_PAD_RATIO_MAX,
                                                         format="%.2f",
                                                         callback=self._set_var, user_data="plot_auto_pad_ratio", width=compact_slider_w)
                                    for axis_key, axis_label in self._PLOT_AXIS_CONTROL_SPECS:
                                        with dpg.tree_node(label=axis_label, default_open=False):
                                            self._build_plot_axis_controls(axis_key)

                            with dpg.tree_node(label="Debug", default_open=False):
                                dpg.add_text("mode: -", tag="ui_dbg_mode")
                                dpg.add_text("controller: -", tag="ui_dbg_ctrl")
                                dpg.add_text("mpc N/Q/R state-active-solver: -", tag="ui_dbg_mpc")
                                dpg.add_text("mpc Lf/Ld state-active: -", tag="ui_dbg_mpc_observer")
                                dpg.add_text("scenario: -", tag="ui_dbg_scenario")
                                dpg.add_text("target/filtered/rawAgg/rawPeak: -", tag="ui_dbg_force")
                                dpg.add_text("tactile channels/force: -", tag="ui_dbg_force_lr")
                                dpg.add_text("force location: -", tag="ui_dbg_force_loc")
                                dpg.add_text("grip cmd: -", tag="ui_dbg_cmd")
                                dpg.add_text("position target: -", tag="ui_dbg_pos")
                                dpg.add_text("active torque channels: -", tag="ui_dbg_channels")
                                dpg.add_text("detected profile: -", tag="ui_dbg_profile")
                                dpg.add_text("camera profile: -", tag="ui_dbg_camera")
                                dpg.add_text("control plugin: -", tag="ui_dbg_plugin")
                                dpg.add_text("joint offsets", color=(220, 220, 220, 255))
                                dpg.add_text("-", tag="ui_dbg_offsets")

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

                    with dpg.plot(label="Force Location (Capped Surface Projection)", height=400, width=540, tag="plot_force_location", show=bool(getattr(self.state, "show_force_location_plot", ui_defaults.DEFAULT_SHOW_FORCE_LOCATION_PLOT))):
                        dpg.add_plot_legend(tag="legend_force_location", show=bool(getattr(self.state, "plot_show_legends", True)))
                        dpg.add_plot_axis(dpg.mvXAxis, label="Arc Length s (m)", tag="x_axis_force_loc")
                        dpg.add_plot_axis(dpg.mvYAxis, label="Unwrapped Axial u (m)", tag="y_axis_force_loc")
                        dpg.set_axis_limits("x_axis_force_loc", -0.02, 0.02)
                        dpg.set_axis_limits("y_axis_force_loc", -0.02, 0.02)
                        dpg.add_line_series([], [], label="Unwrapped Capped Surface", parent="y_axis_force_loc", tag="s_force_loc_geom")
                        dpg.add_line_series([], [], label="Estimator Path", parent="y_axis_force_loc", tag="s_force_loc_est_path")
                        dpg.add_line_series([], [], label="Ideal Path", parent="y_axis_force_loc", tag="s_force_loc_ideal_path")
                        dpg.add_scatter_series([], [], label="Estimator (latest)", parent="y_axis_force_loc", tag="s_force_loc_est_latest")
                        dpg.add_scatter_series([], [], label="Ideal (latest)", parent="y_axis_force_loc", tag="s_force_loc_ideal_latest")

    def _finalize_build(self):
        dpg.show_viewport()
        self._apply_responsive_layout(force=True)
        self._refresh_xml_control_schema(self.state.xml_file, reset_values=False)
        self._refresh_setup_recipe_list()
        self._sync_ui_from_state()
        self._sync_plot_visibility()

    def build(self):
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
