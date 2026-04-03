import logging

import numpy as np
import dearpygui.dearpygui as dpg
import robot_grasp.ui.runtime.shared.defaults as ui_defaults
from robot_grasp.ui.dashboard.helpers.mapping import (
    categorical_label,
    numeric_label,
)
from robot_grasp.ui.dashboard.helpers.normalization import normalize_plot_slot_assignments


logger = logging.getLogger(__name__)


class UIPlottingMixin:
    _PLOT_TAG_BY_KEY = {
        "force": "plot_force_tracking",
        "adc": "plot_adc",
        "torque": "plot_torque",
        "diag": "plot_diag",
        "force_location": "plot_force_location",
        "optimization": "plot_optimization",
        "optimization_evolution": "plot_optimization_evolution",
    }

    _PLOT_CURVE_SPECS = {
        "force": [
            ("s_target", "Target"),
            ("s_force_filt", "Controller Input (Filtered Aggregate)"),
            ("s_force_raw_agg", "Tip Aggregate (Raw)"),
            ("s_force_raw_peak", "Tip Peak (Raw Max)"),
            ("s_force_ideal", "Ideal Aggregate (Raw MuJoCo)"),
        ],
        "adc": [],
        "torque": [],
        "diag": [
            ("s_err", "Error"),
            ("s_tot", "Total Output"),
            ("s_p", "P / dU"),
            ("s_i", "I / d_est"),
            ("s_d", "D Component"),
        ],
        "optimization": [
            ("s_opt_best", "Best Fitness"),
            ("s_opt_avg", "Mean Fitness"),
        ],
    }

    _PLOT_SECTION_VISIBILITY = (
        ("ui_curve_section_force", "show_force_plot"),
        ("ui_curve_section_adc", "show_adc_plot"),
        ("ui_curve_section_torque", "show_torque_plot"),
        ("ui_curve_section_diag", "show_diag_plot"),
        ("ui_curve_section_optimization", "show_optimization_plot"),
        ("ui_curve_section_optimization_evolution", "show_optimization_evolution_plot"),
    )

    _ADC_DYNAMIC_GROUP_TAG = "ui_curve_group_adc_dynamic"
    _TORQUE_DYNAMIC_GROUP_TAG = "ui_curve_group_torque_dynamic"
    _OPT_EVO_DYNAMIC_GROUP_TAG = "ui_curve_group_opt_evo_dynamic"

    @classmethod
    def _plot_selection_items(cls):
        return list(cls._PLOT_TAG_BY_KEY.keys())

    def _normalized_plot_slot_assignments(self):
        with self.state.lock:
            raw = dict(getattr(self.state, "plot_slot_assignments", {}) or {})

        return normalize_plot_slot_assignments(
            raw,
            default_assignments=ui_defaults.DEFAULT_PLOT_SLOT_ASSIGNMENTS,
            slot_keys=ui_defaults.PLOT_SLOT_KEYS,
            valid_plot_keys=self._plot_selection_items(),
        )

    def _sync_plot_slot_selectors(self):
        assignments = self._normalized_plot_slot_assignments()
        selector_tags = dict(getattr(self, "plot_slot_selector_tags", {}) or {})
        for slot_key in ui_defaults.PLOT_SLOT_KEYS:
            combo_tag = selector_tags.get(slot_key)
            if combo_tag and dpg.does_item_exist(combo_tag):
                dpg.set_value(combo_tag, assignments.get(slot_key, "force"))

    def _set_plot_slot_assignment(self, sender, app_data, user_data=None):
        slot_key = str(user_data or "").strip()
        selected = str(app_data or "").strip()
        if slot_key not in ui_defaults.PLOT_SLOT_KEYS:
            return
        if selected not in self._plot_selection_items():
            return

        with self.state.lock:
            assignments = dict(getattr(self.state, "plot_slot_assignments", {}) or {})
            assignments = {
                slot: str(assignments.get(slot, ui_defaults.DEFAULT_PLOT_SLOT_ASSIGNMENTS.get(slot, "force")))
                for slot in ui_defaults.PLOT_SLOT_KEYS
            }
            current = assignments.get(slot_key)
            if current == selected:
                return
            swap_slot = None
            for other_slot, plot_key in assignments.items():
                if other_slot == slot_key:
                    continue
                if str(plot_key) == selected:
                    swap_slot = other_slot
                    break

            assignments[slot_key] = selected
            if swap_slot is not None:
                assignments[swap_slot] = current
            self.state.plot_slot_assignments = assignments

        self.state.save_plot_preferences()
        self._sync_plot_slot_selectors()
        self._sync_plot_visibility()

    def _sync_plot_slot_layout(self):
        slot_containers = list(getattr(self, "plot_slot_container_tags", []) or [])
        if not slot_containers:
            return
        assignments = self._normalized_plot_slot_assignments()
        for idx, slot_key in enumerate(ui_defaults.PLOT_SLOT_KEYS):
            if idx >= len(slot_containers):
                continue
            parent_tag = slot_containers[idx]
            if not dpg.does_item_exist(parent_tag):
                continue
            plot_key = assignments.get(slot_key)
            plot_tag = self._PLOT_TAG_BY_KEY.get(plot_key)
            if not plot_tag or (not dpg.does_item_exist(plot_tag)):
                continue
            try:
                current_parent = dpg.get_item_parent(plot_tag)
            except Exception:
                logger.debug("plot_get_item_parent_failed", extra={"plot_tag": str(plot_tag), "slot": str(slot_key)})
                current_parent = None
            if current_parent != parent_tag:
                dpg.move_item(plot_tag, parent=parent_tag)

        with self.state.lock:
            self.state.plot_slot_assignments = assignments

    def _static_curves_for_plot(self, plot_key):
        return list(self._PLOT_CURVE_SPECS.get(str(plot_key), []))

    def _curve_checkbox_tag(self, series_tag):
        return f"ui_curve_vis_{self._safe_tag(series_tag)}"

    def _curve_default_visible(self, series_tag, fallback=True):
        with self.state.lock:
            vis_map = dict(getattr(self.state, "plot_curve_visibility", {}) or {})
        return bool(vis_map.get(str(series_tag), bool(fallback)))

    def _remember_curve_label(self, series_tag, fallback_label=""):
        if not isinstance(series_tag, str) or not series_tag:
            return
        current = ""
        if dpg.does_item_exist(series_tag):
            try:
                current = str(dpg.get_item_label(series_tag) or "")
            except Exception:
                current = ""
        if current:
            self.plot_curve_labels[series_tag] = current
            return
        if series_tag in self.plot_curve_labels:
            return
        if fallback_label:
            self.plot_curve_labels[series_tag] = str(fallback_label)

    def _curve_label_for_tag(self, series_tag):
        if series_tag in self.plot_curve_labels:
            return str(self.plot_curve_labels[series_tag])

        for curves in self._PLOT_CURVE_SPECS.values():
            for tag, label in curves:
                if tag == series_tag:
                    return str(label)

        if dpg.does_item_exist(series_tag):
            try:
                current = str(dpg.get_item_label(series_tag) or "")
            except Exception:
                current = ""
            if current:
                return current
        return str(series_tag)

    def _set_curve_visibility_state(self, series_tag, visible, persist=False):
        with self.state.lock:
            vis_map = dict(getattr(self.state, "plot_curve_visibility", {}) or {})
            vis_map[str(series_tag)] = bool(visible)
            self.state.plot_curve_visibility = vis_map

        torque_channel = self._torque_channel_for_series_tag(series_tag)
        if torque_channel:
            self.torque_channel_visibility[torque_channel] = bool(visible)
            chk_tag = self.dynamic_torque_checks.get(torque_channel)
            if chk_tag and dpg.does_item_exist(chk_tag):
                dpg.set_value(chk_tag, bool(visible))

        if persist:
            self.state.save_plot_preferences()

    @staticmethod
    def _series_is_shown(series_tag, fallback=True):
        if not dpg.does_item_exist(series_tag):
            return bool(fallback)
        try:
            cfg = dict(dpg.get_item_configuration(series_tag) or {})
        except Exception:
            return bool(fallback)
        return bool(cfg.get("show", bool(fallback)))

    def _sync_curve_visibility_from_plot_items(self):
        static_tags = []
        for curves in self._PLOT_CURVE_SPECS.values():
            static_tags.extend([tag for tag, _ in curves])

        tracked_series_tags = [
            *static_tags,
            *list(self.dynamic_adc_tags.values()),
            *list(getattr(self, "dynamic_adc_noisy_tags", {}).values()),
            *list(self.dynamic_torque_tags.values()),
            *list(getattr(self, "dynamic_opt_numeric_tags", {}).values()),
            *list(getattr(self, "dynamic_opt_categorical_tags", {}).values()),
        ]

        for series_tag in tracked_series_tags:
            if not dpg.does_item_exist(series_tag):
                continue
            visible = self._series_is_shown(series_tag, fallback=self._curve_default_visible(series_tag, fallback=True))
            self._set_curve_visibility_state(series_tag, visible, persist=False)

            chk_tag = self._curve_checkbox_tag(series_tag)
            if dpg.does_item_exist(chk_tag):
                dpg.set_value(chk_tag, bool(visible))

    def _torque_channel_for_series_tag(self, series_tag):
        for channel, tag in self.dynamic_torque_tags.items():
            if tag == str(series_tag):
                return channel
        return None

    def _apply_curve_visibility_to_series(self, series_tag):
        if not dpg.does_item_exist(series_tag):
            return

        self._remember_curve_label(series_tag)
        visible = self._curve_default_visible(series_tag, fallback=True)
        label = self._curve_label_for_tag(series_tag)

        dpg.configure_item(series_tag, show=bool(visible))
        dpg.set_item_label(series_tag, label if visible else "")

        chk_tag = self._curve_checkbox_tag(series_tag)
        if dpg.does_item_exist(chk_tag):
            dpg.set_value(chk_tag, bool(visible))

    def _sync_plot_curve_visibility(self):
        static_tags = []
        for curves in self._PLOT_CURVE_SPECS.values():
            static_tags.extend([tag for tag, _ in curves])

        for series_tag in static_tags:
            self._apply_curve_visibility_to_series(series_tag)

        for series_tag in list(self.dynamic_adc_tags.values()):
            self._apply_curve_visibility_to_series(series_tag)

        for series_tag in list(getattr(self, "dynamic_adc_noisy_tags", {}).values()):
            self._apply_curve_visibility_to_series(series_tag)

        for series_tag in list(self.dynamic_torque_tags.values()):
            self._apply_curve_visibility_to_series(series_tag)

        for series_tag in list(getattr(self, "dynamic_opt_numeric_tags", {}).values()):
            self._apply_curve_visibility_to_series(series_tag)

        for series_tag in list(getattr(self, "dynamic_opt_categorical_tags", {}).values()):
            self._apply_curve_visibility_to_series(series_tag)

    def _sync_dynamic_optimization_evolution_curve_controls(self, series_tags):
        parent_tag = self._OPT_EVO_DYNAMIC_GROUP_TAG
        if not dpg.does_item_exist(parent_tag):
            return

        active = set(str(tag) for tag in list(series_tags or []) if str(tag))
        for series_tag in list(getattr(self, "dynamic_opt_evolution_curve_checks", {}).keys()):
            if series_tag in active:
                continue
            chk_tag = self.dynamic_opt_evolution_curve_checks.pop(series_tag)
            if dpg.does_item_exist(chk_tag):
                dpg.delete_item(chk_tag)

        for series_tag in sorted(active):
            label = self._curve_label_for_tag(series_tag)
            chk_tag = self.dynamic_opt_evolution_curve_checks.get(series_tag)
            if chk_tag is None or (not dpg.does_item_exist(chk_tag)):
                chk_tag = self._curve_checkbox_tag(series_tag)
                self.dynamic_opt_evolution_curve_checks[series_tag] = chk_tag
                dpg.add_checkbox(
                    label=label,
                    default_value=self._curve_default_visible(series_tag, fallback=True),
                    callback=self._toggle_plot_curve_visibility,
                    user_data=series_tag,
                    parent=parent_tag,
                    tag=chk_tag,
                )
            else:
                dpg.configure_item(chk_tag, label=label)
                dpg.set_value(chk_tag, self._curve_default_visible(series_tag, fallback=True))

    def _toggle_plot_curve_visibility(self, sender, app_data, user_data):
        series_tag = str(user_data or "").strip()
        if not series_tag:
            return
        visible = bool(app_data)
        self._set_curve_visibility_state(series_tag, visible, persist=True)
        self._apply_curve_visibility_to_series(series_tag)

        # Keep ADC ideal/noisy channel pairs toggled together for quick comparison.
        for channel, ideal_tag in list(self.dynamic_adc_tags.items()):
            if str(ideal_tag) != series_tag:
                continue
            noisy_tag = getattr(self, "dynamic_adc_noisy_tags", {}).get(channel)
            if noisy_tag:
                self._set_curve_visibility_state(noisy_tag, visible, persist=True)
                self._apply_curve_visibility_to_series(noisy_tag)
            break

    def _sync_plotted_curve_section_visibility(self):
        assignments = self._normalized_plot_slot_assignments()
        active_plot_keys = set(assignments.values())
        key_by_state_attr = {
            "show_force_plot": "force",
            "show_adc_plot": "adc",
            "show_torque_plot": "torque",
            "show_diag_plot": "diag",
            "show_optimization_plot": "optimization",
            "show_optimization_evolution_plot": "optimization_evolution",
        }
        for section_tag, state_attr in self._PLOT_SECTION_VISIBILITY:
            visible = key_by_state_attr.get(state_attr) in active_plot_keys
            if dpg.does_item_exist(section_tag):
                dpg.configure_item(section_tag, show=visible)

    def _sync_dynamic_adc_curve_controls(self, channel_names):
        parent_tag = self._ADC_DYNAMIC_GROUP_TAG
        if not dpg.does_item_exist(parent_tag):
            return

        active = set(channel_names)
        for channel in list(self.dynamic_adc_curve_checks.keys()):
            if channel in active:
                continue
            chk_tag = self.dynamic_adc_curve_checks.pop(channel)
            if dpg.does_item_exist(chk_tag):
                dpg.delete_item(chk_tag)

        for channel in channel_names:
            series_tag = self.dynamic_adc_tags.get(channel)
            if not series_tag:
                continue
            self._remember_curve_label(series_tag, fallback_label=channel)

            noisy_tag = getattr(self, "dynamic_adc_noisy_tags", {}).get(channel)
            if noisy_tag:
                self._remember_curve_label(noisy_tag, fallback_label=f"{channel} (noisy)")

            chk_tag = self.dynamic_adc_curve_checks.get(channel)
            if chk_tag is None or (not dpg.does_item_exist(chk_tag)):
                chk_tag = self._curve_checkbox_tag(series_tag)
                self.dynamic_adc_curve_checks[channel] = chk_tag
                dpg.add_checkbox(
                    label=channel,
                    default_value=self._curve_default_visible(series_tag, fallback=True),
                    callback=self._toggle_plot_curve_visibility,
                    user_data=series_tag,
                    parent=parent_tag,
                    tag=chk_tag,
                )
            else:
                dpg.set_value(chk_tag, self._curve_default_visible(series_tag, fallback=True))

    def _sync_dynamic_torque_curve_controls(self, channel_names):
        parent_tag = self._TORQUE_DYNAMIC_GROUP_TAG
        if not dpg.does_item_exist(parent_tag):
            return

        active = set(channel_names)
        for channel in list(self.dynamic_torque_curve_checks.keys()):
            if channel in active:
                continue
            chk_tag = self.dynamic_torque_curve_checks.pop(channel)
            if dpg.does_item_exist(chk_tag):
                dpg.delete_item(chk_tag)

        for channel in channel_names:
            series_tag = self.dynamic_torque_tags.get(channel)
            if not series_tag:
                continue
            self._remember_curve_label(series_tag, fallback_label=channel)

            chk_tag = self.dynamic_torque_curve_checks.get(channel)
            if chk_tag is None or (not dpg.does_item_exist(chk_tag)):
                chk_tag = self._curve_checkbox_tag(series_tag)
                self.dynamic_torque_curve_checks[channel] = chk_tag
                dpg.add_checkbox(
                    label=channel,
                    default_value=self._curve_default_visible(series_tag, fallback=True),
                    callback=self._toggle_plot_curve_visibility,
                    user_data=series_tag,
                    parent=parent_tag,
                    tag=chk_tag,
                )
            else:
                dpg.set_value(chk_tag, self._curve_default_visible(series_tag, fallback=True))

    def _active_tactile_sensor_families(self):
        with self.state.lock:
            overrides = dict(getattr(self.state, "sensor_model_overrides", {}) or {})

        families = set()
        for sensor_name, cfg in overrides.items():
            if (not isinstance(sensor_name, str)) or (not isinstance(cfg, dict)):
                continue
            if not self._is_tactile_tip_sensor_name(sensor_name):
                continue
            model_name = str(cfg.get("model", "ideal") or "ideal")
            families.add(self._sensor_model_family(model_name))
        return families

    def _sensor_measurement_labels(self):
        families = self._active_tactile_sensor_families()
        if not families:
            return "Raw Sensors", "Sensor Reading (a.u.)", "Prev Mean Reading"

        if families.issubset({"IDEAL", "P1"}):
            return "Raw Sensors (Force Proxy)", "Sensor Reading (N)", "Prev Mean Reading"
        if families == {"N1"}:
            return "Raw Sensors (Voltage)", "Sensor Voltage (V)", "Prev Mean Voltage"
        if families == {"A2"}:
            return "Raw Sensors (Signal)", "Sensor Signal (a.u.)", "Prev Mean Signal"
        return "Raw Sensors (Mixed Units)", "Sensor Reading (mixed units)", "Prev Mean Reading"

    def _sync_sensor_measurement_axis_labels(self):
        plot_label, axis_label, prev_label = self._sensor_measurement_labels()
        if dpg.does_item_exist("plot_adc"):
            dpg.set_item_label("plot_adc", plot_label)
        if dpg.does_item_exist("y_axis_a"):
            dpg.set_item_label("y_axis_a", axis_label)
        if dpg.does_item_exist("s_prev_adc_mean"):
            dpg.set_item_label("s_prev_adc_mean", prev_label)

    def _ensure_dynamic_torque_series(self, channel_names):
        for channel in channel_names:
            if channel in self.dynamic_torque_tags:
                continue
            tag = f"s_trq_dyn_{self._safe_tag(channel)}"
            if not dpg.does_item_exist(tag):
                dpg.add_line_series([], [], label=channel, parent="y_axis_t", tag=tag)
            self.dynamic_torque_tags[channel] = tag
            self.torque_channel_visibility.setdefault(channel, self._curve_default_visible(tag, fallback=True))
            self._remember_curve_label(tag, fallback_label=channel)
            self._apply_curve_visibility_to_series(tag)
        self._sync_dynamic_torque_curve_controls(channel_names)

    def _ensure_dynamic_adc_series(self, channel_names):
        active = set(channel_names)

        for channel in list(self.dynamic_adc_tags.keys()):
            if channel not in active:
                series_tag = self.dynamic_adc_tags.pop(channel)
                if dpg.does_item_exist(series_tag):
                    dpg.delete_item(series_tag)
                noisy_tag = self.dynamic_adc_noisy_tags.pop(channel, None)
                if noisy_tag and dpg.does_item_exist(noisy_tag):
                    dpg.delete_item(noisy_tag)

        for channel in channel_names:
            if channel in self.dynamic_adc_tags:
                continue
            tag = f"s_adc_dyn_{self._safe_tag(channel)}"
            noisy_tag = f"s_adc_dyn_noisy_{self._safe_tag(channel)}"
            if not dpg.does_item_exist(tag):
                dpg.add_line_series([], [], label=f"{channel} (ideal)", parent="y_axis_a", tag=tag)
            if not dpg.does_item_exist(noisy_tag):
                dpg.add_line_series([], [], label=f"{channel} (noisy)", parent="y_axis_a", tag=noisy_tag)
            self.dynamic_adc_tags[channel] = tag
            self.dynamic_adc_noisy_tags[channel] = noisy_tag
            self._remember_curve_label(tag, fallback_label=f"{channel} (ideal)")
            self._remember_curve_label(noisy_tag, fallback_label=f"{channel} (noisy)")
            self._apply_curve_visibility_to_series(tag)
            self._apply_curve_visibility_to_series(noisy_tag)

        self._sync_dynamic_adc_curve_controls(channel_names)

    def _toggle_torque_channel(self, sender, app_data, user_data):
        channel = user_data
        visible = bool(app_data)
        self.torque_channel_visibility[channel] = visible
        series_tag = self.dynamic_torque_tags.get(channel)
        if series_tag:
            self._set_curve_visibility_state(series_tag, visible, persist=True)
            self._apply_curve_visibility_to_series(series_tag)

    def _sync_torque_channel_controls(self, channel_names):
        if not dpg.does_item_exist(self.torque_selector_group_tag):
            self.dynamic_torque_checks.clear()
            return

        active = set(channel_names)

        for channel in list(self.dynamic_torque_tags.keys()):
            if channel not in active:
                series_tag = self.dynamic_torque_tags.pop(channel)
                if dpg.does_item_exist(series_tag):
                    dpg.delete_item(series_tag)

        for channel in list(self.dynamic_torque_checks.keys()):
            if channel not in active:
                chk_tag = self.dynamic_torque_checks.pop(channel)
                if dpg.does_item_exist(chk_tag):
                    dpg.delete_item(chk_tag)
                self.torque_channel_visibility.pop(channel, None)

        for channel in channel_names:
            series_tag = self.dynamic_torque_tags.get(channel)
            default_vis = self.torque_channel_visibility.get(channel, True)
            if series_tag:
                default_vis = self._curve_default_visible(series_tag, fallback=default_vis)
                self.torque_channel_visibility[channel] = default_vis
            if channel in self.dynamic_torque_checks:
                chk_tag = self.dynamic_torque_checks[channel]
                if dpg.does_item_exist(chk_tag):
                    dpg.set_value(chk_tag, default_vis)
                continue

            chk_tag = f"ui_chk_trq_{self._safe_tag(channel)}"
            self.dynamic_torque_checks[channel] = chk_tag
            dpg.add_checkbox(
                label=channel,
                default_value=default_vis,
                callback=self._toggle_torque_channel,
                user_data=channel,
                parent=self.torque_selector_group_tag,
                tag=chk_tag,
            )

    def _apply_torque_visibility_preset(self, mode):
        for channel in self.dynamic_torque_tags.keys():
            if mode == "all":
                visible = True
            elif mode == "none":
                visible = False
            elif mode == "left":
                visible = "left" in channel.lower()
            elif mode == "right":
                visible = "right" in channel.lower()
            else:
                visible = True

            self.torque_channel_visibility[channel] = visible
            series_tag = self.dynamic_torque_tags.get(channel)
            if series_tag:
                self._set_curve_visibility_state(series_tag, visible, persist=True)
                self._apply_curve_visibility_to_series(series_tag)

            chk_tag = self.dynamic_torque_checks.get(channel)
            if chk_tag and dpg.does_item_exist(chk_tag):
                dpg.set_value(chk_tag, visible)

    def _set_torque_visibility_preset(self, sender=None, app_data=None, user_data=None):
        mode = str(user_data or "all").strip().lower()
        self._apply_torque_visibility_preset(mode)

    def _sync_plot_visibility(self):
        self._sync_plot_slot_layout()
        assignments = self._normalized_plot_slot_assignments()
        active_plot_keys = set(assignments.values())
        plot_map = {
            "plot_force_tracking": "force" in active_plot_keys,
            "plot_adc": "adc" in active_plot_keys,
            "plot_torque": "torque" in active_plot_keys,
            "plot_diag": "diag" in active_plot_keys,
            "plot_force_location": "force_location" in active_plot_keys,
            "plot_optimization": "optimization" in active_plot_keys,
            "plot_optimization_evolution": "optimization_evolution" in active_plot_keys,
        }
        for tag, visible in plot_map.items():
            if dpg.does_item_exist(tag):
                dpg.configure_item(tag, show=visible)
        self._sync_plot_slot_selectors()
        self._sync_plot_legend_visibility()
        self._sync_plotted_curve_section_visibility()
        self._sync_plot_curve_visibility()

    def _sync_plot_legend_visibility(self):
        show_legends = bool(getattr(self.state, "plot_show_legends", True))
        for legend_tag in (
            "legend_force",
            "legend_adc",
            "legend_torque",
            "legend_diag",
            "legend_force_location",
            "legend_optimization",
            "legend_optimization_evolution",
        ):
            if dpg.does_item_exist(legend_tag):
                dpg.configure_item(legend_tag, show=show_legends)

    def _sync_optimization_evolution_plot_series(self):
        with self.state.lock:
            x_hist = [float(v) for v in list(getattr(self.state, "optimization_individual_index_history", []))]
            numeric_hist = {
                str(k): [float(v) for v in list(vals or [])]
                for k, vals in dict(getattr(self.state, "optimization_evolved_numeric_history", {}) or {}).items()
            }
            categorical_hist = {
                str(param): {
                    str(category): [float(v) for v in list(fracs or [])]
                    for category, fracs in dict(cat_map or {}).items()
                }
                for param, cat_map in dict(getattr(self.state, "optimization_evolved_categorical_fraction_history", {}) or {}).items()
            }

        selected_controller_types = set()
        selected_filter_methods = set()
        _selected_controller_types_fn = getattr(self, "_selected_controller_types", None)
        _selected_filter_methods_fn = getattr(self, "_selected_input_filter_methods", None)

        if callable(_selected_controller_types_fn):
            selected_controller_types = {
                str(v).strip().upper()
                for v in list(_selected_controller_types_fn(getattr(self, "optimization_controller_types_text", ui_defaults.DEFAULT_OPTIMIZATION_CONTROLLER_TYPES)) or [])
                if str(v).strip()
            }
        else:
            selected_controller_types = {
                str(tok).strip().upper()
                for tok in str(getattr(self, "optimization_controller_types_text", ui_defaults.DEFAULT_OPTIMIZATION_CONTROLLER_TYPES) or "").split(",")
                if str(tok).strip()
            }

        if callable(_selected_filter_methods_fn):
            selected_filter_methods = {
                str(v).strip().lower()
                for v in list(_selected_filter_methods_fn(getattr(self, "optimization_input_filter_methods_text", "")) or [])
                if str(v).strip()
            }
        else:
            selected_filter_methods = {
                str(ui_defaults.canonical_input_filter_method(tok)).strip().lower()
                for tok in str(getattr(self, "optimization_input_filter_methods_text", "") or "").split(",")
                if str(tok).strip()
            }

        if not selected_controller_types:
            selected_controller_types = {str(getattr(ui_defaults, "DEFAULT_CONTROLLER_TYPE", "PID")).strip().upper()}
        if not selected_filter_methods:
            selected_filter_methods = {
                str(ui_defaults.canonical_input_filter_method(v)).strip().lower()
                for v in list(getattr(ui_defaults, "CONTROLLER_INPUT_FILTER_METHOD_ITEMS", ("lpf", "abg", "robust_lpf")))
            }

        if "PID" not in selected_controller_types:
            numeric_hist = {k: vals for k, vals in numeric_hist.items() if not str(k).startswith("pid_")}
        if "MPC" not in selected_controller_types:
            numeric_hist = {k: vals for k, vals in numeric_hist.items() if not str(k).startswith("mpc_")}

        if "abg" not in selected_filter_methods:
            numeric_hist = {
                k: vals
                for k, vals in numeric_hist.items()
                if str(k) not in {"controller_input_filter_beta", "controller_input_filter_gamma"}
            }

        use_moving_average = bool(getattr(self, "optimization_evolution_use_moving_average", False))
        moving_avg_window = int(max(1, int(getattr(self, "optimization_pop_size", ui_defaults.DEFAULT_OPTIMIZATION_POPULATION_SIZE))))

        if use_moving_average:
            numeric_hist = {
                key: self._rolling_average(vals, moving_avg_window)
                for key, vals in numeric_hist.items()
            }
            categorical_hist = {
                param: {
                    category: self._rolling_average(vals, moving_avg_window)
                    for category, vals in dict(cat_map or {}).items()
                }
                for param, cat_map in categorical_hist.items()
            }

        if "controller_type" in categorical_hist:
            filtered = {
                str(cat): list(vals)
                for cat, vals in dict(categorical_hist.get("controller_type", {}) or {}).items()
                if str(cat).strip().upper() in selected_controller_types
            }
            if len(filtered) <= 1:
                categorical_hist.pop("controller_type", None)
            else:
                categorical_hist["controller_type"] = filtered

        if "controller_input_filter_method" in categorical_hist:
            filtered = {
                str(cat): list(vals)
                for cat, vals in dict(categorical_hist.get("controller_input_filter_method", {}) or {}).items()
                if str(cat).strip().lower() in selected_filter_methods
            }
            if len(filtered) <= 1:
                categorical_hist.pop("controller_input_filter_method", None)
            else:
                categorical_hist["controller_input_filter_method"] = filtered

        numeric_order = [
            "young",
            "damping",
            "poisson",
            "object_young",
            "object_damping",
            "object_poisson",
            "controller_sampling_rate_hz",
            "controller_input_filter_alpha",
            "controller_input_filter_beta",
            "controller_input_filter_gamma",
            "pid_kp",
            "pid_ki",
            "pid_kd",
            "mpc_q",
            "mpc_r",
            "mpc_lf",
            "mpc_ld",
            "mpc_horizon",
        ]
        numeric_rank = {name: idx for idx, name in enumerate(numeric_order)}

        categorical_param_order = [
            "family",
            "scenario_id",
            "sensor_group",
            "controller_type",
            "controller_input_filter_method",
            "tip_material_profile",
            "object_material_preset",
        ]
        categorical_param_rank = {name: idx for idx, name in enumerate(categorical_param_order)}

        def _numeric_sort_key(key):
            raw = str(key)
            return (int(numeric_rank.get(raw, 10_000)), raw)

        def _category_sort_key(param, category):
            param_s = str(param)
            cat_s = str(category)
            base = (int(categorical_param_rank.get(param_s, 10_000)), param_s)

            if param_s == "controller_type":
                rank = {"PID": 0, "MPC": 1}
                return (*base, int(rank.get(cat_s.upper(), 10_000)), cat_s)
            if param_s == "controller_input_filter_method":
                rank = {"lpf": 0, "abg": 1}
                return (*base, int(rank.get(cat_s.lower(), 10_000)), cat_s)
            if param_s == "family":
                rank = {"ideal": 0, "P1": 1, "N1": 2, "A2": 3}
                return (*base, int(rank.get(cat_s, 10_000)), cat_s)
            if param_s == "object_material_preset":
                rank = {
                    "balanced": 0,
                    "grippy_soft": 1,
                    "human_touch": 2,
                    "slippery_hard": 3,
                }
                return (*base, int(rank.get(cat_s, 10_000)), cat_s)

            if param_s == "sensor_group":
                width = len([tok for tok in cat_s.split("+") if tok])
                return (*base, width, cat_s)

            return (*base, cat_s)

        expected_numeric_keys = set(numeric_hist.keys())
        existing_numeric = dict(getattr(self, "dynamic_opt_numeric_tags", {}) or {})
        for key, tag in list(existing_numeric.items()):
            if key in expected_numeric_keys:
                continue
            if dpg.does_item_exist(tag):
                dpg.delete_item(tag)
            self.dynamic_opt_numeric_tags.pop(key, None)

        for key in sorted(expected_numeric_keys, key=_numeric_sort_key):
            tag = self.dynamic_opt_numeric_tags.get(key)
            label = numeric_label(str(key))
            if (tag is None) or (not dpg.does_item_exist(tag)):
                tag = f"s_opt_evo_num_{self._safe_tag(key)}"
                if not dpg.does_item_exist(tag):
                    dpg.add_line_series([], [], label=label, parent="y_axis_opt_evo", tag=tag)
                self.dynamic_opt_numeric_tags[key] = tag
            else:
                dpg.set_item_label(tag, label)
            self._remember_curve_label(tag, fallback_label=label)
            dpg.set_value(tag, [x_hist, list(numeric_hist.get(key, []))])

        expected_cat_pairs = set()
        for param, cat_map in categorical_hist.items():
            for category in cat_map.keys():
                expected_cat_pairs.add((str(param), str(category)))

        existing_categorical = dict(getattr(self, "dynamic_opt_categorical_tags", {}) or {})
        for pair, tag in list(existing_categorical.items()):
            if pair in expected_cat_pairs:
                continue
            if dpg.does_item_exist(tag):
                dpg.delete_item(tag)
            self.dynamic_opt_categorical_tags.pop(pair, None)

        for param, category in sorted(expected_cat_pairs, key=lambda item: _category_sort_key(item[0], item[1])):
            pair = (str(param), str(category))
            tag = self.dynamic_opt_categorical_tags.get(pair)
            label = categorical_label(str(param), str(category))
            if (tag is None) or (not dpg.does_item_exist(tag)):
                tag = f"s_opt_evo_cat_{self._safe_tag(param)}_{self._safe_tag(category)}"
                if not dpg.does_item_exist(tag):
                    dpg.add_line_series([], [], label=label, parent="y_axis_opt_evo", tag=tag)
                self.dynamic_opt_categorical_tags[pair] = tag
            else:
                dpg.set_item_label(tag, label)
            self._remember_curve_label(tag, fallback_label=label)
            y_vals = list(categorical_hist.get(param, {}).get(category, []))
            dpg.set_value(tag, [x_hist, y_vals])

        all_evo_series = [
            *list(getattr(self, "dynamic_opt_numeric_tags", {}).values()),
            *list(getattr(self, "dynamic_opt_categorical_tags", {}).values()),
        ]
        self._sync_dynamic_optimization_evolution_curve_controls(all_evo_series)

        if dpg.does_item_exist("x_axis_opt_evo"):
            x_min, x_max = self._optimization_evolution_x_axis_limits(x_hist)
            dpg.set_axis_limits("x_axis_opt_evo", x_min, x_max)
        if dpg.does_item_exist("y_axis_opt_evo"):
            dpg.set_axis_limits("y_axis_opt_evo", 0.0, 1.0)

    @staticmethod
    def _optimization_evolution_x_axis_limits(x_hist, padding=0.25, min_span=1.0):
        xs = [float(v) for v in list(x_hist or [])]
        pad = float(max(0.0, float(padding)))
        span_min = float(max(1e-6, float(min_span)))

        if not xs:
            return 1.0, 2.0

        left = float(min(xs))
        right = float(max(xs))
        if (right - left) < span_min:
            right = left + span_min

        return left, right + pad

    @staticmethod
    def _rolling_average(values, window):
        vals = [float(v) for v in list(values or [])]
        if not vals:
            return []

        win = int(max(1, int(window)))
        out = []
        running_sum = 0.0
        for idx, val in enumerate(vals):
            running_sum += val
            if idx >= win:
                running_sum -= vals[idx - win]
            denom = min(idx + 1, win)
            out.append(running_sum / float(denom))
        return out

    def _toggle_plot_item(self, sender, app_data, user_data):
        _ = sender
        _ = app_data
        _ = user_data
        self._sync_plot_visibility()

    @staticmethod
    def _set_diag_series_labels(controller_type):
        if controller_type == "PID":
            dpg.set_item_label("s_p", "P Component")
            dpg.set_item_label("s_i", "I Component")
            dpg.set_item_label("s_d", "D Component")
        elif controller_type == "MPC":
            dpg.set_item_label("s_p", "dU (Optimal Slew)")
            dpg.set_item_label("s_i", "d_est (Observer Force Offset)")
            dpg.set_item_label("s_d", "Tracking Error vs Estimator")

    @staticmethod
    def _update_debug_panel(debug_info):
        def _fmt_or_dash(value, fmt):
            if value is None:
                return "-"
            try:
                return format(float(value), fmt)
            except (TypeError, ValueError):
                return "-"

        mode_val = debug_info.get("mode", "-")
        ctrl_val = debug_info.get("controller", "-")
        scen_val = debug_info.get("scenario_id", "-")
        tgt = debug_info.get("target_force", 0.0)
        smart = debug_info.get("smart_force", 0.0)
        raw_agg = debug_info.get("raw_force_aggregate", 0.0)
        raw_peak = debug_info.get("raw_force_peak", 0.0)
        ideal = debug_info.get("ideal_force", 0.0)
        tactile_force_map = debug_info.get("tactile_force_map", {})
        signal_summaries = debug_info.get("sensor_signal_summaries", {})
        force_loc_has_est = bool(debug_info.get("force_location_has_estimate", False))
        force_loc_complex_channels = int(debug_info.get("force_location_complex_channels", 0) or 0)
        grip_cmd = debug_info.get("grip_cmd", 0.0)
        ptarget = debug_info.get("position_target", 0.0)
        tactile_channels = debug_info.get("active_tactile_channels", [])
        channels = debug_info.get("active_torque_channels", [])
        offsets = debug_info.get("joint_offsets", {})
        compat_profile = debug_info.get("compat_profile", "none")
        compat_resolved = bool(debug_info.get("compat_profile_resolved", False))
        compat_camera = debug_info.get("compat_camera_profile", "workspace_default")
        compat_fallback = bool(debug_info.get("compat_fallback_defaults", True))
        plugin_id = str(debug_info.get("control_plugin_id", "generic"))
        plugin_generic = bool(debug_info.get("control_plugin_generic", True))
        plugin_profile_match = bool(debug_info.get("control_plugin_profile_match", False))
        mpc_h_state = debug_info.get("mpc_horizon_state", None)
        mpc_h_active = debug_info.get("mpc_horizon_active", None)
        mpc_q_state = debug_info.get("mpc_q_state", None)
        mpc_q_active = debug_info.get("mpc_q_active", None)
        mpc_q_solver = debug_info.get("mpc_q_solver", None)
        mpc_r_state = debug_info.get("mpc_r_state", None)
        mpc_r_active = debug_info.get("mpc_r_active", None)
        mpc_r_solver = debug_info.get("mpc_r_solver", None)
        mpc_lf_state = debug_info.get("mpc_lf_state", None)
        mpc_lf_active = debug_info.get("mpc_lf_active", None)
        mpc_ld_state = debug_info.get("mpc_ld_state", None)
        mpc_ld_active = debug_info.get("mpc_ld_active", None)
        opt_running = bool(debug_info.get("optimization_running", False))
        opt_scale = debug_info.get("optimization_speed_scale", None)
        opt_sim_rate = debug_info.get("optimization_effective_sim_rate", None)
        opt_fidelity_profile = str(
            debug_info.get(
                "optimization_fidelity_profile",
                getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FIDELITY_PROFILE", "faithful"),
            )
            or getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FIDELITY_PROFILE", "faithful")
        )
        controller_stride = debug_info.get("controller_update_stride", None)
        controller_sampling_rate_hz = debug_info.get("controller_sampling_rate_hz", None)
        controller_effective_rate_hz = debug_info.get("controller_effective_rate_hz", None)
        controller_update_lag_ratio = debug_info.get("controller_update_lag_ratio", None)
        controller_period_error_pct = debug_info.get(
            "controller_period_error_pct",
            debug_info.get("controller_dt_error_pct", None),
        )
        controller_period_quality_pct = debug_info.get("controller_period_quality_pct", None)
        mujoco_batches_per_wall_s = debug_info.get("mujoco_batches_per_wall_second_est", None)
        mujoco_substeps_per_wall_s = debug_info.get("mujoco_substeps_per_wall_second_est", None)
        runtime_req_sim_rate = debug_info.get("runtime_requested_sim_seconds_per_wall_second", opt_scale)
        runtime_eff_sim_rate = debug_info.get("runtime_effective_sim_seconds_per_wall_second", opt_sim_rate)
        runtime_efficiency_pct = debug_info.get("runtime_speed_efficiency_pct", None)
        runtime_wall_per_sim = debug_info.get("runtime_effective_wall_seconds_per_sim_second", None)
        runtime_loop_hz = debug_info.get("runtime_perf_loop_rate_hz", None)
        runtime_loop_ms = debug_info.get("runtime_perf_avg_loop_ms", None)
        runtime_compute_util = debug_info.get("runtime_perf_compute_utilization_pct", None)
        runtime_sleep_share = debug_info.get("runtime_perf_sleep_share_pct", None)
        runtime_top_stage = str(debug_info.get("runtime_perf_top_stage", "-") or "-")
        runtime_top_stage_share = debug_info.get("runtime_perf_top_stage_share_pct", None)

        sim_time_val = debug_info.get("sim_time_s", None)
        dpg.set_value("ui_dbg_mode", f"mode: {mode_val} | t={_fmt_or_dash(sim_time_val, '.2f')}s")
        dpg.set_value("ui_dbg_ctrl", f"controller: {ctrl_val}")
        if str(ctrl_val) == "MPC":
            h_state_txt = "-"
            h_active_txt = "-"
            try:
                h_state_txt = str(int(mpc_h_state))
            except (TypeError, ValueError):
                pass
            try:
                h_active_txt = str(int(mpc_h_active))
            except (TypeError, ValueError):
                pass
            dpg.set_value(
                "ui_dbg_mpc",
                (
                    "MPC N/Q/R\n"
                    f"N state/active: {h_state_txt}/{h_active_txt}\n"
                    f"Q s/a/sol: {_fmt_or_dash(mpc_q_state, '.4g')} / {_fmt_or_dash(mpc_q_active, '.4g')} / {_fmt_or_dash(mpc_q_solver, '.4g')}\n"
                    f"R s/a/sol: {_fmt_or_dash(mpc_r_state, '.6g')} / {_fmt_or_dash(mpc_r_active, '.6g')} / {_fmt_or_dash(mpc_r_solver, '.6g')}"
                ),
            )
            dpg.set_value(
                "ui_dbg_mpc_observer",
                (
                    "MPC observer\n"
                    f"Lf state/active: {_fmt_or_dash(mpc_lf_state, '.3f')} / {_fmt_or_dash(mpc_lf_active, '.3f')}\n"
                    f"Ld state/active: {_fmt_or_dash(mpc_ld_state, '.4f')} / {_fmt_or_dash(mpc_ld_active, '.4f')}"
                ),
            )
        else:
            dpg.set_value("ui_dbg_mpc", "mpc N/Q/R state-active-solver: -")
            dpg.set_value("ui_dbg_mpc_observer", "mpc Lf/Ld state-active: -")
        dpg.set_value("ui_dbg_scenario", f"scenario: {scen_val}")
        if opt_running:
            stride_txt = "-"
            try:
                stride_txt = str(int(controller_stride))
            except (TypeError, ValueError):
                pass

            lines = [
                "optimization runtime",
                f"target throughput: {_fmt_or_dash(runtime_req_sim_rate, '.2f')} sim_s/s (x{_fmt_or_dash(opt_scale, '.2f')})",
                f"effective throughput: {_fmt_or_dash(runtime_eff_sim_rate, '.2f')} sim_s/s",
                f"fidelity profile: {opt_fidelity_profile}",
                f"efficiency: {_fmt_or_dash(runtime_efficiency_pct, '.1f')}% | wall cost: {_fmt_or_dash(runtime_wall_per_sim, '.3f')} wall_s/sim_s",
                f"muJoCo throughput: {_fmt_or_dash(mujoco_batches_per_wall_s, '.1f')} batches/s | {_fmt_or_dash(mujoco_substeps_per_wall_s, '.0f')} substeps/s",
                (
                    "controller cadence: "
                    f"{_fmt_or_dash(controller_effective_rate_hz, '.2f')} Hz effective "
                    f"(target {_fmt_or_dash(controller_sampling_rate_hz, '.2f')} Hz, stride {stride_txt})"
                ),
                f"controller lag ratio: {_fmt_or_dash(controller_update_lag_ratio, '.2f')} (1.00 ideal)",
                f"controller period error: {_fmt_or_dash(controller_period_error_pct, '.2f')}% | sync quality: {_fmt_or_dash(controller_period_quality_pct, '.1f')}%",
                (
                    "runtime loop: "
                    f"{_fmt_or_dash(runtime_loop_hz, '.1f')} Hz | "
                    f"{_fmt_or_dash(runtime_loop_ms, '.2f')} ms"
                ),
                (
                    "compute util / sleep share: "
                    f"{_fmt_or_dash(runtime_compute_util, '.1f')}% / {_fmt_or_dash(runtime_sleep_share, '.1f')}%"
                ),
            ]
            if runtime_top_stage != "-":
                lines.append(
                    f"top stage: {runtime_top_stage} ({_fmt_or_dash(runtime_top_stage_share, '.1f')}% loop share)"
                )
            dpg.set_value(
                "ui_dbg_opt_speed",
                "\n".join(lines),
            )
        else:
            dpg.set_value("ui_dbg_opt_speed", "optimization speed: idle")
        dpg.set_value(
            "ui_dbg_force",
            (
                "force values\n"
                f"target: {tgt:.3f} | filt: {smart:.3f}\n"
                f"raw agg: {raw_agg:.3f} | raw peak: {raw_peak:.3f}\n"
                f"ideal: {ideal:.3f}"
            ),
        )
        if isinstance(tactile_force_map, dict) and tactile_force_map:
            pairs = [(str(k), float(v)) for k, v in sorted(tactile_force_map.items())]

            def _is_left_tip(name: str) -> bool:
                lower = name.lower()
                return "tactile_left_tip" in lower or ("left" in lower and "tip" in lower)

            def _is_right_tip(name: str) -> bool:
                lower = name.lower()
                return "tactile_right_tip" in lower or ("right" in lower and "tip" in lower)

            left_pair = next((item for item in pairs if _is_left_tip(item[0])), None)
            right_pair = next((item for item in pairs if _is_right_tip(item[0])), None)

            lines = [f"tactile channels: {len(tactile_force_map)}"]
            if left_pair is not None:
                lines.append(f"tactile_left_tip: {left_pair[1]:.3f}")
            if right_pair is not None:
                lines.append(f"tactile_right_tip: {right_pair[1]:.3f}")

            shown_keys = set()
            if left_pair is not None:
                shown_keys.add(left_pair[0])
            if right_pair is not None:
                shown_keys.add(right_pair[0])

            extras = [f"{k}={v:.3f}" for k, v in pairs if k not in shown_keys]
            if extras:
                lines.append(f"other: {', '.join(extras[:2])}{', ...' if len(extras) > 2 else ''}")

            dpg.set_value("ui_dbg_force_lr", "\n".join(lines))
        else:
            lines = [f"tactile channels: {len(tactile_channels)}"]
            channel_names = [str(name).lower() for name in tactile_channels]
            if any("tactile_left_tip" in name for name in channel_names):
                lines.append("tactile_left_tip: -")
            if any("tactile_right_tip" in name for name in channel_names):
                lines.append("tactile_right_tip: -")
            dpg.set_value("ui_dbg_force_lr", "\n".join(lines))
        dpg.set_value(
            "ui_dbg_force_loc",
            f"force location: {'active' if force_loc_has_est else 'no-data'}\ncomplex channels: {force_loc_complex_channels}",
        )
        dpg.set_value("ui_dbg_cmd", f"grip cmd: {float(grip_cmd):.4f}")
        dpg.set_value("ui_dbg_pos", f"position target: {ptarget:.4f}")
        if isinstance(signal_summaries, dict) and signal_summaries:
            preview_items = []
            for key, val in list(sorted(signal_summaries.items()))[:2]:
                if not isinstance(val, dict):
                    continue
                preview_items.append(f"{key}[dim={int(val.get('dim', 0))}, l2={float(val.get('l2', 0.0)):.3f}]")
            preview_text = ", ".join(preview_items) if preview_items else "-"
            dpg.set_value(
                "ui_dbg_channels",
                f"active torque channels: {len(channels)}\nsignal vectors: {len(signal_summaries)}\n{preview_text}",
            )
        else:
            dpg.set_value("ui_dbg_channels", f"active torque channels: {len(channels)} | signal vectors: 0")
        dpg.set_value(
            "ui_dbg_profile",
            f"detected profile: {compat_profile}\nresolved: {compat_resolved}",
        )
        dpg.set_value(
            "ui_dbg_camera",
            f"camera profile: {compat_camera}\nfallback defaults: {compat_fallback}",
        )
        dpg.set_value(
            "ui_dbg_plugin",
            f"control plugin: {plugin_id}\ngeneric: {plugin_generic} | profile match: {plugin_profile_match}",
        )

        if offsets:
            lines = [f"{k}: {v:+.5f}" for k, v in offsets.items()]
            dpg.set_value("ui_dbg_offsets", "\n".join(lines))
        else:
            dpg.set_value("ui_dbg_offsets", "-")

    def _clear_plot_series(self):
        empty_xy = [[], []]
        for tag in (
            "s_target",
            "s_force_filt",
            "s_force_raw_agg",
            "s_force_raw_peak",
            "s_force_ideal",
            "s_force_loc_est_path",
            "s_force_loc_ideal_path",
            "s_force_loc_geom",
            "s_prev_target",
            "s_prev_force_filt",
            "s_prev_force_raw_agg",
            "s_prev_force_raw_peak",
            "s_prev_force_ideal",
            "s_err",
            "s_tot",
            "s_p",
            "s_i",
            "s_d",
            "s_prev_err",
            "s_prev_tot",
            "s_prev_p",
            "s_prev_i",
            "s_prev_d",
            "s_prev_adc_mean",
            "s_prev_torque_mean",
            "s_opt_best",
            "s_opt_avg",
        ):
            if dpg.does_item_exist(tag):
                dpg.set_value(tag, empty_xy)

        for tag in ("s_force_loc_est_latest", "s_force_loc_ideal_latest"):
            if dpg.does_item_exist(tag):
                dpg.set_value(tag, empty_xy)

        for tag in self.dynamic_torque_tags.values():
            if dpg.does_item_exist(tag):
                dpg.set_value(tag, empty_xy)

        for tag in self.dynamic_adc_tags.values():
            if dpg.does_item_exist(tag):
                dpg.set_value(tag, empty_xy)

        for tag in getattr(self, "dynamic_adc_noisy_tags", {}).values():
            if dpg.does_item_exist(tag):
                dpg.set_value(tag, empty_xy)

        for tag in dict(getattr(self, "dynamic_opt_numeric_tags", {}) or {}).values():
            if dpg.does_item_exist(tag):
                dpg.delete_item(tag)
        self.dynamic_opt_numeric_tags = {}

        for tag in dict(getattr(self, "dynamic_opt_categorical_tags", {}) or {}).values():
            if dpg.does_item_exist(tag):
                dpg.delete_item(tag)
        self.dynamic_opt_categorical_tags = {}

        for chk_tag in dict(getattr(self, "dynamic_opt_evolution_curve_checks", {}) or {}).values():
            if dpg.does_item_exist(chk_tag):
                dpg.delete_item(chk_tag)
        self.dynamic_opt_evolution_curve_checks = {}

        self._last_plotted_t = None

    @staticmethod
    def _mean_series_by_time(channel_data):
        if not isinstance(channel_data, dict) or not channel_data:
            return []

        series = [list(values) for values in channel_data.values() if isinstance(values, list) and values]
        if not series:
            return []

        n = min(len(values) for values in series)
        if n <= 0:
            return []

        arr = np.array([values[-n:] for values in series], dtype=np.float64)
        return list(np.mean(arr, axis=0))

    def _capture_previous_run_snapshot(self):
        with self.state.lock:
            prev_t = list(self.state.plot_data.get("time", []))
            if len(prev_t) < 2:
                return

            snapshot = {
                "time": prev_t,
                "forces": {
                    "tgt": list(self.state.plot_data.get("target_force", [])),
                    "filt": list(self.state.plot_data.get("force_filtered", [])),
                    "raw_agg": list(self.state.plot_data.get("force_raw_aggregate", [])),
                    "raw_peak": list(self.state.plot_data.get("force_raw_peak", [])),
                    "ideal": list(self.state.plot_data.get("force_ideal", [])),
                },
                "force_location": {
                    "est_x": list(self.state.plot_data.get("force_loc_est_x", [])),
                    "est_y": list(self.state.plot_data.get("force_loc_est_y", [])),
                    "ideal_x": list(self.state.plot_data.get("force_loc_ideal_x", [])),
                    "ideal_y": list(self.state.plot_data.get("force_loc_ideal_y", [])),
                },
                "diag": {
                    "err": list(self.state.plot_data.get("ctrl_error", [])),
                    "tot": list(self.state.plot_data.get("ctrl_total", [])),
                    "p": list(self.state.plot_data.get("ctrl_p", [])),
                    "i": list(self.state.plot_data.get("ctrl_i", [])),
                    "d": list(self.state.plot_data.get("ctrl_d", [])),
                },
                "adc": {
                    key: list(values)
                    for key, values in dict(getattr(self.state, "tactile_data", {}) or {}).items()
                },
                "adc_noisy": {
                    key: list(values)
                    for key, values in dict(getattr(self.state, "tactile_data_noisy", {}) or {}).items()
                },
                "torque": {
                    key: list(values)
                    for key, values in dict(getattr(self.state, "torque_data", {}) or {}).items()
                },
            }

        snapshot["adc_mean"] = self._mean_series_by_time(snapshot["adc"])
        snapshot["torque_mean"] = self._mean_series_by_time(snapshot["torque"])
        self.previous_run_snapshot = snapshot

    def _toggle_previous_run_overlay(self, sender=None, app_data=None, user_data=None):
        if bool(getattr(self, "_suppress_prev_overlay_callback", False)):
            return

        prev_tags = (
            "s_prev_target",
            "s_prev_force_filt",
            "s_prev_force_raw_agg",
            "s_prev_force_raw_peak",
            "s_prev_force_ideal",
            "s_prev_adc_mean",
            "s_prev_torque_mean",
            "s_prev_err",
            "s_prev_tot",
            "s_prev_p",
            "s_prev_i",
            "s_prev_d",
        )
        requested_show = bool(app_data) if isinstance(app_data, bool) else (not bool(getattr(self, "show_previous_run_overlay", False)))
        has_snapshot = isinstance(self.previous_run_snapshot, dict) and len(self.previous_run_snapshot.get("time", [])) >= 2
        self.show_previous_run_overlay = bool(requested_show)
        if (not self.show_previous_run_overlay) or (not has_snapshot):
            for tag in prev_tags:
                if dpg.does_item_exist(tag):
                    dpg.configure_item(tag, show=False)
                    dpg.set_value(tag, [[], []])
        self._last_plotted_t = None
        self._sync_plot_curve_visibility()
