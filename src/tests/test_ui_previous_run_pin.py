import unittest

from robot_grasp.ui.dashboard.mixins.controls import UIControlsMixin


class _DummyControls(UIControlsMixin):
    def __init__(self):
        self.pin_previous_run_mode = False
        self.pin_previous_run_button_tag = "ui_btn_pin_previous_run"
        self.previous_run_snapshot = None
        self._last_plotted_t = 123.0
        self.visible = {}
        self.capture_calls = 0

    def _set_ui_visibility_if_exists(self, tag, show):
        self.visible[str(tag)] = bool(show)

    def _set_ui_value_if_exists(self, tag, value):
        return None

    def _capture_previous_run_snapshot(self):
        self.capture_calls += 1
        self.previous_run_snapshot = {"time": [0.0, 0.1]}


class TestUIPreviousRunPin(unittest.TestCase):
    def test_toggle_pin_mode_shows_capture_button(self):
        ui = _DummyControls()

        ui._toggle_pin_previous_run_mode(app_data=True)

        self.assertTrue(ui.pin_previous_run_mode)
        self.assertTrue(ui.visible.get("ui_btn_pin_previous_run"))

    def test_pin_current_run_sets_snapshot_and_refreshes_plot_state(self):
        ui = _DummyControls()

        ui._pin_current_run_as_previous()

        self.assertEqual(ui.capture_calls, 1)
        self.assertIsInstance(ui.previous_run_snapshot, dict)
        self.assertIsNone(ui._last_plotted_t)


if __name__ == "__main__":
    unittest.main()
