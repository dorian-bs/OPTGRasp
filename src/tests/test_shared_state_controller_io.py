import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from robot_grasp.ui.runtime.shared import state as shared_state_module
from robot_grasp.ui.runtime.shared import SharedState


class TestSharedStateControllerIO(unittest.TestCase):
    def test_save_and_load_controller_profile_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            cfg_dir = Path(tmp_dir)
            with mock.patch.object(shared_state_module, "CONTROLLER_CONFIG_DIR", cfg_dir):
                state = SharedState()
                state.save_name = "unit_test_profile"
                state.controller_type = "MPC"
                state.control_mode = "Position"
                state.force_command_mode = "Open-loop"
                state.target_force = 2.3
                state.position_target = 0.11
                state.xml_control_values = {
                    "cmd_lift": 0.05,
                    "cmd_left_j1": -0.2,
                }
                state.pid_kp = 0.123
                state.mpc_horizon = 7
                state.sensor_saturation_limits_enabled = False
                state.controller_input_filter_enabled = False
                state.controller_input_filter_alpha = 0.73
                state.controller_sampling_rate_hz = 120.0
                state.pid_controller_input_filter_alpha = 0.2
                state.mpc_controller_input_filter_alpha = 0.8
                state.pid_controller_sampling_rate_hz = 75.0
                state.mpc_controller_sampling_rate_hz = 50.0
                state.scenario_id = "lift_cycle"
                state.force_auto_ylim = False
                state.force_y_min = -2.5
                state.force_y_max = 8.25

                state.save_controller()

                saved_path = cfg_dir / "unit_test_profile.json"
                self.assertTrue(saved_path.exists())

                all_configs = state.get_saved_configs()
                self.assertIn("unit_test_profile.json", all_configs)

                state.controller_type = "PID"
                state.control_mode = "Force"
                state.force_command_mode = "Closed-loop"
                state.target_force = -1.0
                state.position_target = -0.4
                state.xml_control_values = {}
                state.pid_kp = 0.0
                state.mpc_horizon = 4
                state.sensor_saturation_limits_enabled = True
                state.controller_input_filter_enabled = True
                state.controller_input_filter_alpha = 0.2
                state.controller_sampling_rate_hz = 50.0
                state.pid_controller_input_filter_alpha = 0.4
                state.mpc_controller_input_filter_alpha = 0.6
                state.pid_controller_sampling_rate_hz = 30.0
                state.mpc_controller_sampling_rate_hz = 40.0
                state.scenario_id = "manual_hold"
                state.force_auto_ylim = True
                state.force_y_min = -1.0
                state.force_y_max = 1.0

                state.load_controller("unit_test_profile")

                self.assertEqual(state.controller_type, "MPC")
                self.assertEqual(state.control_mode, "Position")
                self.assertEqual(state.force_command_mode, "Closed-loop")
                self.assertAlmostEqual(state.target_force, 2.3)
                self.assertAlmostEqual(state.position_target, 0.11)
                self.assertAlmostEqual(state.xml_control_values["cmd_lift"], 0.05)
                self.assertAlmostEqual(state.xml_control_values["cmd_left_j1"], -0.2)
                self.assertAlmostEqual(state.pid_kp, 0.123)
                self.assertEqual(state.mpc_horizon, 7)
                self.assertFalse(state.sensor_saturation_limits_enabled)
                self.assertFalse(state.controller_input_filter_enabled)
                self.assertAlmostEqual(state.controller_input_filter_alpha, 0.8)
                self.assertAlmostEqual(state.controller_sampling_rate_hz, 50.0)
                self.assertAlmostEqual(state.pid_controller_input_filter_alpha, 0.2)
                self.assertAlmostEqual(state.mpc_controller_input_filter_alpha, 0.8)
                self.assertAlmostEqual(state.pid_controller_sampling_rate_hz, 75.0)
                self.assertAlmostEqual(state.mpc_controller_sampling_rate_hz, 50.0)
                self.assertEqual(state.scenario_id, "lift_cycle")
                self.assertFalse(state.force_auto_ylim)
                self.assertAlmostEqual(state.force_y_min, -2.5)
                self.assertAlmostEqual(state.force_y_max, 8.25)

                last_profile_path = cfg_dir / ".last_profile.json"
                self.assertTrue(last_profile_path.exists())
                with open(last_profile_path, "r", encoding="utf-8") as handle:
                    payload = json.load(handle)
                self.assertEqual(payload.get("last_profile"), "unit_test_profile.json")

    def test_set_and_get_last_used_xml(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            cfg_dir = Path(tmp_dir)
            with mock.patch.object(shared_state_module, "CONTROLLER_CONFIG_DIR", cfg_dir):
                state = SharedState()
                state.set_last_used_xml("pincer/pincer_hanging.xml")
                self.assertEqual(SharedState.get_last_used_xml(), "pincer/pincer_hanging.xml")

    def test_sensor_preferences_persist_controller_type(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            cfg_dir = Path(tmp_dir)
            with mock.patch.object(shared_state_module, "CONTROLLER_CONFIG_DIR", cfg_dir):
                state = SharedState()
                state.controller_type = "PID"
                state.save_sensor_preferences()

                reloaded = SharedState()
                self.assertEqual(reloaded.controller_type, "PID")

    def test_sensor_preferences_ignore_invalid_controller_type(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            cfg_dir = Path(tmp_dir)
            prefs_path = cfg_dir / ".ui_sensor_preferences.json"
            cfg_dir.mkdir(parents=True, exist_ok=True)
            payload = {
                "schema_version": 1,
                "controller_type": "NOT_A_REAL_CONTROLLER",
            }
            with open(prefs_path, "w", encoding="utf-8") as handle:
                json.dump(payload, handle)

            with mock.patch.object(shared_state_module, "CONTROLLER_CONFIG_DIR", cfg_dir):
                state = SharedState()
                self.assertEqual(state.controller_type, shared_state_module.ui_defaults.DEFAULT_CONTROLLER_TYPE)

    def test_legacy_profile_missing_mpc_ld_uses_stable_default(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            cfg_dir = Path(tmp_dir)
            legacy_profile = {
                "controller_type": "MPC",
                "control_mode": "Force",
                "target_force": 2.0,
                "mpc_q": 150.0,
                "mpc_r": 2.0,
                "mpc_lf": 0.3,
            }
            with open(cfg_dir / "legacy_profile.json", "w", encoding="utf-8") as handle:
                json.dump(legacy_profile, handle)

            with mock.patch.object(shared_state_module, "CONTROLLER_CONFIG_DIR", cfg_dir):
                state = SharedState()
                state.load_controller("legacy_profile")
                self.assertEqual(state.controller_type, "MPC")
                self.assertAlmostEqual(state.mpc_ld, 0.1)

    def test_setup_recipe_save_and_load_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            cfg_dir = Path(tmp_dir)
            with mock.patch.object(shared_state_module, "CONTROLLER_CONFIG_DIR", cfg_dir):
                state = SharedState()
                payload = {
                    "pieces": {
                        "xml_map": {"xml_file": "pincer/pincer_hanging.xml"},
                        "scenario": {"scenario_id": "manual_hold"},
                        "controller_profile": {"profile_name": "default_config.json"},
                        "control": {"control_mode": "Position"},
                    }
                }

                saved = state.save_setup_recipe("bench_setup", payload)
                self.assertTrue(saved)

                recipes = SharedState.get_saved_setup_recipes()
                self.assertIn("bench_setup.json", recipes)

                loaded = SharedState.load_setup_recipe("bench_setup")
                self.assertIsInstance(loaded, dict)
                self.assertEqual(loaded.get("recipe_name"), "bench_setup")
                self.assertIn("pieces", loaded)

                self.assertEqual(SharedState.get_last_used_setup_recipe(), "bench_setup.json")

    def test_protected_setup_recipe_cannot_be_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            cfg_dir = Path(tmp_dir)
            with mock.patch.object(shared_state_module, "CONTROLLER_CONFIG_DIR", cfg_dir):
                state = SharedState()
                payload = {"pieces": {"xml_map": {"xml_file": "pincer/pincer_hanging.xml"}}}
                saved = state.save_setup_recipe("default_setup_recipe", payload)
                self.assertFalse(saved)

                protected_path = cfg_dir / "setup_recipes" / "default_setup_recipe.json"
                self.assertFalse(protected_path.exists())

    def test_setup_recipe_delete_respects_protection(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            cfg_dir = Path(tmp_dir)
            setup_dir = cfg_dir / "setup_recipes"
            setup_dir.mkdir(parents=True, exist_ok=True)

            protected = setup_dir / "default_setup_recipe.json"
            deletable = setup_dir / "bench_setup.json"
            protected.write_text("{}", encoding="utf-8")
            deletable.write_text("{}", encoding="utf-8")

            with mock.patch.object(shared_state_module, "CONTROLLER_CONFIG_DIR", cfg_dir):
                state = SharedState()
                self.assertFalse(state.delete_setup_recipe("default_setup_recipe"))
                self.assertTrue(protected.exists())

                self.assertTrue(state.delete_setup_recipe("bench_setup"))
                self.assertFalse(deletable.exists())

    def test_controller_delete_respects_protection(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            cfg_dir = Path(tmp_dir)
            protected = cfg_dir / "default_config.json"
            deletable = cfg_dir / "bench_controller.json"
            protected.write_text("{}", encoding="utf-8")
            deletable.write_text("{}", encoding="utf-8")

            with mock.patch.object(shared_state_module, "CONTROLLER_CONFIG_DIR", cfg_dir):
                state = SharedState()
                self.assertFalse(state.delete_controller("default_config"))
                self.assertTrue(protected.exists())

                self.assertTrue(state.delete_controller("bench_controller"))
                self.assertFalse(deletable.exists())


if __name__ == "__main__":
    unittest.main()
