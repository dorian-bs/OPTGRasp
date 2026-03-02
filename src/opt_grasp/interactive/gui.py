import dearpygui.dearpygui as dpg
import numpy as np

class UIManager:
    def __init__(self, state, available_xmls):
        self.state = state
        self.available_xmls = available_xmls
        self.tex_tag = "mujoco_render_texture"
        
    def _set_var(self, sender, app_data, user_data):
        with self.state.lock:
            setattr(self.state, user_data, app_data)
        
        # Automatically trigger environment reset if XML file is changed 
        if user_data == "xml_file":
            with self.state.lock:
                self.state.reset_flag = True
            
    def _toggle_mode(self, sender, app_data):
        with self.state.lock:
            self.state.mode = "run" if self.state.mode == "pause" else "pause"
            mode_str = self.state.mode
        dpg.set_item_label(sender, "Pause Sim" if mode_str == "run" else "Resume Sim")

    def _trigger_reset(self):
        with self.state.lock:
            self.state.reset_flag = True

    def _save_controller(self, sender, app_data):
        self.state.save_controller()
        self._refresh_config_list()
        
    def _load_controller(self, sender, app_data):
        if app_data:
            self.state.load_controller(app_data)
            # Update the UI sliders visually
            with self.state.lock:
                dpg.set_value("ui_target_force", self.state.target_force)
                dpg.set_value("ui_controller_type", self.state.controller_type)
                dpg.set_value("ui_pid_kp", self.state.pid_kp)
                dpg.set_value("ui_pid_ki", self.state.pid_ki)
                dpg.set_value("ui_pid_kd", self.state.pid_kd)
                dpg.set_value("ui_mpc_q", self.state.mpc_q)
                dpg.set_value("ui_mpc_r", self.state.mpc_r)
                dpg.set_value("ui_mpc_lf", self.state.mpc_lf)
                dpg.set_value("ui_mpc_ld", self.state.mpc_ld)
                # Horizon may or may not exist in legacy configs so we check bounds gracefully via fallback
                if hasattr(self.state, "mpc_horizon"):
                    dpg.set_value("ui_mpc_horizon", self.state.mpc_horizon)
            
    def _refresh_config_list(self):
        configs = self.state.get_saved_configs()
        if not configs:
            configs = ["default_config"]
        dpg.configure_item("ui_config_combo", items=configs)

    def build(self):
        dpg.create_context()
        dpg.create_viewport(title='OPT Interactive Control Tuner', width=1600, height=900)
        dpg.setup_dearpygui()

        with dpg.theme() as global_theme:
            with dpg.theme_component(dpg.mvAll):
                dpg.add_theme_color(dpg.mvThemeCol_WindowBg, (25, 25, 25, 255))
            with dpg.theme_component(dpg.mvPlot):
                dpg.add_theme_color(dpg.mvPlotCol_PlotBg, (18, 18, 18, 255), category=dpg.mvThemeCat_Plots)
        dpg.bind_theme(global_theme)

        # Setup texture registry for MuJoCo Renderer
        h, w = self.state.render_h, self.state.render_w
        with dpg.texture_registry(show=False):
            # Init with a blank texture array (RGBA)
            dummy_tex = np.zeros(w * h * 4, dtype=np.float32)
            dpg.add_dynamic_texture(width=w, height=h, default_value=dummy_tex, tag=self.tex_tag)

        with dpg.window(label="Tuning Dashboard", width=1600, height=900, no_collapse=True, no_close=True, no_move=True):
            with dpg.group(horizontal=True):
                
                # Left Panel: Controls + Camera Render
                with dpg.child_window(width=420, border=True):
                    
                    # CAMERA PREVIEW
                    dpg.add_text("LIVE SIMULATION PREVIEW")
                    dpg.add_separator()
                    
                    # MuJoCo Render goes here
                    dpg.add_image(self.tex_tag, width=400, height=400)

                    dpg.add_spacer(height=6)
                    dpg.add_text("CAMERA")
                    dpg.add_combo(["auto", "free", "fixed"], default_value="auto", label="Mode",
                                  callback=self._set_var, user_data="camera_mode", width=200)
                    dpg.add_slider_int(label="Fixed Camera ID", default_value=0, min_value=0, max_value=32,
                                       callback=self._set_var, user_data="camera_id", width=250)
                    dpg.add_slider_float(label="Azimuth", default_value=90.0, min_value=-180.0, max_value=180.0,
                                         callback=self._set_var, user_data="camera_azimuth", width=250)
                    dpg.add_slider_float(label="Elevation", default_value=-15.0, min_value=-89.0, max_value=89.0,
                                         callback=self._set_var, user_data="camera_elevation", width=250)
                    dpg.add_slider_float(label="Distance", default_value=0.5, min_value=0.05, max_value=3.0,
                                         callback=self._set_var, user_data="camera_distance", width=250)
                    dpg.add_slider_float(label="LookAt X", default_value=0.0, min_value=-1.0, max_value=1.0,
                                         callback=self._set_var, user_data="camera_lookat_x", width=250)
                    dpg.add_slider_float(label="LookAt Y", default_value=0.0, min_value=-1.0, max_value=1.0,
                                         callback=self._set_var, user_data="camera_lookat_y", width=250)
                    dpg.add_slider_float(label="LookAt Z", default_value=0.05, min_value=-1.0, max_value=1.0,
                                         callback=self._set_var, user_data="camera_lookat_z", width=250)
                    
                    dpg.add_spacer(height=5*2)
                    
                    dpg.add_text("ENVIRONMENT STATE")
                    dpg.add_separator()
                    
                    # XML File Picker from Assets
                    dpg.add_combo(self.available_xmls, default_value=self.state.xml_file, 
                                  label="XML Map", callback=self._set_var, user_data="xml_file", width=250)
                                  
                    with dpg.group(horizontal=True):
                        dpg.add_button(label="Pause Sim", callback=self._toggle_mode)
                        dpg.add_button(label="Reset Env", callback=self._trigger_reset)
                    
                    dpg.add_spacer(height=5*2)
                    dpg.add_separator()
                    
                    # LOAD / SAVE Controller Profiles
                    dpg.add_text("CONTROLLER IO")
                    with dpg.group(horizontal=True):
                        dpg.add_input_text(default_value="default_config", width=150, 
                                           callback=self._set_var, user_data="save_name")
                        dpg.add_button(label="Save", callback=self._save_controller)
                    
                    saved_configs = self.state.get_saved_configs()
                    if not saved_configs: 
                        saved_configs = ["default_config"]
                    dpg.add_combo(saved_configs, default_value=saved_configs[0], label="Load Profile", 
                                  callback=self._load_controller, width=200, tag="ui_config_combo")

                    dpg.add_spacer(height=5*2)
                    dpg.add_separator()
                    dpg.add_text("TUNING OBJECTIVE")
                    dpg.add_slider_float(label="Target Force (N)", default_value=1.5, min_value=0.0, max_value=5.0, 
                                         callback=self._set_var, user_data="target_force", width=250, tag="ui_target_force")
                    
                    dpg.add_spacer(height=5*2)
                    
                    # Controller Switcher
                    dpg.add_text("CONTROLLER CONFIG")
                    dpg.add_separator()
                    dpg.add_combo(["PID", "MPC"], default_value="PID", label="Type", 
                                  callback=self._set_var, user_data="controller_type", width=200, tag="ui_controller_type")

                    dpg.add_spacer(height=5*1)
                    with dpg.collapsing_header(label="PID Gains", default_open=True):
                        dpg.add_slider_float(label="Kp", default_value=0.0005, min_value=0.0, max_value=0.01, 
                                             format="%.5f", callback=self._set_var, user_data="pid_kp", width=250, tag="ui_pid_kp")
                        dpg.add_slider_float(label="Ki", default_value=0.00001, min_value=0.0, max_value=0.001, 
                                             format="%.6f", callback=self._set_var, user_data="pid_ki", width=250, tag="ui_pid_ki")
                        dpg.add_slider_float(label="Kd", default_value=0.00001, min_value=0.0, max_value=0.001, 
                                             format="%.6f", callback=self._set_var, user_data="pid_kd", width=250, tag="ui_pid_kd")
                    
                    with dpg.collapsing_header(label="MPC Params", default_open=True):
                        dpg.add_slider_float(label="Tracking Cost (Q)", default_value=100.0, min_value=1.0, max_value=1000.0, 
                                             format="%.1f", callback=self._set_var, user_data="mpc_q", width=250, tag="ui_mpc_q")
                        dpg.add_slider_float(label="Slew Cost (R)", default_value=1.0, min_value=0.1, max_value=100.0, 
                                             format="%.1f", callback=self._set_var, user_data="mpc_r", width=250, tag="ui_mpc_r")
                        dpg.add_slider_float(label="Observer L_f", default_value=0.3, min_value=0.0, max_value=1.0, 
                                             format="%.2f", callback=self._set_var, user_data="mpc_lf", width=250, tag="ui_mpc_lf")
                        dpg.add_slider_float(label="Observer L_d", default_value=0.2, min_value=0.0, max_value=1.0, 
                                             format="%.2f", callback=self._set_var, user_data="mpc_ld", width=250, tag="ui_mpc_ld")
                        dpg.add_slider_int(label="Horizon (N)", default_value=4, min_value=2, max_value=12,
                                           callback=self._set_var, user_data="mpc_horizon", width=250, tag="ui_mpc_horizon")

                # Right Panel: Live Plots
                with dpg.child_window(border=False):
                    # Row 1
                    with dpg.group(horizontal=True):
                        with dpg.plot(label="Force Tracking", height=400, width=540):
                            dpg.add_plot_legend()
                            dpg.add_plot_axis(dpg.mvXAxis, label="Time (s)", tag="x_axis_f")
                            dpg.add_plot_axis(dpg.mvYAxis, label="Force (N)", tag="y_axis_f")
                            dpg.set_axis_limits("y_axis_f", -0.5, 6.0)
                            dpg.add_line_series([], [], label="Target", parent="y_axis_f", tag="s_target")
                            dpg.add_line_series([], [], label="Measured (Avg/Max)", parent="y_axis_f", tag="s_meas")
                            
                        with dpg.plot(label="Raw Sensors (ADC)", height=400, width=540):
                            dpg.add_plot_legend()
                            dpg.add_plot_axis(dpg.mvXAxis, label="Time (s)", tag="x_axis_a")
                            dpg.add_plot_axis(dpg.mvYAxis, label="Sensor ADC", tag="y_axis_a")
                            dpg.set_axis_limits("y_axis_a", 0, 4500)
                            dpg.add_line_series([], [], label="Left", parent="y_axis_a", tag="s_adc_l")
                            dpg.add_line_series([], [], label="Right", parent="y_axis_a", tag="s_adc_r")

                    dpg.add_spacer(height=5*2)

                    # Row 2
                    with dpg.group(horizontal=True):
                        with dpg.plot(label="Joint Torques", height=400, width=540):
                            dpg.add_plot_legend()
                            dpg.add_plot_axis(dpg.mvXAxis, label="Time (s)", tag="x_axis_t")
                            dpg.add_plot_axis(dpg.mvYAxis, label="Torque (Nm)", tag="y_axis_t")
                            dpg.set_axis_limits("y_axis_t", -1.0, 1.0)
                            dpg.add_line_series([], [], label="Left J1", parent="y_axis_t", tag="s_trq_l")
                            dpg.add_line_series([], [], label="Right J1", parent="y_axis_t", tag="s_trq_r")

                        with dpg.plot(label="Controller Diagnostics", height=400, width=540):
                            dpg.add_plot_legend()
                            dpg.add_plot_axis(dpg.mvXAxis, label="Time (s)", tag="x_axis_diag")
                            dpg.add_plot_axis(dpg.mvYAxis, label="Cmd / Error", tag="y_axis_diag")
                            dpg.set_axis_limits("y_axis_diag", -0.7, 0.7)
                            dpg.add_line_series([], [], label="Error", parent="y_axis_diag", tag="s_err")
                            dpg.add_line_series([], [], label="Total Output", parent="y_axis_diag", tag="s_tot")
                            dpg.add_line_series([], [], label="P / dU", parent="y_axis_diag", tag="s_p")
                            dpg.add_line_series([], [], label="I / d_est", parent="y_axis_diag", tag="s_i")
                            dpg.add_line_series([], [], label="D Component", parent="y_axis_diag", tag="s_d")

        dpg.show_viewport()

    def run(self):
        while dpg.is_dearpygui_running():
            try:
                t_arr = None
                with self.state.lock:
                    t_arr = list(self.state.plot_data["time"])
                    
                    # 1. Update Video Stream safely
                    if self.state.frame_ready and self.state.frame_buffer is not None:
                        dpg.set_value(self.tex_tag, self.state.frame_buffer)
                        self.state.frame_ready = False
                        
                    # 2. Capture snapshot of plot states for this UI loop 
                    if len(t_arr) >= 2:
                        forces = {"tgt": list(self.state.plot_data["target_force"]), "meas": list(self.state.plot_data["meas_force"])}
                        adcs = {"l": list(self.state.plot_data["adc_left"]), "r": list(self.state.plot_data["adc_right"])}
                        trqs = {"l": list(self.state.plot_data["trq_left"]), "r": list(self.state.plot_data["trq_right"])}
                        diag = {
                            "err": list(self.state.plot_data["ctrl_error"]), "tot": list(self.state.plot_data["ctrl_total"]),
                            "p": list(self.state.plot_data["ctrl_p"]), "i": list(self.state.plot_data["ctrl_i"]), "d": list(self.state.plot_data["ctrl_d"])
                        }
                
                # Apply UI graph node updates fully outside of the state lock so DPG engine unblocks quickly
                if t_arr and len(t_arr) >= 2:
                    last_t = t_arr[-1]
                    x_min, x_max = max(0, last_t - 6.0), last_t + 0.5
                    
                    dpg.set_axis_limits("x_axis_f", x_min, x_max)
                    dpg.set_value("s_target", [t_arr, forces["tgt"]])
                    dpg.set_value("s_meas", [t_arr, forces["meas"]])
                    
                    dpg.set_axis_limits("x_axis_a", x_min, x_max)
                    dpg.set_value("s_adc_l", [t_arr, adcs["l"]])
                    dpg.set_value("s_adc_r", [t_arr, adcs["r"]])
                    
                    dpg.set_axis_limits("x_axis_t", x_min, x_max)
                    dpg.set_value("s_trq_l", [t_arr, trqs["l"]])
                    dpg.set_value("s_trq_r", [t_arr, trqs["r"]])
                    
                    # Update dynamic legend based on what controller is active
                    with self.state.lock:
                        curr_type = self.state.controller_type
                        
                    if curr_type == "PID":
                        dpg.set_item_label("s_p", "P Component")
                        dpg.set_item_label("s_i", "I Component")
                        dpg.set_item_label("s_d", "D Component")
                    elif curr_type == "MPC":
                        dpg.set_item_label("s_p", "dU (Optimal Slew)")
                        dpg.set_item_label("s_i", "d_est (Observer Force Offset)")
                        dpg.set_item_label("s_d", "Tracking Error vs Estimator")
                    
                    dpg.set_axis_limits("x_axis_diag", x_min, x_max)
                    dpg.set_value("s_err", [t_arr, diag["err"]])
                    dpg.set_value("s_tot", [t_arr, diag["tot"]])
                    dpg.set_value("s_p", [t_arr, diag["p"]])
                    dpg.set_value("s_i", [t_arr, diag["i"]])
                    dpg.set_value("s_d", [t_arr, diag["d"]])

                dpg.render_dearpygui_frame()
            except Exception as e:
                # Silently catch update issues to prevent rendering crashes
                print("GUI Thread non-fatal Exception:", e)
                
        dpg.destroy_context()
