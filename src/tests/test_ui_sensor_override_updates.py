import threading
import unittest

from robot_grasp.ui.dashboard.mixins.controls import UIControlsMixin


class _DummyState:
    def __init__(self):
        self.lock = threading.Lock()
        self.xml_file = "pincer/two_finger/pincer_lifting.xml"
        self.sensor_sync_all_tips = True
        self.sensor_model_overrides = {
            "tactile_left_tip": {"model": "N1", "channel": 0},
            "tactile_right_tip": {"model": "N1", "channel": 0},
        }
        self.save_sensor_preferences_calls = 0

    def save_sensor_preferences(self):
        self.save_sensor_preferences_calls += 1
        return True


class _DummyControls(UIControlsMixin):
    def __init__(self, state):
        self.state = state
        self.sensor_row_tags = {}
        self.sync_calls = 0
        self.reset_calls = 0

    def _sync_sensor_config_controls(self, xml_rel_path=None, reset_values=False):
        self.sync_calls += 1

    def _request_full_env_reset(self, preserve_camera=True):
        self.reset_calls += 1


class TestUISensorOverrideUpdates(unittest.TestCase):
    def test_same_family_selection_skips_persistence_and_reset(self):
        ui = _DummyControls(_DummyState())

        ui._set_sensor_model_override(None, "N1", "tactile_left_tip")

        self.assertEqual(ui.state.save_sensor_preferences_calls, 0)
        self.assertEqual(ui.sync_calls, 0)
        self.assertEqual(ui.reset_calls, 0)

    def test_family_change_updates_synced_tips_once(self):
        ui = _DummyControls(_DummyState())

        ui._set_sensor_model_override(None, "A2", "tactile_left_tip")

        self.assertEqual(ui.state.save_sensor_preferences_calls, 1)
        self.assertEqual(ui.sync_calls, 1)
        self.assertEqual(ui.reset_calls, 1)
        self.assertEqual(str(ui.state.sensor_model_overrides["tactile_left_tip"].get("model")), "A2")
        self.assertEqual(str(ui.state.sensor_model_overrides["tactile_right_tip"].get("model")), "A2")

    def test_same_channel_selection_skips_persistence_and_reset(self):
        ui = _DummyControls(_DummyState())

        ui._set_sensor_channel_override(None, "0", "tactile_left_tip")

        self.assertEqual(ui.state.save_sensor_preferences_calls, 0)
        self.assertEqual(ui.sync_calls, 0)
        self.assertEqual(ui.reset_calls, 0)

    def test_channel_change_updates_synced_tips_once(self):
        ui = _DummyControls(_DummyState())

        ui._set_sensor_channel_override(None, "3", "tactile_left_tip")

        self.assertEqual(ui.state.save_sensor_preferences_calls, 1)
        self.assertEqual(ui.sync_calls, 1)
        self.assertEqual(ui.reset_calls, 1)
        self.assertEqual(int(ui.state.sensor_model_overrides["tactile_left_tip"].get("channel")), 3)
        self.assertEqual(int(ui.state.sensor_model_overrides["tactile_right_tip"].get("channel")), 3)

    def test_same_tip_backend_selection_skips_persistence_and_reset(self):
        ui = _DummyControls(_DummyState())

        ui._set_sensor_tip_body_override(None, "flexcomp", "tactile_left_tip")

        self.assertEqual(ui.state.save_sensor_preferences_calls, 0)
        self.assertEqual(ui.sync_calls, 0)
        self.assertEqual(ui.reset_calls, 0)

    def test_tip_backend_change_updates_synced_tips_once(self):
        ui = _DummyControls(_DummyState())

        ui._set_sensor_tip_body_override(None, "basic_soft", "tactile_left_tip")

        self.assertEqual(ui.state.save_sensor_preferences_calls, 1)
        self.assertEqual(ui.sync_calls, 1)
        self.assertEqual(ui.reset_calls, 1)
        self.assertEqual(str(ui.state.sensor_model_overrides["tactile_left_tip"].get("tip_body")), "basic_soft")
        self.assertEqual(str(ui.state.sensor_model_overrides["tactile_right_tip"].get("tip_body")), "basic_soft")


if __name__ == "__main__":
    unittest.main()
