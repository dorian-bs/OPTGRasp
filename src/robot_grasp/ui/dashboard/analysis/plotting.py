"""Runtime module for robot_grasp.ui.dashboard.analysis.plotting.

Role in runtime architecture:
    Implements dashboard interaction, layout, persistence, and visualization adapters.
Key collaborators:
    - `robot_grasp.ui.runtime.shared.defaults`
    - `robot_grasp.ui.dashboard.helpers.mapping.categorical_label`
    - `robot_grasp.ui.dashboard.helpers.mapping.numeric_label`
    - `robot_grasp.ui.dashboard.helpers.normalization.normalize_plot_slot_assignments`
Invariants and safety constraints:
    - Preserve lock-safe SharedState access boundaries between UI and physics threads.
    - Keep runtime state transitions explicit and deterministic across reset/start/stop operations.
"""

import logging
import time

import numpy as np
import dearpygui.dearpygui as dpg
import robot_grasp.ui.runtime.shared.defaults as ui_defaults
from robot_grasp.robotics.sensing.constants import SENSOR_FAMILY_COLORS
from robot_grasp.ui.dashboard.helpers.mapping import (
    categorical_label,
    numeric_label,
)
from robot_grasp.ui.dashboard.helpers.normalization import normalize_plot_slot_assignments


logger = logging.getLogger(__name__)


