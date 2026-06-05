"""Tests for JSON schema validation in persistence layer.

Role in runtime architecture:
    Verifies that schema validation correctly accepts valid payloads,
    warns on invalid loads (fallback behavior), and rejects malformed
    saves.
Key collaborators:
    - ``robot_grasp.ui.runtime.shared.schemas``
    - ``robot_grasp.ui.runtime.shared.persistence.PersistenceService``
Invariants and safety constraints:
    - Valid data must pass validation without errors.
    - Invalid data on load must still return data (warn only, fallback).
    - Invalid data on save must be rejected (return False).
"""

import json
import logging
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from robot_grasp.ui.runtime.shared.persistence import PersistenceService
from robot_grasp.ui.runtime.shared.schemas import (
    CONTROLLER_PROFILE_SCHEMA,
    OPTIMIZATION_PREFERENCES_SCHEMA,
    OPTIMIZATION_RESULT_SCHEMA,
    PLOT_PREFERENCES_SCHEMA,
    SCHEMA_REGISTRY,
    SENSOR_PREFERENCES_SCHEMA,
    SETUP_RECIPE_SCHEMA,
    validate_payload,
)


class TestSchemaValidatePayload(unittest.TestCase):
    """Unit tests for the standalone validate_payload function."""

    def test_valid_controller_profile_passes(self):
        """A well-formed controller profile passes validation."""
        data = {
            "schema_version": 1,
            "controller_type": "MPC",
            "control_mode": "Force",
            "force_command_mode": "Closed-loop",
            "target_force": 2.0,
            "pid_kp": 0.001,
            "mpc_q": 900.0,
            "mpc_r": 8.5,
            "mpc_horizon": 4,
            "out_limit": 0.55,
            "max_vel": 2.0,
            "topology_prox_weight": 0.4,
        }
        is_valid, errors = validate_payload(data, "controller_profile")
        self.assertTrue(is_valid)
        self.assertEqual(errors, [])

    def test_controller_profile_missing_required_fields(self):
        """Controller profile without required fields reports errors."""
        data = {"schema_version": 1, "target_force": 1.5}
        is_valid, errors = validate_payload(data, "controller_profile")
        self.assertFalse(is_valid)
        self.assertTrue(any("controller_type" in e for e in errors))
        self.assertTrue(any("control_mode" in e for e in errors))

    def test_controller_profile_wrong_field_type(self):
        """Controller profile with wrong field type reports error."""
        data = {
            "controller_type": "MPC",
            "control_mode": "Force",
            "mpc_horizon": "not_an_int",  # should be integer
        }
        is_valid, errors = validate_payload(data, "controller_profile")
        self.assertFalse(is_valid)
        self.assertTrue(any("mpc_horizon" in e for e in errors))

    def test_valid_setup_recipe_passes(self):
        """A well-formed setup recipe passes validation."""
        data = {
            "schema_version": 1,
            "recipe_name": "test_recipe",
            "pieces": {
                "xml_map": {"xml_file": "pincer/pincer.xml"},
                "scenario": {"scenario_id": "manual_hold"},
            },
        }
        is_valid, errors = validate_payload(data, "setup_recipe")
        self.assertTrue(is_valid)
        self.assertEqual(errors, [])

    def test_setup_recipe_missing_pieces(self):
        """Setup recipe without 'pieces' fails validation."""
        data = {"schema_version": 1, "recipe_name": "no_pieces"}
        is_valid, errors = validate_payload(data, "setup_recipe")
        self.assertFalse(is_valid)
        self.assertTrue(any("pieces" in e for e in errors))

    def test_valid_optimization_result_passes(self):
        """A well-formed optimization result passes validation."""
        data = {
            "schema_version": 1,
            "saved_name": "opt_0001",
            "saved_at_utc": "2026-04-07T12:00:00Z",
            "best_fitness": 0.95,
        }
        is_valid, errors = validate_payload(data, "optimization_result")
        self.assertTrue(is_valid)
        self.assertEqual(errors, [])

    def test_optimization_result_missing_schema_version(self):
        """Optimization result without schema_version fails."""
        data = {"saved_name": "opt_0002", "best_fitness": 0.8}
        is_valid, errors = validate_payload(data, "optimization_result")
        self.assertFalse(is_valid)
        self.assertTrue(any("schema_version" in e for e in errors))

    def test_valid_plot_preferences_passes(self):
        """Plot preferences with valid fields pass."""
        data = {"plot_time_window": 6.0, "plot_full_history": False}
        is_valid, errors = validate_payload(data, "plot_preferences")
        self.assertTrue(is_valid)
        self.assertEqual(errors, [])

    def test_valid_sensor_preferences_passes(self):
        """Sensor preferences with valid fields pass."""
        data = {"selected_sensor_family": "P1", "sensor_sign_mode": "raw"}
        is_valid, errors = validate_payload(data, "sensor_preferences")
        self.assertTrue(is_valid)
        self.assertEqual(errors, [])

    def test_valid_optimization_preferences_passes(self):
        """Optimization preferences with valid fields pass."""
        data = {
            "optimization_pop_size": 50,
            "optimization_generations": 100,
            "optimization_eval_duration_s": 3.0,
        }
        is_valid, errors = validate_payload(data, "optimization_preferences")
        self.assertTrue(is_valid)
        self.assertEqual(errors, [])

    def test_non_dict_payload_fails(self):
        """A non-dict payload always fails."""
        is_valid, errors = validate_payload("not a dict", "controller_profile")
        self.assertFalse(is_valid)
        self.assertTrue(len(errors) > 0)

    def test_list_payload_fails(self):
        """A list payload always fails."""
        is_valid, errors = validate_payload([1, 2, 3], "setup_recipe")
        self.assertFalse(is_valid)

    def test_unknown_schema_passes(self):
        """Unknown schema name skips validation (returns valid)."""
        is_valid, errors = validate_payload({"anything": True}, "nonexistent_schema")
        self.assertTrue(is_valid)
        self.assertEqual(errors, [])

    def test_empty_dict_controller_profile_fails(self):
        """Empty dict fails controller profile (missing required)."""
        is_valid, errors = validate_payload({}, "controller_profile")
        self.assertFalse(is_valid)

    def test_bool_not_treated_as_integer(self):
        """Boolean values must not pass as integers."""
        data = {
            "controller_type": "PID",
            "control_mode": "Force",
            "mpc_horizon": True,  # bool, not integer
        }
        is_valid, errors = validate_payload(data, "controller_profile")
        self.assertFalse(is_valid)
        self.assertTrue(any("mpc_horizon" in e for e in errors))

    def test_nested_setup_recipe_pieces_type_check(self):
        """Setup recipe validates nested pieces sub-objects."""
        data = {
            "pieces": {
                "xml_map": "not_an_object",  # should be object
            },
        }
        is_valid, errors = validate_payload(data, "setup_recipe")
        self.assertFalse(is_valid)

    def test_all_schemas_registered(self):
        """All six schema names are in the registry."""
        expected = {
            "controller_profile",
            "sensor_preferences",
            "plot_preferences",
            "optimization_preferences",
            "setup_recipe",
            "optimization_result",
        }
        self.assertEqual(set(SCHEMA_REGISTRY.keys()), expected)

    def test_extra_fields_are_allowed(self):
        """Payloads with extra unknown fields still pass validation."""
        data = {
            "controller_type": "MPC",
            "control_mode": "Force",
            "custom_user_field": "hello",
            "another_extra": 42,
        }
        is_valid, errors = validate_payload(data, "controller_profile")
        self.assertTrue(is_valid)
        self.assertEqual(errors, [])


