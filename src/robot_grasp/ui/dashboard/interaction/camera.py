"""Runtime module for robot_grasp.ui.dashboard.interaction.camera.

Role in runtime architecture:
    Implements dashboard interaction, layout, persistence, and visualization adapters.
Key collaborators:
    - `robot_grasp.config.paths.ROOT_DIR`
    - `robot_grasp.config.runtime_logging.log_event`
Invariants and safety constraints:
    - Preserve lock-safe SharedState access boundaries between UI and physics threads.
    - Keep runtime state transitions explicit and deterministic across reset/start/stop operations.
"""

import logging

import dearpygui.dearpygui as dpg
import numpy as np

from robot_grasp.config.runtime_logging import log_event

logger = logging.getLogger(__name__)


class UICameraMixin:
    """Provide mouse-based camera orbit, zoom, and pan controls for the simulation preview.

    This mixin handles shift+drag (orbit), ctrl+drag (zoom), and ctrl+shift+drag (vertical pan)
    gestures over the camera panel. It also registers keyboard shortcuts for pause/resume and reset.
    """

    def _sync_camera_controls(self) -> None:
        """Sync DearPyGui camera control widgets to match SharedState camera values."""
        if dpg.does_item_exist("ui_camera_mode"):
            dpg.set_value("ui_camera_mode", self.state.camera_mode)
        if dpg.does_item_exist("ui_camera_azimuth"):
            dpg.set_value("ui_camera_azimuth", self.state.camera_azimuth)
        if dpg.does_item_exist("ui_camera_elevation"):
            dpg.set_value("ui_camera_elevation", self.state.camera_elevation)
        if dpg.does_item_exist("ui_camera_distance"):
            dpg.set_value("ui_camera_distance", self.state.camera_distance)
        if dpg.does_item_exist("ui_camera_lookat_x"):
            dpg.set_value("ui_camera_lookat_x", self.state.camera_lookat_x)
        if dpg.does_item_exist("ui_camera_lookat_y"):
            dpg.set_value("ui_camera_lookat_y", self.state.camera_lookat_y)
        if dpg.does_item_exist("ui_camera_lookat_z"):
            dpg.set_value("ui_camera_lookat_z", self.state.camera_lookat_z)

    @staticmethod
    def _is_ctrl_down() -> bool:
        """Return True if any Ctrl key is currently pressed."""
        key_names = ["mvKey_Control", "mvKey_LControl", "mvKey_RControl"]
        for key_name in key_names:
            if hasattr(dpg, key_name):
                try:
                    if dpg.is_key_down(getattr(dpg, key_name)):
                        return True
                except (SystemError, RuntimeError):
                    log_event(logger, logging.DEBUG, "key_query_failed", "DPG key state query failed", key_name=str(key_name))
                    continue
        return False

    @staticmethod
    def _is_shift_down() -> bool:
        """Return True if any Shift key is currently pressed."""
        key_names = ["mvKey_Shift", "mvKey_LShift", "mvKey_RShift"]
        for key_name in key_names:
            if hasattr(dpg, key_name):
                try:
                    if dpg.is_key_down(getattr(dpg, key_name)):
                        return True
                except (SystemError, RuntimeError):
                    log_event(logger, logging.DEBUG, "key_query_failed", "DPG key state query failed", key_name=str(key_name))
                    continue
        return False

    def _is_camera_hovered_or_active(self) -> bool:
        """Return True if the mouse is over the camera panel or a drag is active."""
        target_tag = self.camera_panel_tag if dpg.does_item_exist(self.camera_panel_tag) else self.camera_image_tag
        if not dpg.does_item_exist(target_tag):
            return False

        try:
            if dpg.is_item_hovered(target_tag):
                return True
        except (SystemError, RuntimeError):
            log_event(logger, logging.DEBUG, "hover_query_failed", "DPG hover query failed", tag=str(target_tag))

        try:
            mx, my = dpg.get_mouse_pos(local=False)
            x0, y0 = dpg.get_item_rect_min(target_tag)
            x1, y1 = dpg.get_item_rect_max(target_tag)
            return (x0 <= mx <= x1) and (y0 <= my <= y1)
        except (SystemError, RuntimeError, KeyError):
            log_event(logger, logging.DEBUG, "rect_query_failed", "DPG mouse/rect query failed for camera bounds check", tag=str(target_tag))
            return False

    def _poll_camera_orbit(self) -> None:
        """Poll modifier key state and apply camera orbit, zoom, or pan based on mouse drag delta."""
        if not dpg.does_item_exist(self.camera_image_tag):
            self._camera_drag_active = False
            self._camera_last_mouse_pos = None
            return

        ctrl_down = self._is_ctrl_down()
        shift_down = self._is_shift_down()
        over_cam = self._is_camera_hovered_or_active()

        if not (shift_down or ctrl_down):
            self._camera_drag_active = False
            self._camera_last_mouse_pos = None
            return

        if (not over_cam) and (not self._camera_drag_active):
            self._camera_last_mouse_pos = None
            return

        mouse_pos = dpg.get_mouse_pos(local=False)
        if self._camera_last_mouse_pos is None:
            self._camera_last_mouse_pos = mouse_pos
            self._camera_drag_active = True
            return

        ddx = float(mouse_pos[0] - self._camera_last_mouse_pos[0])
        ddy = float(mouse_pos[1] - self._camera_last_mouse_pos[1])
        self._camera_last_mouse_pos = mouse_pos
        self._camera_drag_active = True

        if ctrl_down and shift_down:
            self._apply_camera_vertical_drag_delta(ddy)
        elif ctrl_down:
            self._apply_camera_zoom_drag_delta(ddy)
        else:
            self._apply_camera_orbit_delta(ddx, ddy)

    def _apply_camera_orbit_delta(self, ddx: float, ddy: float) -> None:
        """Apply horizontal and vertical drag deltas to camera azimuth and elevation."""
        if abs(ddx) < 1e-9 and abs(ddy) < 1e-9:
            return
        orbit_sensitivity = 0.25
        with self.state.lock:
            self.state.camera_mode = "free"
            self.state.camera_azimuth = float(self.state.camera_azimuth - ddx * orbit_sensitivity)
            self.state.camera_elevation = float(np.clip(self.state.camera_elevation - ddy * orbit_sensitivity, -89.0, 89.0))
        self._sync_camera_controls()

    def _apply_camera_zoom_drag_delta(self, ddy: float) -> None:
        """Apply vertical drag delta to camera distance (zoom)."""
        if abs(ddy) < 1e-9:
            return
        zoom_drag_sensitivity = 0.005
        with self.state.lock:
            self.state.camera_mode = "free"
            self.state.camera_distance = float(np.clip(self.state.camera_distance + (ddy * zoom_drag_sensitivity), 0.05, 6.0))
        self._sync_camera_controls()

    def _apply_camera_vertical_drag_delta(self, ddy: float) -> None:
        """Apply vertical drag delta to camera lookat z-coordinate (vertical pan)."""
        if abs(ddy) < 1e-9:
            return
        vertical_drag_sensitivity = 0.004
        with self.state.lock:
            self.state.camera_mode = "free"
            self.state.camera_lookat_z = float(np.clip(self.state.camera_lookat_z - (ddy * vertical_drag_sensitivity), -2.0, 2.0))
        self._sync_camera_controls()

    def _on_camera_mouse_move(self, sender: int, app_data: object) -> None:
        """Handle mouse move event by polling camera orbit state."""
        self._poll_camera_orbit()

    def _on_camera_mouse_wheel(self, sender: int, app_data: float) -> None:
        """Handle mouse wheel event to adjust camera zoom or vertical pan."""
        if not dpg.does_item_exist(self.camera_image_tag):
            return
        if not self._is_camera_hovered_or_active():
            return

        wheel_delta = float(app_data)
        if abs(wheel_delta) < 1e-9:
            return

        effective_delta = float(np.sign(wheel_delta) * max(abs(wheel_delta), 0.6))
        zoom_step = 0.16
        vertical_step = 0.06
        ctrl_pressed = self._is_ctrl_down()

        with self.state.lock:
            self.state.camera_mode = "free"
            if ctrl_pressed:
                self.state.camera_lookat_z = float(np.clip(self.state.camera_lookat_z + (effective_delta * vertical_step), -2.0, 2.0))
            else:
                self.state.camera_distance = float(np.clip(self.state.camera_distance - (effective_delta * zoom_step), 0.05, 6.0))
        self._sync_camera_controls()

    def _on_shortcut_pause(self, sender: int, app_data: object) -> None:
        """Handle Ctrl+P shortcut to toggle simulation pause/resume."""
        if not self._is_ctrl_down():
            return
        with self.state.lock:
            self.state.mode = "run" if self.state.mode == "pause" else "pause"
        self._sync_pause_button_label()

    def _on_shortcut_reset(self, sender: int, app_data: object) -> None:
        """Handle Ctrl+R shortcut to trigger simulation reset."""
        if not self._is_ctrl_down():
            return
        self._trigger_reset()
