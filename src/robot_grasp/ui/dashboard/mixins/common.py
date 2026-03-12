import dearpygui.dearpygui as dpg
import re

from robot_grasp.config.system.paths import ASSETS_DIR


class UICommonMixin:
    @staticmethod
    def discover_xmls() -> list[str]:
        """Discover user-selectable XML assets under the project assets directory."""

        xmls: list[str] = []
        for xml_path in ASSETS_DIR.rglob("*.xml"):
            rel_path = xml_path.relative_to(ASSETS_DIR).as_posix()
            if rel_path.startswith("mujoco_menagerie/"):
                continue
            xmls.append(rel_path)
        xmls.sort()
        return xmls

    @staticmethod
    def _safe_tag(name):
        return re.sub(r"[^a-zA-Z0-9_]", "_", name)

    @staticmethod
    def _aligned_xy(t_arr, y_arr):
        n = min(len(t_arr), len(y_arr))
        if n <= 0:
            return [], []
        return t_arr[-n:], y_arr[-n:]

    @staticmethod
    def _set_ui_value_if_exists(tag, value):
        if dpg.does_item_exist(tag):
            dpg.set_value(tag, value)

    @staticmethod
    def _set_ui_visibility_if_exists(tag, show):
        if dpg.does_item_exist(tag):
            dpg.configure_item(tag, show=bool(show))

    @staticmethod
    def _compute_ylim(values, auto_mode, manual_min, manual_max, pad_ratio=0.1):
        if not auto_mode:
            lo = float(manual_min)
            hi = float(manual_max)
            if hi <= lo:
                hi = lo + 1.0
            return lo, hi

        if not values:
            lo = float(manual_min)
            hi = float(manual_max)
            if hi <= lo:
                hi = lo + 1.0
            return lo, hi

        lo = float(min(values))
        hi = float(max(values))
        span = hi - lo
        if span < 1e-6:
            span = max(abs(hi), 1.0) * 0.2
            lo -= span
            hi += span
        else:
            pad = span * pad_ratio
            lo -= pad
            hi += pad

        top_headroom = max(0.3, span * 0.05)
        hi += top_headroom
        return lo, hi

    @staticmethod
    def _compute_x_limits(last_t, plot_cfg):
        if plot_cfg["full_history"]:
            x_pad = max(0.2, min(1.5, 0.02 * max(1.0, last_t)))
            return 0.0, last_t + x_pad

        t_window = max(1.0, plot_cfg["time_window"])
        x_pad = min(1.0, 0.08 * t_window)
        return max(0.0, last_t - t_window), last_t + x_pad