class TestPersistenceServiceValidation(unittest.TestCase):
    """Integration tests for schema validation wired into PersistenceService."""

    def setUp(self):
        self._root_dir = tempfile.mkdtemp()
        self._tmpdir = Path(self._root_dir) / "runtime"
        self._opt_dir = Path(self._root_dir) / "optimization_results"
        self._tmpdir.mkdir(parents=True, exist_ok=True)
        self._opt_dir.mkdir(parents=True, exist_ok=True)
        self.service = PersistenceService(self._tmpdir, self._opt_dir)

    def tearDown(self):
        import shutil
        shutil.rmtree(self._root_dir, ignore_errors=True)

    # ---- Load fallback tests ----

    def test_load_invalid_controller_profile_still_returns_data(self):
        """Invalid controller profile on load returns data with warning."""
        # Write a JSON file missing required fields.
        path = Path(self._tmpdir) / "bad_profile.json"
        path.write_text(json.dumps({"target_force": 1.5}))
        data = self.service.read_controller_config("bad_profile")
        self.assertIsNotNone(data)
        self.assertEqual(data["target_force"], 1.5)

    def test_load_invalid_setup_recipe_still_returns_data(self):
        """Invalid setup recipe on load returns data with warning."""
        recipe_dir = self.service.setup_recipe_dir()
        path = recipe_dir / "bad_recipe.json"
        path.write_text(json.dumps({"recipe_name": "bad"}))  # missing 'pieces'
        data = self.service.read_setup_recipe("bad_recipe")
        self.assertIsNotNone(data)
        self.assertEqual(data["recipe_name"], "bad")

    def test_load_valid_controller_profile_returns_data(self):
        """Valid controller profile on load returns data without issue."""
        path = Path(self._tmpdir) / "good_profile.json"
        payload = {
            "schema_version": 1,
            "controller_type": "PID",
            "control_mode": "Force",
            "pid_kp": 0.01,
        }
        path.write_text(json.dumps(payload))
        data = self.service.read_controller_config("good_profile")
        self.assertIsNotNone(data)
        self.assertEqual(data["controller_type"], "PID")

    # ---- Save rejection tests ----

    def test_save_malformed_controller_config_rejected(self):
        """Completely malformed controller data is rejected on save."""
        result = self.service.write_controller_config(
            "malformed.json",
            {"target_force": "not_a_number"},  # missing required fields
        )
        self.assertFalse(result)
        self.assertFalse((Path(self._tmpdir) / "malformed.json").exists())

    def test_save_valid_controller_config_succeeds(self):
        """Valid controller config is written to disk."""
        payload = {
            "controller_type": "MPC",
            "control_mode": "Force",
            "mpc_q": 100.0,
        }
        result = self.service.write_controller_config("valid.json", payload)
        self.assertTrue(result)
        self.assertTrue((Path(self._tmpdir) / "valid.json").exists())

    def test_save_malformed_setup_recipe_rejected(self):
        """Setup recipe without 'pieces' is rejected on save."""
        success, name = self.service.write_setup_recipe(
            "bad_recipe",
            {"recipe_name": "bad"},  # missing 'pieces'
        )
        self.assertFalse(success)

    def test_save_valid_setup_recipe_succeeds(self):
        """Valid setup recipe is written to disk."""
        payload = {
            "pieces": {"xml_map": {"xml_file": "test.xml"}},
        }
        success, name = self.service.write_setup_recipe("good_recipe", payload)
        self.assertTrue(success)
        self.assertTrue(name.endswith(".json"))

    def test_save_malformed_plot_preferences_rejected(self):
        """Non-dict plot preferences are rejected on save."""
        result = self.service.write_plot_preferences("not a dict")
        self.assertFalse(result)

    def test_save_valid_plot_preferences_succeeds(self):
        """Valid plot preferences are written to disk."""
        result = self.service.write_plot_preferences({"plot_time_window": 5.0})
        self.assertTrue(result)

    def test_save_malformed_sensor_preferences_rejected(self):
        """Non-dict sensor preferences are rejected on save."""
        result = self.service.write_sensor_preferences([1, 2, 3])
        self.assertFalse(result)

    def test_save_valid_sensor_preferences_succeeds(self):
        """Valid sensor preferences are written to disk."""
        result = self.service.write_sensor_preferences({"sensor_sign_mode": "raw"})
        self.assertTrue(result)

    def test_save_malformed_optimization_preferences_rejected(self):
        """Non-dict optimization preferences are rejected."""
        result = self.service.write_optimization_preferences(42)
        self.assertFalse(result)

    def test_save_valid_optimization_preferences_succeeds(self):
        """Valid optimization preferences are written."""
        result = self.service.write_optimization_preferences(
            {"optimization_pop_size": 50}
        )
        self.assertTrue(result)

    def test_save_valid_optimization_result_succeeds(self):
        """Valid optimization result is saved."""
        payload = {"best_fitness": 0.9}
        success, name = self.service.write_optimization_result("test_result", payload)
        self.assertTrue(success)
        self.assertTrue(name.endswith(".json"))

    def test_save_optimization_result_writes_paper_summary(self):
        """Saving an optimization result writes a compact paper summary."""
        payload = {
            "best_fitness": -0.5,
            "fitness_weights": {"tracking": 2.0, "cost": 3.0},
            "search_space": {
                "sensor_families": ["P1"],
                "scenarios": ["manual_hold"],
                "controller": {"ranges": {"pid_kp": [1.0, 20.0]}},
                "materials": {"young_range": [50000.0, 200000.0]},
            },
            "run_config": {
                "population_size": 8,
                "generations": 3,
                "algorithm": "cmaes",
            },
            "per_family_best_candidates": [
                {
                    "candidate": {"family": "P1", "pid_kp": 12.0},
                    "fitness": -0.5,
                    "metrics": {
                        "mean_abs_error": 0.25,
                        "manufacturing_cost_normalized": 0.2,
                    },
                    "generation": 2,
                }
            ],
        }

        success, name = self.service.write_optimization_result("test_result", payload)

        self.assertTrue(success)
        paper_path = self.service.paper_results_dir() / name
        self.assertTrue(paper_path.exists())
        paper_data = json.loads(paper_path.read_text())
        self.assertEqual(paper_data["source_result_file"], name)
        self.assertEqual(paper_data["run"]["population_size"], 8)
        self.assertEqual(paper_data["run"]["generations_requested"], 3)
        self.assertEqual(paper_data["run"]["optimization_algorithm"], "cmaes")
        self.assertEqual(paper_data["best_by_sensor_family"][0]["family"], "P1")
        self.assertEqual(
            paper_data["best_by_sensor_family"][0]["fitness_attributes"]["objectives"]["tracking"]["quality_factor"],
            0.25,
        )

    def test_save_optimization_result_same_name_adds_numeric_suffix(self):
        """Save duplicate optimization result names with incremented suffixes."""
        first_payload = {"best_fitness": 0.9}
        second_payload = {"best_fitness": 0.8}

        first_ok, first_name = self.service.write_optimization_result("test_result", first_payload)
        second_ok, second_name = self.service.write_optimization_result("test_result", second_payload)

        self.assertTrue(first_ok)
        self.assertTrue(second_ok)
        self.assertEqual(first_name, "test_result.json")
        self.assertEqual(second_name, "test_result_2.json")

        first_data = self.service.read_optimization_result("test_result")
        second_data = self.service.read_optimization_result("test_result_2")
        self.assertIsNotNone(first_data)
        self.assertIsNotNone(second_data)
        self.assertEqual(first_data["best_fitness"], 0.9)
        self.assertEqual(second_data["best_fitness"], 0.8)

    def test_save_optimization_result_supports_relative_subfolder(self):
        """Save grid-search results inside a named optimization-result folder."""
        payload = {"best_fitness": 0.7}

        success, name = self.service.write_optimization_result("grid_batch/fitness_trk_1", payload)

        self.assertTrue(success)
        self.assertEqual(name, "grid_batch/fitness_trk_1.json")
        self.assertTrue((self.service.optimization_results_dir() / name).exists())
        self.assertTrue((self.service.paper_results_dir() / name).exists())
        data = self.service.read_optimization_result("grid_batch/fitness_trk_1")
        self.assertIsNotNone(data)
        self.assertEqual(data["best_fitness"], 0.7)

    def test_load_invalid_optimization_result_still_returns_data(self):
        """Invalid optimization result on load returns data with warning."""
        out_dir = self.service.optimization_results_dir()
        path = out_dir / "bad_opt.json"
        # Missing schema_version (required)
        path.write_text(json.dumps({"best_fitness": 0.5}))
        data = self.service.read_optimization_result("bad_opt")
        self.assertIsNotNone(data)
        self.assertEqual(data["best_fitness"], 0.5)

    def test_load_invalid_plot_preferences_still_returns_data(self):
        """Invalid plot preferences on load returns data with warning."""
        path = self.service.plot_preferences_path()
        path.write_text(json.dumps({"plot_time_window": "not_a_number"}))
        data = self.service.read_plot_preferences()
        self.assertIsNotNone(data)

    def test_load_invalid_sensor_preferences_still_returns_data(self):
        """Invalid sensor preferences on load returns data with warning."""
        path = self.service.sensor_preferences_path()
        path.write_text(json.dumps({"sensor_sign_mode": 12345}))
        data = self.service.read_sensor_preferences()
        self.assertIsNotNone(data)

    def test_load_invalid_optimization_preferences_still_returns_data(self):
        """Invalid optimization preferences on load returns data with warning."""
        path = self.service.optimization_preferences_path()
        path.write_text(json.dumps({"optimization_pop_size": "wrong_type"}))
        data = self.service.read_optimization_preferences()
        self.assertIsNotNone(data)


if __name__ == "__main__":
    unittest.main()