class UIPlottingMixin:
    """Provide real-time plot management and visualization controls for the dashboard.

    Manage plot slot assignments, curve visibility, axis labels, and dynamic series
    creation for force tracking, ADC, torque, diagnostics, and optimization plots.
    Handle debug panel updates and previous-run overlay rendering.
    """
    _PLOT_TAG_BY_KEY = {
        "force": "plot_force_tracking",
        "adc": "plot_adc",
        "torque": "plot_torque",
        "diag": "plot_diag",
        "force_location": "plot_force_location",
        "optimization": "plot_optimization",
        "optimization_evolution": "plot_optimization_evolution",
        "optimization_star": "plot_optimization_star",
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
        ("ui_curve_section_optimization_star", "show_optimization_star_plot"),
    )

    _ADC_DYNAMIC_GROUP_TAG = "ui_curve_group_adc_dynamic"
    _TORQUE_DYNAMIC_GROUP_TAG = "ui_curve_group_torque_dynamic"
    _OPT_EVO_DYNAMIC_GROUP_TAG = "ui_curve_group_opt_evo_dynamic"
    _OPT_STAR_DYNAMIC_GROUP_TAG = "ui_curve_group_opt_star_dynamic"
    _DEBUG_PANEL_GROUP_ORDER = (
        "overview",
        "runtime",
        "force_sensors",
        "control",
        "compatibility",
        "offsets",
    )
    _DEBUG_PANEL_GROUP_ROW_TAGS = {
        "overview": tuple(f"ui_dbg_overview_row_{idx:02d}" for idx in range(10)),
        "runtime": tuple(f"ui_dbg_runtime_row_{idx:02d}" for idx in range(24)),
        "force_sensors": tuple(f"ui_dbg_force_sensors_row_{idx:02d}" for idx in range(24)),
        "control": tuple(f"ui_dbg_control_row_{idx:02d}" for idx in range(20)),
        "compatibility": tuple(f"ui_dbg_compatibility_row_{idx:02d}" for idx in range(14)),
        "offsets": tuple(f"ui_dbg_offsets_row_{idx:02d}" for idx in range(24)),
    }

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
            except Exception:  # safety-net: DPG tag may have been destroyed mid-refresh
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
            except Exception:  # safety-net: DPG tag may be torn down during plot rebuild
                current = ""
        if current:
            self.plot_curve_labels[series_tag] = current
            return
        if series_tag in self.plot_curve_labels:
            return
        if fallback_label:
            self.plot_curve_labels[series_tag] = str(fallback_label)

    def _get_or_create_family_theme(self, family: str):
        if not hasattr(self, "_family_theme_ids"):
            self._family_theme_ids = {}
        if family in self._family_theme_ids:
            return self._family_theme_ids[family]
        color = SENSOR_FAMILY_COLORS.get(family)
        if color is None:
            return None
        with dpg.theme() as theme_id:
            with dpg.theme_component(dpg.mvLineSeries):
                dpg.add_theme_color(dpg.mvPlotCol_Line, color, category=dpg.mvThemeCat_Plots)
        self._family_theme_ids[family] = theme_id
        return theme_id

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
            except Exception:  # safety-net: DPG tag may be torn down between checks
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
        except Exception:  # safety-net: DPG configuration query may race with item destruction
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
            *list(getattr(self, "dynamic_opt_star_tags", {}).values()),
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

        for series_tag in list(getattr(self, "dynamic_opt_star_tags", {}).values()):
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

    def _sync_dynamic_optimization_star_curve_controls(self, series_tags):
        parent_tag = self._OPT_STAR_DYNAMIC_GROUP_TAG
        if not dpg.does_item_exist(parent_tag):
            return

        active = set(str(tag) for tag in list(series_tags or []) if str(tag))
        for series_tag in list(getattr(self, "dynamic_opt_star_curve_checks", {}).keys()):
            if series_tag in active:
                continue
            chk_tag = self.dynamic_opt_star_curve_checks.pop(series_tag)
            if dpg.does_item_exist(chk_tag):
                dpg.delete_item(chk_tag)

        for series_tag in sorted(active):
            label = self._curve_label_for_tag(series_tag)
            chk_tag = getattr(self, "dynamic_opt_star_curve_checks", {}).get(series_tag)
            if chk_tag is None or (not dpg.does_item_exist(chk_tag)):
                chk_tag = self._curve_checkbox_tag(series_tag)
                self.dynamic_opt_star_curve_checks[series_tag] = chk_tag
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
            "show_optimization_star_plot": "optimization_star",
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

    def _ensure_dynamic_force_loc_series(self, channel_names):
        """Create per-channel scatter + trail series for the force-location plot."""
        active = set(channel_names)

        for channel in list(self.dynamic_force_loc_tags.keys()):
            if channel not in active:
                series_tag = self.dynamic_force_loc_tags.pop(channel)
                if dpg.does_item_exist(series_tag):
                    dpg.delete_item(series_tag)
                trail_tag = self.dynamic_force_loc_trail_tags.pop(channel, None)
                if trail_tag and dpg.does_item_exist(trail_tag):
                    dpg.delete_item(trail_tag)

        if not dpg.does_item_exist("y_axis_force_loc"):
            return

        for channel in channel_names:
            if channel in self.dynamic_force_loc_tags:
                continue
            scatter_tag = f"s_force_loc_pt_{self._safe_tag(channel)}"
            trail_tag = f"s_force_loc_trail_{self._safe_tag(channel)}"
            if not dpg.does_item_exist(trail_tag):
                dpg.add_line_series([], [], label=f"{channel} (trail)", parent="y_axis_force_loc", tag=trail_tag)
            if not dpg.does_item_exist(scatter_tag):
                dpg.add_scatter_series([], [], label=channel, parent="y_axis_force_loc", tag=scatter_tag)
            self.dynamic_force_loc_tags[channel] = scatter_tag
            self.dynamic_force_loc_trail_tags[channel] = trail_tag
            self._remember_curve_label(scatter_tag, fallback_label=channel)
            self._remember_curve_label(trail_tag, fallback_label=f"{channel} (trail)")
            self._apply_curve_visibility_to_series(scatter_tag)
            self._apply_curve_visibility_to_series(trail_tag)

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
            "plot_optimization_star": "optimization_star" in active_plot_keys,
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
            "legend_optimization_star",
        ):
            if dpg.does_item_exist(legend_tag):
                dpg.configure_item(legend_tag, show=show_legends)

    def _sync_optimization_evolution_plot_series(self):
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
                for v in list(getattr(ui_defaults, "CONTROLLER_INPUT_FILTER_METHOD_ITEMS", ("lpf", "abg")))
            }

        use_moving_average = bool(getattr(self, "optimization_evolution_use_moving_average", False))
        moving_avg_window = int(max(1, int(getattr(self, "optimization_pop_size", ui_defaults.DEFAULT_OPTIMIZATION_POPULATION_SIZE))))

        def _finite_or_none(raw_value):
            if raw_value is None:
                return None
            try:
                value = float(raw_value)
            except (TypeError, ValueError):
                return None
            if not np.isfinite(value):
                return None
            return float(value)

        evo_family_filter = str(getattr(self, "optimization_evolution_family_filter", "") or "").strip()

        with self.state.lock:
            x_hist_ref = getattr(self.state, "optimization_individual_index_history", [])
            fam_hist_ref = list(getattr(self.state, "optimization_individual_family_history", []) or [])
            x_hist_len = int(len(x_hist_ref))
            x_hist_last = _finite_or_none(x_hist_ref[-1] if x_hist_len > 0 else None)

            numeric_meta = []
            numeric_ref = dict(getattr(self.state, "optimization_evolved_numeric_history", {}) or {})
            for key, vals in numeric_ref.items():
                vals_seq = vals or ()
                vals_len = int(len(vals_seq))
                vals_last = _finite_or_none(vals_seq[-1] if vals_len > 0 else None)
                numeric_meta.append((str(key), vals_len, vals_last))
            numeric_meta.sort(key=lambda item: item[0])

            categorical_meta = []
            categorical_ref = dict(getattr(self.state, "optimization_evolved_categorical_fraction_history", {}) or {})
            for param, cat_map in categorical_ref.items():
                for category, fracs in dict(cat_map or {}).items():
                    frac_seq = fracs or ()
                    frac_len = int(len(frac_seq))
                    frac_last = _finite_or_none(frac_seq[-1] if frac_len > 0 else None)
                    categorical_meta.append((str(param), str(category), frac_len, frac_last))
            categorical_meta.sort(key=lambda item: (item[0], item[1]))

        evolution_signature = (
            tuple(sorted(selected_controller_types)),
            tuple(sorted(selected_filter_methods)),
            bool(use_moving_average),
            int(moving_avg_window),
            int(x_hist_len),
            x_hist_last,
            str(evo_family_filter),
            tuple(numeric_meta),
            tuple(categorical_meta),
        )
        if evolution_signature == getattr(self, "_optimization_evolution_signature", None):
            return
        self._optimization_evolution_signature = evolution_signature

        with self.state.lock:
            x_hist_full = [float(v) for v in list(getattr(self.state, "optimization_individual_index_history", []))]
            fam_hist_full = list(fam_hist_ref)
            numeric_hist_full = {
                str(k): [float(v) for v in list(vals or [])]
                for k, vals in dict(getattr(self.state, "optimization_evolved_numeric_history", {}) or {}).items()
            }
            categorical_hist_full = {
                str(param): {
                    str(category): [float(v) for v in list(fracs or [])]
                    for category, fracs in dict(cat_map or {}).items()
                }
                for param, cat_map in dict(getattr(self.state, "optimization_evolved_categorical_fraction_history", {}) or {}).items()
            }
            raw_cat_hist_full = {
                str(k): [str(v) for v in list(vals or [])]
                for k, vals in dict(getattr(self.state, "optimization_evolved_categorical_raw_history", {}) or {}).items()
            }

        if evo_family_filter:
            _mask = [i for i, fam in enumerate(fam_hist_full) if str(fam) == evo_family_filter]
            x_hist = [x_hist_full[i] for i in _mask if i < len(x_hist_full)]
            numeric_hist = {k: [vals[i] for i in _mask if i < len(vals)] for k, vals in numeric_hist_full.items()}
            # Recompute categorical fractions from raw per-individual choices filtered to this family.
            _window = max(1, int(moving_avg_window))
            categorical_hist = {}
            for param, raw_series in raw_cat_hist_full.items():
                filtered_choices = [raw_series[i] for i in _mask if i < len(raw_series)]
                all_cats = sorted(set(filtered_choices))
                param_hist: dict[str, list[float]] = {cat: [] for cat in all_cats}
                for end_idx in range(len(filtered_choices)):
                    window_slice = filtered_choices[max(0, end_idx - _window + 1): end_idx + 1]
                    n_window = len(window_slice)
                    for cat in all_cats:
                        param_hist[cat].append(float(window_slice.count(cat)) / float(n_window))
                if param_hist:
                    categorical_hist[param] = param_hist
        else:
            x_hist = x_hist_full
            numeric_hist = numeric_hist_full
            categorical_hist = categorical_hist_full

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
                rank = {"ideal": 0, "P1": 1, "N1": 2, "A2": 3, "R1": 4, "D1": 5, "H1": 6}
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
                    if str(param) == "family":
                        theme_id = self._get_or_create_family_theme(str(category))
                        if theme_id is not None:
                            dpg.bind_item_theme(tag, theme_id)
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
            x_label = f"Individual Index ({evo_family_filter})" if evo_family_filter else "Evaluated Individual Index"
            dpg.set_item_label("x_axis_opt_evo", x_label)
        if dpg.does_item_exist("y_axis_opt_evo"):
            dpg.set_axis_limits("y_axis_opt_evo", 0.0, 1.0)

    @staticmethod
    def _optimization_star_axes_spec():
        return [
            ("mean_abs_error", "Tracking"),
            ("mean_abs_ideal_input_gap", "Ideal Gap"),
            ("mean_overshoot", "Overshoot"),
            ("std_abs_error", "Stability"),
            ("mean_abs_command", "Effort"),
            ("mean_controller_compute_ms", "Compute"),
        ]

    @staticmethod
    def _optimization_star_polygon_xy(values):
        vals = [float(np.clip(float(v), 0.0, 1.0)) for v in list(values or [])]
        n = len(vals)
        if n <= 0:
            return [0.0], [0.0]

        x_vals = []
        y_vals = []
        for idx, radius in enumerate(vals):
            theta = (0.5 * np.pi) - ((2.0 * np.pi * float(idx)) / float(max(1, n)))
            x_vals.append(float(radius * np.cos(theta)))
            y_vals.append(float(radius * np.sin(theta)))

        x_vals.append(float(x_vals[0]))
        y_vals.append(float(y_vals[0]))
        return x_vals, y_vals

    @staticmethod
    def _optimization_star_quality_from_penalties(penalty_rows):
        rows = [list(r or []) for r in list(penalty_rows or [])]
        if not rows:
            return []

        axis_count = max(len(r) for r in rows)
        if axis_count <= 0:
            return [[] for _ in rows]

        axis_ranges = []
        for axis_idx in range(axis_count):
            finite_vals = []
            for row_vals in rows:
                if axis_idx >= len(row_vals):
                    continue
                try:
                    value = float(row_vals[axis_idx])
                except (TypeError, ValueError):
                    continue
                if np.isfinite(value):
                    finite_vals.append(float(value))

            if finite_vals:
                lo_v = float(min(finite_vals))
                hi_v = float(max(finite_vals))
            else:
                lo_v = 0.0
                hi_v = 1.0
            axis_ranges.append((lo_v, hi_v))

        out = []
        for row_vals in rows:
            row_quality = []
            for axis_idx in range(axis_count):
                lo_v, hi_v = axis_ranges[axis_idx]
                span = float(hi_v - lo_v)

                if axis_idx >= len(row_vals):
                    quality = 0.0
                else:
                    try:
                        value = float(row_vals[axis_idx])
                    except (TypeError, ValueError):
                        value = float("nan")
                    if not np.isfinite(value):
                        quality = 0.0
                    elif span <= 1e-12:
                        quality = 1.0
                    else:
                        quality = float(1.0 - ((value - lo_v) / span))

                row_quality.append(float(np.clip(quality, 0.0, 1.0)))
            out.append(row_quality)

        return out

    def _ensure_optimization_star_scaffold(self, axis_specs):
        if not dpg.does_item_exist("y_axis_opt_star"):
            return

        axis_count = len(list(axis_specs or []))
        if axis_count <= 0:
            return

        for ring_radius in (0.25, 0.50, 0.75, 1.00):
            ring_tag = f"s_opt_star_ring_{int(round(100.0 * float(ring_radius)))}"
            ring_x, ring_y = self._optimization_star_polygon_xy([float(ring_radius)] * axis_count)
            if not dpg.does_item_exist(ring_tag):
                dpg.add_line_series(ring_x, ring_y, label="", parent="y_axis_opt_star", tag=ring_tag)
            else:
                dpg.set_value(ring_tag, [ring_x, ring_y])

        for idx, (_metric_key, axis_label) in enumerate(list(axis_specs or [])):
            theta = (0.5 * np.pi) - ((2.0 * np.pi * float(idx)) / float(max(1, axis_count)))
            end_x = float(np.cos(theta))
            end_y = float(np.sin(theta))
            axis_tag = f"s_opt_star_axis_{self._safe_tag(axis_label)}"
            if not dpg.does_item_exist(axis_tag):
                dpg.add_line_series([0.0, end_x], [0.0, end_y], label=f"Axis {axis_label}", parent="y_axis_opt_star", tag=axis_tag)
            else:
                dpg.set_value(axis_tag, [[0.0, end_x], [0.0, end_y]])

    def _sync_optimization_star_plot_series(self):
        with self.state.lock:
            batch_best_history = [dict(v) for v in list(getattr(self.state, "optimization_batch_best_history", []))]
            best_candidates = [dict(v) for v in list(getattr(self.state, "optimization_best_candidates", []))]

        history_count = int(
            np.clip(
                int(getattr(self, "optimization_star_history_count", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_STAR_HISTORY_COUNT", 5))),
                int(getattr(ui_defaults, "OPTIMIZATION_STAR_HISTORY_COUNT_MIN", 1)),
                int(getattr(ui_defaults, "OPTIMIZATION_STAR_HISTORY_COUNT_MAX", 20)),
            )
        )

        if batch_best_history:
            selected_rows = batch_best_history[-history_count:]
        else:
            selected_rows = best_candidates[:history_count]

        axis_specs = self._optimization_star_axes_spec()
        axis_keys = [str(metric_key) for metric_key, _axis_label in axis_specs]

        signature_rows = []
        for row in selected_rows:
            metrics = dict(row.get("metrics", {}) or {})
            metric_signature = []
            for metric_key in axis_keys:
                try:
                    metric_value = float(metrics.get(metric_key, float("nan")))
                except (TypeError, ValueError):
                    metric_value = float("nan")
                metric_signature.append(metric_value)
            signature_rows.append(
                (
                    int(row.get("generation", 0) or 0),
                    int(row.get("batch_index", 0) or 0),
                    float(row.get("fitness", float("-inf"))),
                    tuple(metric_signature),
                )
            )
        signature = (history_count, tuple(signature_rows))
        if signature == getattr(self, "_optimization_star_signature", None):
            return
        self._optimization_star_signature = signature

        self._ensure_optimization_star_scaffold(axis_specs)

        penalties = []
        for row in selected_rows:
            metrics = dict(row.get("metrics", {}) or {})
            row_penalties = []
            for metric_key in axis_keys:
                raw = metrics.get(metric_key, float("nan"))
                try:
                    value = float(raw)
                except (TypeError, ValueError):
                    value = float("nan")
                row_penalties.append(value)
            penalties.append(row_penalties)

        quality_rows = self._optimization_star_quality_from_penalties(penalties)

        expected_keys = set(range(len(selected_rows)))
        for key, tag in list(dict(getattr(self, "dynamic_opt_star_tags", {}) or {}).items()):
            if key in expected_keys:
                continue
            if dpg.does_item_exist(tag):
                dpg.delete_item(tag)
            self.dynamic_opt_star_tags.pop(key, None)

        for row_idx, row in enumerate(selected_rows):
            qualities = list(quality_rows[row_idx] if row_idx < len(quality_rows) else [])

            poly_x, poly_y = self._optimization_star_polygon_xy(qualities)
            series_tag = self.dynamic_opt_star_tags.get(row_idx)
            generation = int(row.get("generation", 0) or 0)
            batch_index = int(row.get("batch_index", row_idx + 1) or (row_idx + 1))
            fitness = float(row.get("fitness", float("-inf")))
            label = f"G{generation} B{batch_index} | fit={fitness:.4f}"

            if series_tag is None or (not dpg.does_item_exist(series_tag)):
                series_tag = f"s_opt_star_poly_{int(row_idx):02d}"
                if not dpg.does_item_exist(series_tag):
                    dpg.add_line_series(poly_x, poly_y, label=label, parent="y_axis_opt_star", tag=series_tag)
                self.dynamic_opt_star_tags[row_idx] = series_tag
            else:
                dpg.set_item_label(series_tag, label)
                dpg.set_value(series_tag, [poly_x, poly_y])

            self._remember_curve_label(series_tag, fallback_label=label)

        all_star_series = list(dict(getattr(self, "dynamic_opt_star_tags", {}) or {}).values())
        self._sync_dynamic_optimization_star_curve_controls(all_star_series)

        for series_tag in all_star_series:
            self._apply_curve_visibility_to_series(series_tag)

        if dpg.does_item_exist("x_axis_opt_star"):
            dpg.set_axis_limits("x_axis_opt_star", -1.15, 1.15)
        if dpg.does_item_exist("y_axis_opt_star"):
            dpg.set_axis_limits("y_axis_opt_star", -1.15, 1.15)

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
    def _debug_fmt_or_dash(value, fmt):
        if value is None:
            return "-"
        try:
            return format(float(value), fmt)
        except (TypeError, ValueError):
            return "-"

    @staticmethod
    def _debug_panel_is_visible():
        probe_tag = "ui_debug_window"
        if not dpg.does_item_exist(probe_tag):
            return False
        try:
            return bool(dpg.is_item_shown(probe_tag))
        except Exception:  # safety-net: probe tag may have been destroyed
            return False

    def _debug_panel_refresh_hz(self):
        if self._debug_panel_is_visible():
            hz = float(getattr(ui_defaults, "DEBUG_PANEL_REFRESH_VISIBLE_HZ", 4.0))
        else:
            hz = float(getattr(ui_defaults, "DEBUG_PANEL_REFRESH_HIDDEN_HZ", 0.5))
        return max(0.1, hz)

    def _should_refresh_debug_panel(self):
        refresh_hz = self._debug_panel_refresh_hz()
        now = time.perf_counter()
        last_refresh = float(getattr(self, "_debug_panel_last_refresh_wall_s", 0.0) or 0.0)
        min_period_s = 1.0 / refresh_hz
        if (now - last_refresh) < min_period_s:
            return False

        self._debug_panel_last_refresh_wall_s = now
        self._debug_panel_last_refresh_hz = refresh_hz
        return True

    def _set_debug_panel_text(self, tag, text):
        if not dpg.does_item_exist(tag):
            return

        cache = getattr(self, "_debug_panel_text_cache", None)
        if not isinstance(cache, dict):
            cache = {}
            self._debug_panel_text_cache = cache

        value = str(text or "-")
        if cache.get(tag) == value:
            return

        dpg.set_value(tag, value)
        cache[tag] = value

    @classmethod
    def _debug_group_row_tags(cls, group_key):
        return tuple(cls._DEBUG_PANEL_GROUP_ROW_TAGS.get(str(group_key), ()))

    def _set_debug_group_rows(self, group_key, rows):
        tags = list(self._debug_group_row_tags(group_key))
        if not tags:
            return

        row_values = [str(v or "-") for v in list(rows or [])]
        if len(row_values) > len(tags):
            overflow = len(row_values) - len(tags) + 1
            row_values = row_values[: max(0, len(tags) - 1)] + [f"... +{overflow} more"]

        for idx, tag in enumerate(tags):
            show = idx < len(row_values)
            if dpg.does_item_exist(tag):
                dpg.configure_item(tag, show=bool(show))
            if show:
                self._set_debug_panel_text(tag, row_values[idx])

    @staticmethod
    def _build_debug_panel_group_rows(debug_info, refresh_hz=0.0):
        info = dict(debug_info or {})
        fmt = UIPlottingMixin._debug_fmt_or_dash
        rows_by_group = {
            str(group): []
            for group in list(getattr(UIPlottingMixin, "_DEBUG_PANEL_GROUP_ORDER", ()) or ())
        }

        def _append(group_key, value):
            rows_by_group.setdefault(str(group_key), []).append(str(value or "-"))

        def _to_float(value, default=0.0):
            try:
                return float(value)
            except (TypeError, ValueError):
                return float(default)

        mode_val = str(info.get("mode", "-") or "-")
        ctrl_val = str(info.get("controller", "-") or "-")
        scen_val = str(info.get("scenario_id", "-") or "-")
        sim_time_val = info.get("sim_time_s", None)

        opt_running = bool(info.get("optimization_running", False))
        opt_scale = info.get("optimization_speed_scale", None)
        opt_sim_rate = info.get("optimization_effective_sim_rate", None)
        runtime_req_sim_rate = info.get("runtime_requested_sim_seconds_per_wall_second", opt_scale)
        runtime_eff_sim_rate = info.get("runtime_effective_sim_seconds_per_wall_second", opt_sim_rate)
        runtime_efficiency_pct = info.get("runtime_speed_efficiency_pct", None)
        runtime_wall_per_sim = info.get("runtime_effective_wall_seconds_per_sim_second", None)
        runtime_loop_hz = info.get("runtime_perf_loop_rate_hz", None)
        runtime_loop_ms = info.get("runtime_perf_avg_loop_ms", None)
        runtime_compute_util = info.get("runtime_perf_compute_utilization_pct", None)
        runtime_sleep_share = info.get("runtime_perf_sleep_share_pct", None)
        runtime_top_stage = str(info.get("runtime_perf_top_stage", "-") or "-")
        runtime_top_stage_share = info.get("runtime_perf_top_stage_share_pct", None)
        controller_stride = info.get("controller_update_stride", None)
        controller_sampling_rate_hz = info.get("controller_sampling_rate_hz", None)
        controller_effective_rate_hz = info.get("controller_effective_rate_hz", None)
        controller_update_lag_ratio = info.get("controller_update_lag_ratio", None)
        controller_period_error_pct = info.get("controller_period_error_pct", info.get("controller_dt_error_pct", None))
        controller_period_quality_pct = info.get("controller_period_quality_pct", None)
        mujoco_batches_per_wall_s = info.get("mujoco_batches_per_wall_second_est", None)
        mujoco_substeps_per_wall_s = info.get("mujoco_substeps_per_wall_second_est", None)

        tgt = _to_float(info.get("target_force", 0.0), 0.0)
        smart = _to_float(info.get("smart_force", 0.0), 0.0)
        raw_agg = _to_float(info.get("raw_force_aggregate", 0.0), 0.0)
        raw_peak = _to_float(info.get("raw_force_peak", 0.0), 0.0)
        ideal = _to_float(info.get("ideal_force", 0.0), 0.0)
        grip_cmd = _to_float(info.get("grip_cmd", 0.0), 0.0)
        ptarget = _to_float(info.get("position_target", 0.0), 0.0)
        force_loc_has_est = bool(info.get("force_location_has_estimate", False))
        force_loc_complex_channels = int(info.get("force_location_complex_channels", 0) or 0)

        tactile_force_map = dict(info.get("tactile_force_map", {}) or {})
        tactile_channels = list(info.get("active_tactile_channels", []) or [])
        torque_channels = list(info.get("active_torque_channels", []) or [])
        signal_summaries = dict(info.get("sensor_signal_summaries", {}) or {})

        compat_profile = str(info.get("compat_profile", "none") or "none")
        compat_resolved = bool(info.get("compat_profile_resolved", False))
        compat_camera = str(info.get("compat_camera_profile", "workspace_default") or "workspace_default")
        compat_fallback = bool(info.get("compat_fallback_defaults", True))
        plugin_id = str(info.get("control_plugin_id", "generic") or "generic")
        plugin_generic = bool(info.get("control_plugin_generic", True))
        plugin_profile_match = bool(info.get("control_plugin_profile_match", False))
        offsets = dict(info.get("joint_offsets", {}) or {})

        _append("overview", f"mode: {mode_val}")
        _append("overview", f"controller: {ctrl_val}")
        _append("overview", f"scenario: {scen_val}")
        _append("overview", f"sim_time_s: {fmt(sim_time_val, '.2f')}")
        _append("overview", f"debug_refresh_hz: {fmt(refresh_hz, '.1f')}")
        _append("overview", f"optimization_running: {opt_running}")

        if opt_running:
            stride_txt = "-"
            try:
                stride_txt = str(int(controller_stride))
            except (TypeError, ValueError):
                pass
            _append("runtime", f"speed_scale_x: {fmt(opt_scale, '.2f')}")
            _append("runtime", f"throughput_target_sim_s_per_wall_s: {fmt(runtime_req_sim_rate, '.2f')}")
            _append("runtime", f"throughput_effective_sim_s_per_wall_s: {fmt(runtime_eff_sim_rate, '.2f')}")
            _append("runtime", f"runtime_efficiency_pct: {fmt(runtime_efficiency_pct, '.1f')}")
            _append("runtime", f"runtime_wall_seconds_per_sim_second: {fmt(runtime_wall_per_sim, '.3f')}")
            _append("runtime", f"mujoco_batches_per_wall_second: {fmt(mujoco_batches_per_wall_s, '.1f')}")
            _append("runtime", f"mujoco_substeps_per_wall_second: {fmt(mujoco_substeps_per_wall_s, '.0f')}")
            _append("runtime", f"controller_stride: {stride_txt}")
            _append("runtime", f"controller_effective_rate_hz: {fmt(controller_effective_rate_hz, '.2f')}")
            _append("runtime", f"controller_target_rate_hz: {fmt(controller_sampling_rate_hz, '.2f')}")
            _append("runtime", f"controller_update_lag_ratio: {fmt(controller_update_lag_ratio, '.2f')}")
            _append("runtime", f"controller_period_error_pct: {fmt(controller_period_error_pct, '.2f')}")
            _append("runtime", f"controller_period_quality_pct: {fmt(controller_period_quality_pct, '.1f')}")
        else:
            _append("runtime", "optimization_runtime: idle")

        _append("runtime", f"runtime_loop_rate_hz: {fmt(runtime_loop_hz, '.1f')}")
        _append("runtime", f"runtime_loop_ms: {fmt(runtime_loop_ms, '.2f')}")
        _append("runtime", f"runtime_compute_util_pct: {fmt(runtime_compute_util, '.1f')}")
        _append("runtime", f"runtime_sleep_share_pct: {fmt(runtime_sleep_share, '.1f')}")
        if runtime_top_stage != "-":
            _append("runtime", f"runtime_top_stage: {runtime_top_stage} ({fmt(runtime_top_stage_share, '.1f')}% loop share)")

        _append("force_sensors", f"target_force_n: {tgt:.3f}")
        _append("force_sensors", f"filtered_force_n: {smart:.3f}")
        _append("force_sensors", f"raw_aggregate_force_n: {raw_agg:.3f}")
        _append("force_sensors", f"raw_peak_force_n: {raw_peak:.3f}")
        _append("force_sensors", f"ideal_force_n: {ideal:.3f}")
        _append("force_sensors", f"grip_command: {grip_cmd:.4f}")
        _append("force_sensors", f"position_target: {ptarget:.4f}")
        _append("force_sensors", f"force_location_active: {force_loc_has_est}")
        _append("force_sensors", f"force_location_complex_channels: {force_loc_complex_channels}")

        if tactile_force_map:
            pairs = []
            for key, value in sorted(tactile_force_map.items()):
                try:
                    pairs.append((str(key), float(value)))
                except (TypeError, ValueError):
                    continue

            def _is_left_tip(name):
                lower = str(name).lower()
                return ("tactile_left_tip" in lower) or ("left" in lower and "tip" in lower)

            def _is_right_tip(name):
                lower = str(name).lower()
                return ("tactile_right_tip" in lower) or ("right" in lower and "tip" in lower)

            left_pair = next((item for item in pairs if _is_left_tip(item[0])), None)
            right_pair = next((item for item in pairs if _is_right_tip(item[0])), None)
            _append("force_sensors", f"tactile_channel_count: {len(pairs)}")
            if left_pair is not None:
                _append("force_sensors", f"tactile_left_tip_force_n: {left_pair[1]:.3f}")
            if right_pair is not None:
                _append("force_sensors", f"tactile_right_tip_force_n: {right_pair[1]:.3f}")

            shown_keys = set()
            if left_pair is not None:
                shown_keys.add(left_pair[0])
            if right_pair is not None:
                shown_keys.add(right_pair[0])
            extras = [f"{k}={v:.3f}" for k, v in pairs if k not in shown_keys]
            for idx, item in enumerate(extras[:4], start=1):
                _append("force_sensors", f"tactile_extra_{idx}: {item}")
        else:
            _append("force_sensors", f"tactile_channel_count: {len(tactile_channels)}")

        signal_count = len(signal_summaries)
        _append("force_sensors", f"torque_channel_count: {len(torque_channels)}")
        _append("force_sensors", f"signal_vector_count: {signal_count}")
        if signal_count:
            for idx, (key, value) in enumerate(list(sorted(signal_summaries.items()))[:4], start=1):
                if not isinstance(value, dict):
                    continue
                _append(
                    "force_sensors",
                    f"signal_preview_{idx}: {key} dim={int(value.get('dim', 0))} l2={float(value.get('l2', 0.0)):.3f}",
                )

        if ctrl_val == "MPC":
            mpc_h_state = info.get("mpc_horizon_state", None)
            mpc_h_active = info.get("mpc_horizon_active", None)
            mpc_q_state = info.get("mpc_q_state", None)
            mpc_q_active = info.get("mpc_q_active", None)
            mpc_q_solver = info.get("mpc_q_solver", None)
            mpc_r_state = info.get("mpc_r_state", None)
            mpc_r_active = info.get("mpc_r_active", None)
            mpc_r_solver = info.get("mpc_r_solver", None)
            mpc_lf_state = info.get("mpc_lf_state", None)
            mpc_lf_active = info.get("mpc_lf_active", None)
            mpc_ld_state = info.get("mpc_ld_state", None)
            mpc_ld_active = info.get("mpc_ld_active", None)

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

            _append("control", f"mpc_horizon_state: {h_state_txt}")
            _append("control", f"mpc_horizon_active: {h_active_txt}")
            _append("control", f"mpc_q_state: {fmt(mpc_q_state, '.4g')}")
            _append("control", f"mpc_q_active: {fmt(mpc_q_active, '.4g')}")
            _append("control", f"mpc_q_solver: {fmt(mpc_q_solver, '.4g')}")
            _append("control", f"mpc_r_state: {fmt(mpc_r_state, '.6g')}")
            _append("control", f"mpc_r_active: {fmt(mpc_r_active, '.6g')}")
            _append("control", f"mpc_r_solver: {fmt(mpc_r_solver, '.6g')}")
            _append("control", f"mpc_lf_state: {fmt(mpc_lf_state, '.3f')}")
            _append("control", f"mpc_lf_active: {fmt(mpc_lf_active, '.3f')}")
            _append("control", f"mpc_ld_state: {fmt(mpc_ld_state, '.4f')}")
            _append("control", f"mpc_ld_active: {fmt(mpc_ld_active, '.4f')}")
        else:
            _append("control", f"controller_mode_detail: {ctrl_val} controller active")

        _append("compatibility", f"compat_profile: {compat_profile}")
        _append("compatibility", f"compat_resolved: {compat_resolved}")
        _append("compatibility", f"compat_camera_profile: {compat_camera}")
        _append("compatibility", f"compat_fallback_defaults: {compat_fallback}")
        _append("compatibility", f"control_plugin_id: {plugin_id}")
        _append("compatibility", f"control_plugin_generic: {plugin_generic}")
        _append("compatibility", f"control_plugin_profile_match: {plugin_profile_match}")

        if offsets:
            for key, value in sorted(offsets.items()):
                _append("offsets", f"offset_{key}: {_to_float(value, 0.0):+.5f}")
        else:
            _append("offsets", "offsets: -")

        return rows_by_group

    @staticmethod
    def _build_debug_panel_rows(debug_info, refresh_hz=0.0):
        grouped = UIPlottingMixin._build_debug_panel_group_rows(debug_info, refresh_hz=refresh_hz)
        flattened = []
        for group_key in list(getattr(UIPlottingMixin, "_DEBUG_PANEL_GROUP_ORDER", ()) or ()):
            flattened.extend(list(grouped.get(group_key, []) or []))
        return flattened

    def _update_debug_panel(self, debug_info):
        refresh_hz = float(getattr(self, "_debug_panel_last_refresh_hz", self._debug_panel_refresh_hz()))
        rows_by_group = self._build_debug_panel_group_rows(debug_info, refresh_hz=refresh_hz)
        for group_key in list(getattr(self, "_DEBUG_PANEL_GROUP_ORDER", ()) or ()):
            self._set_debug_group_rows(group_key, rows_by_group.get(group_key, []))

    def _clear_plot_series(self):
        empty_xy = [[], []]
        for tag in (
            "s_target",
            "s_force_filt",
            "s_force_raw_agg",
            "s_force_raw_peak",
            "s_force_ideal",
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
        ):
            if dpg.does_item_exist(tag):
                dpg.set_value(tag, empty_xy)

        for tag in ("s_force_loc_geom",):
            if dpg.does_item_exist(tag):
                dpg.set_value(tag, empty_xy)

        for tag in getattr(self, "dynamic_force_loc_tags", {}).values():
            if dpg.does_item_exist(tag):
                dpg.set_value(tag, empty_xy)
        for tag in getattr(self, "dynamic_force_loc_trail_tags", {}).values():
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
                    channel_name: {
                        key: list(buf)
                        for key, buf in (channel_buffers or {}).items()
                    }
                    for channel_name, channel_buffers in (
                        getattr(self.state, "plot_data_force_loc_channels", {}) or {}
                    ).items()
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
                "target_force_full_time": list(self.state.plot_data_target_force_full_time),
                "target_force_full_value": list(self.state.plot_data_target_force_full_value),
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
