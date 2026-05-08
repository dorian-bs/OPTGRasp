"""Regression and contract coverage for tests.test_shared_state_controller_io.

Role in runtime architecture:
    Verifies deterministic behavior and regression contracts for runtime-critical modules.
Key collaborators:
    - `robot_grasp.ui.runtime.shared.state`
    - `robot_grasp.ui.runtime.shared.SharedState`
Invariants and safety constraints:
    - Tests should encode deterministic and realism-critical contracts as explicit assertions.
    - Avoid brittle checks that depend on nondeterministic ordering or timing side effects.
"""

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from robot_grasp.ui.runtime.shared import state as shared_state_module
from robot_grasp.ui.runtime.shared import SharedState
from robot_grasp.ui.runtime.shared.state import (
    PhysicsStateSnapshot,
    _FIELD_REGISTRY,
    _FIELD_OWNERSHIP_CATEGORIES,
)
import robot_grasp.ui.runtime.shared.defaults as ui_defaults


class TestSharedStateControllerIO(unittest.TestCase):
    """Validate cross-thread state read/write contracts for controller parameters."""
    def test_save_and_load_controller_profile_round_trip(self):
        """Validate save and load controller profile round trip."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            cfg_dir = Path(tmp_dir)
            with mock.patch.object(shared_state_module, "RUNTIME_PERSISTENCE_DIR", cfg_dir):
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
                state.pre_contact_velocity_scale = 1.37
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
                state.pre_contact_velocity_scale = 0.5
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
                self.assertAlmostEqual(state.pre_contact_velocity_scale, 1.37)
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
        """Validate set and get last used xml."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            cfg_dir = Path(tmp_dir)
            with mock.patch.object(shared_state_module, "RUNTIME_PERSISTENCE_DIR", cfg_dir):
                state = SharedState()
                state.set_last_used_xml("pincer/pincer_hanging.xml")
                self.assertEqual(SharedState.get_last_used_xml(), "pincer/pincer_hanging.xml")

    def test_save_and_load_controller_profile_preserves_negative_target_force(self):
        """Validate profile round trip preserves signed target-force release intents."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            cfg_dir = Path(tmp_dir)
            with mock.patch.object(shared_state_module, "RUNTIME_PERSISTENCE_DIR", cfg_dir):
                state = SharedState()
                state.save_name = "signed_target_profile"
                state.target_force = -0.7

                state.save_controller()

                state.target_force = 0.4
                state.load_controller("signed_target_profile")

                self.assertAlmostEqual(state.target_force, -0.7)

    def test_sensor_preferences_persist_controller_type(self):
        """Validate sensor preferences persist controller type."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            cfg_dir = Path(tmp_dir)
            with mock.patch.object(shared_state_module, "RUNTIME_PERSISTENCE_DIR", cfg_dir):
                state = SharedState()
                state.controller_type = "PID"
                state.save_sensor_preferences()

                reloaded = SharedState()
                self.assertEqual(reloaded.controller_type, "PID")

    def test_sensor_preferences_ignore_invalid_controller_type(self):
        """Validate sensor preferences ignore invalid controller type."""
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

            with mock.patch.object(shared_state_module, "RUNTIME_PERSISTENCE_DIR", cfg_dir):
                state = SharedState()
                self.assertEqual(state.controller_type, shared_state_module.ui_defaults.DEFAULT_CONTROLLER_TYPE)

    def test_sensor_preferences_store_only_pid_mpc_filter_params(self):
        """Validate sensor preferences store only pid mpc filter params."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            cfg_dir = Path(tmp_dir)
            prefs_path = cfg_dir / ".ui_sensor_preferences.json"
            with mock.patch.object(shared_state_module, "RUNTIME_PERSISTENCE_DIR", cfg_dir):
                state = SharedState()
                state.controller_type = "MPC"
                state.controller_input_filter_enabled = True
                state.controller_input_filter_method = "lpf"
                state.controller_input_filter_alpha = 0.91
                state.controller_input_filter_beta = 0.19
                state.controller_input_filter_gamma = 0.08
                state.pid_controller_input_filter_method = "abg"
                state.mpc_controller_input_filter_method = "lpf"
                state.pid_controller_input_filter_alpha = 0.21
                state.mpc_controller_input_filter_alpha = 0.83
                state.pid_controller_input_filter_beta = 0.06
                state.mpc_controller_input_filter_beta = 0.31
                state.pid_controller_input_filter_gamma = 0.01
                state.mpc_controller_input_filter_gamma = 0.72

                state.save_sensor_preferences()

            with open(prefs_path, "r", encoding="utf-8") as handle:
                payload = json.load(handle)

            self.assertNotIn("controller_input_filter_method", payload)
            self.assertNotIn("controller_input_filter_alpha", payload)
            self.assertNotIn("controller_input_filter_beta", payload)
            self.assertNotIn("controller_input_filter_gamma", payload)
            self.assertEqual(payload.get("pid_controller_input_filter_method"), "abg")
            self.assertEqual(payload.get("mpc_controller_input_filter_method"), "lpf")
            self.assertAlmostEqual(payload.get("pid_controller_input_filter_alpha"), 0.21)
            self.assertAlmostEqual(payload.get("mpc_controller_input_filter_alpha"), 0.83)
            self.assertAlmostEqual(payload.get("pid_controller_input_filter_beta"), 0.06)
            self.assertAlmostEqual(payload.get("mpc_controller_input_filter_beta"), 0.31)
            self.assertAlmostEqual(payload.get("pid_controller_input_filter_gamma"), 0.01)
            self.assertAlmostEqual(payload.get("mpc_controller_input_filter_gamma"), 0.72)
            self.assertNotIn("controller_sampling_rate_hz", payload)

    def test_sensor_preferences_store_component_noise_without_legacy_single_noise_fields(self):
        """Validate sensor preferences store component noise without legacy single noise fields."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            cfg_dir = Path(tmp_dir)
            prefs_path = cfg_dir / ".ui_sensor_preferences.json"
            with mock.patch.object(shared_state_module, "RUNTIME_PERSISTENCE_DIR", cfg_dir):
                state = SharedState()
                state.sensor_noise_master_enabled = True
                state.sensor_noise_white_enabled = True
                state.sensor_noise_white_scale = 0.25
                state.sensor_noise_pink_enabled = True
                state.sensor_noise_pink_scale = 0.75
                state.sensor_noise_quantization_enabled = False
                state.sensor_noise_quantization_scale = 0.1
                state.sensor_noise_impulse_enabled = True
                state.sensor_noise_impulse_scale = 0.4

                state.save_sensor_preferences()

            with open(prefs_path, "r", encoding="utf-8") as handle:
                payload = json.load(handle)

            self.assertNotIn("sensor_noise_type", payload)
            self.assertNotIn("sensor_noise_scale", payload)
            components = dict(payload.get("sensor_noise_components", {}) or {})
            self.assertEqual(set(components.keys()), {"white", "pink", "quantization", "impulse"})
            self.assertTrue(bool(components["white"].get("enabled")))
            self.assertAlmostEqual(float(components["white"].get("scale")), 0.25)
            self.assertTrue(bool(components["pink"].get("enabled")))
            self.assertAlmostEqual(float(components["pink"].get("scale")), 0.75)
            self.assertFalse(bool(components["quantization"].get("enabled")))
            self.assertAlmostEqual(float(components["quantization"].get("scale")), 0.1)
            self.assertTrue(bool(components["impulse"].get("enabled")))
            self.assertAlmostEqual(float(components["impulse"].get("scale")), 0.4)

    def test_sensor_preferences_load_old_payload_without_components_uses_defaults(self):
        """Validate old payloads without sensor_noise_components get defaults."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            cfg_dir = Path(tmp_dir)
            prefs_path = cfg_dir / ".ui_sensor_preferences.json"
            cfg_dir.mkdir(parents=True, exist_ok=True)
            payload = {
                "schema_version": 1,
                "sensor_noise_type": "pink",
                "sensor_noise_scale": 0.66,
            }
            with open(prefs_path, "w", encoding="utf-8") as handle:
                json.dump(payload, handle)

            with mock.patch.object(shared_state_module, "RUNTIME_PERSISTENCE_DIR", cfg_dir):
                state = SharedState()
                # Old single-noise fields are loaded as-is
                self.assertEqual(state.sensor_noise_type, "pink")
                self.assertAlmostEqual(state.sensor_noise_scale, 0.66)
                # But component state stays at defaults (no migration)
                self.assertFalse(bool(state.sensor_noise_pink_enabled))

    def test_sensor_preferences_component_only_payload_derives_legacy_noise_summary(self):
        """Validate sensor preferences component only payload derives legacy noise summary."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            cfg_dir = Path(tmp_dir)
            prefs_path = cfg_dir / ".ui_sensor_preferences.json"
            cfg_dir.mkdir(parents=True, exist_ok=True)
            payload = {
                "schema_version": 1,
                "sensor_noise_components": {
                    "white": {"enabled": True, "scale": 0.2},
                    "pink": {"enabled": True, "scale": 0.9},
                    "quantization": {"enabled": False, "scale": 0.4},
                    "impulse": {"enabled": True, "scale": 0.5},
                },
            }
            with open(prefs_path, "w", encoding="utf-8") as handle:
                json.dump(payload, handle)

            with mock.patch.object(shared_state_module, "RUNTIME_PERSISTENCE_DIR", cfg_dir):
                state = SharedState()
                self.assertEqual(state.sensor_noise_type, "pink")
                self.assertAlmostEqual(state.sensor_noise_scale, 0.9)

    def test_legacy_profile_missing_mpc_ld_uses_stable_default(self):
        """Validate legacy profile missing mpc ld uses stable default."""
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

            with mock.patch.object(shared_state_module, "RUNTIME_PERSISTENCE_DIR", cfg_dir):
                state = SharedState()
                state.load_controller("legacy_profile")
                self.assertEqual(state.controller_type, "MPC")
                self.assertAlmostEqual(state.mpc_ld, 0.1)

    def test_profile_pre_contact_velocity_scale_is_clamped_to_runtime_bounds(self):
        """Validate loaded pre-contact velocity scale remains within runtime bounds."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            cfg_dir = Path(tmp_dir)

            high_profile = {"pre_contact_velocity_scale": 999.0}
            with open(cfg_dir / "high_clamp.json", "w", encoding="utf-8") as handle:
                json.dump(high_profile, handle)

            low_profile = {"pre_contact_velocity_scale": -5.0}
            with open(cfg_dir / "low_clamp.json", "w", encoding="utf-8") as handle:
                json.dump(low_profile, handle)

            with mock.patch.object(shared_state_module, "RUNTIME_PERSISTENCE_DIR", cfg_dir):
                state = SharedState()

                state.load_controller("high_clamp")
                self.assertAlmostEqual(
                    state.pre_contact_velocity_scale,
                    float(ui_defaults.PRE_CONTACT_VELOCITY_SCALE_MAX),
                )

                state.load_controller("low_clamp")
                self.assertAlmostEqual(
                    state.pre_contact_velocity_scale,
                    float(ui_defaults.PRE_CONTACT_VELOCITY_SCALE_MIN),
                )

    def test_setup_recipe_save_and_load_round_trip(self):
        """Validate setup recipe save and load round trip."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            cfg_dir = Path(tmp_dir)
            with mock.patch.object(shared_state_module, "RUNTIME_PERSISTENCE_DIR", cfg_dir):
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
        """Validate protected setup recipe cannot be overwritten."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            cfg_dir = Path(tmp_dir)
            with mock.patch.object(shared_state_module, "RUNTIME_PERSISTENCE_DIR", cfg_dir):
                state = SharedState()
                payload = {"pieces": {"xml_map": {"xml_file": "pincer/pincer_hanging.xml"}}}
                saved = state.save_setup_recipe("default_setup_recipe", payload)
                self.assertFalse(saved)

                protected_path = cfg_dir / "setup_recipes" / "default_setup_recipe.json"
                self.assertFalse(protected_path.exists())

    def test_setup_recipe_delete_respects_protection(self):
        """Validate setup recipe delete respects protection."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            cfg_dir = Path(tmp_dir)
            setup_dir = cfg_dir / "setup_recipes"
            setup_dir.mkdir(parents=True, exist_ok=True)

            protected = setup_dir / "default_setup_recipe.json"
            deletable = setup_dir / "bench_setup.json"
            protected.write_text("{}", encoding="utf-8")
            deletable.write_text("{}", encoding="utf-8")

            with mock.patch.object(shared_state_module, "RUNTIME_PERSISTENCE_DIR", cfg_dir):
                state = SharedState()
                self.assertFalse(state.delete_setup_recipe("default_setup_recipe"))
                self.assertTrue(protected.exists())

                self.assertTrue(state.delete_setup_recipe("bench_setup"))
                self.assertFalse(deletable.exists())

    def test_controller_delete_respects_protection(self):
        """Validate controller delete respects protection."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            cfg_dir = Path(tmp_dir)
            protected = cfg_dir / "default_config.json"
            deletable = cfg_dir / "bench_controller.json"
            protected.write_text("{}", encoding="utf-8")
            deletable.write_text("{}", encoding="utf-8")

            with mock.patch.object(shared_state_module, "RUNTIME_PERSISTENCE_DIR", cfg_dir):
                state = SharedState()
                self.assertFalse(state.delete_controller("default_config"))
                self.assertTrue(protected.exists())

                self.assertTrue(state.delete_controller("bench_controller"))
                self.assertFalse(deletable.exists())

    def test_every_init_attribute_appears_in_field_registry(self):
        """Validate every attribute set in SharedState.__init__ is registered in _FIELD_REGISTRY."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            cfg_dir = Path(tmp_dir)
            with mock.patch.object(shared_state_module, "RUNTIME_PERSISTENCE_DIR", cfg_dir):
                state = SharedState(headless=True)

        init_attrs = set(state.__dict__.keys())
        registry_keys = set(_FIELD_REGISTRY.keys())

        missing_from_registry = init_attrs - registry_keys
        self.assertEqual(
            missing_from_registry,
            set(),
            f"SharedState.__init__ attributes missing from _FIELD_REGISTRY: {sorted(missing_from_registry)}",
        )

    def test_field_registry_ownership_values_are_valid(self):
        """Validate every _FIELD_REGISTRY entry uses a valid ownership category."""
        for field_name, ownership in _FIELD_REGISTRY.items():
            self.assertIn(
                ownership,
                _FIELD_OWNERSHIP_CATEGORIES,
                f"Field '{field_name}' has invalid ownership '{ownership}'",
            )

    def test_physics_state_snapshot_fields_are_subset_of_field_registry(self):
        """Validate PhysicsStateSnapshot fields are a subset of _FIELD_REGISTRY."""
        import dataclasses

        snapshot_fields = {f.name for f in dataclasses.fields(PhysicsStateSnapshot)}
        registry_keys = set(_FIELD_REGISTRY.keys())

        missing = snapshot_fields - registry_keys
        self.assertEqual(
            missing,
            set(),
            f"PhysicsStateSnapshot fields missing from _FIELD_REGISTRY: {sorted(missing)}",
        )


if __name__ == "__main__":
    unittest.main()
