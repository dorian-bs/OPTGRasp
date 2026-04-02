import unittest

import robot_grasp.ui.runtime.shared.defaults as ui_defaults
from robot_grasp.robotics.sensing import defaults as sensor_defaults
from robot_grasp.ui.dashboard.helpers.bounds import (
    compute_position_target_bounds_from_specs,
    normalize_scenario_runtime_tuning_map,
)
from robot_grasp.ui.dashboard.helpers.mapping import (
    sensor_sync_group_signature,
    synced_sensor_peers_for_source,
)
from robot_grasp.ui.dashboard.helpers.normalization import (
    normalize_plot_slot_assignments,
    normalize_range_pair,
)
from robot_grasp.ui.dashboard.helpers.persistence_payloads import (
    normalize_noise_components_from_xml_piece,
    normalize_sensor_overrides_for_recipe,
    parse_setup_recipe_pieces,
)


class TestDashboardHelpers(unittest.TestCase):
    def test_normalize_range_pair_handles_non_iterable_payload(self):
        lo, hi = normalize_range_pair(
            5.0,
            hard_lo=0.0,
            hard_hi=10.0,
            fallback_lo=2.0,
            fallback_hi=7.0,
            as_int=False,
        )

        self.assertAlmostEqual(float(lo), 2.0)
        self.assertAlmostEqual(float(hi), 7.0)

    def test_normalize_plot_slot_assignments_keeps_unique_valid_values(self):
        assignments = normalize_plot_slot_assignments(
            {
                "slot_1": "force",
                "slot_2": "force",
                "slot_3": "invalid",
                "slot_4": "force",
            },
            default_assignments=ui_defaults.DEFAULT_PLOT_SLOT_ASSIGNMENTS,
            slot_keys=ui_defaults.PLOT_SLOT_KEYS,
            valid_plot_keys=["force", "adc", "torque", "diag", "optimization", "optimization_evolution", "force_location"],
        )

        self.assertEqual(set(assignments.keys()), set(ui_defaults.PLOT_SLOT_KEYS))
        self.assertEqual(len(set(assignments.values())), len(ui_defaults.PLOT_SLOT_KEYS))

    def test_sensor_sync_grouping_and_peer_resolution(self):
        modality_map = (
            ("tactile", ("tactile", "touch", "taxel")),
            ("torque", ("torque", "effort")),
        )
        descriptor_tokens = ("tip", "array", "joint")
        side_tokens = {"left", "right", "l", "r"}

        left_sig = sensor_sync_group_signature(
            "tactile_left_tip",
            modality_token_map=modality_map,
            descriptor_tokens=descriptor_tokens,
            side_tokens=side_tokens,
        )
        right_sig = sensor_sync_group_signature(
            "tactile_right_tip",
            modality_token_map=modality_map,
            descriptor_tokens=descriptor_tokens,
            side_tokens=side_tokens,
        )
        peers = synced_sensor_peers_for_source(
            "tactile_left_tip",
            ["tactile_left_tip", "tactile_right_tip", "joint_torque_0"],
            modality_token_map=modality_map,
            descriptor_tokens=descriptor_tokens,
            side_tokens=side_tokens,
        )

        self.assertEqual(left_sig, right_sig)
        self.assertEqual(peers, ["tactile_left_tip", "tactile_right_tip"])

    def test_parse_setup_recipe_pieces_supports_legacy_top_level_shape(self):
        pieces = parse_setup_recipe_pieces(
            {
                "xml_map": {"xml_file": "a.xml"},
                "scenario": {"scenario_id": "manual_hold"},
            }
        )

        self.assertEqual(pieces.xml_map.get("xml_file"), "a.xml")
        self.assertEqual(pieces.scenario.get("scenario_id"), "manual_hold")

    def test_normalize_noise_components_supports_legacy_single_noise_fields(self):
        state = normalize_noise_components_from_xml_piece(
            {
                "sensor_noise_type": "pink",
                "sensor_noise_scale": 0.6,
            },
            ui_defaults,
        )

        self.assertTrue(bool(state["pink"]["enabled"]))
        self.assertAlmostEqual(float(state["pink"]["scale"]), 0.6, places=6)
        self.assertFalse(bool(state["white"]["enabled"]))

    def test_normalize_sensor_overrides_for_recipe_canonicalizes_tip_body(self):
        normalized = normalize_sensor_overrides_for_recipe(
            {
                "tactile_left_tip": {
                    "model": "N1",
                    "channel": "2",
                    "tip_body": "BASIC_SOFT",
                }
            },
            sensor_defaults,
        )

        cfg = dict(normalized["tactile_left_tip"])
        self.assertEqual(cfg["channel"], 2)
        self.assertEqual(cfg["tip_body"], sensor_defaults.canonical_tip_body_type("BASIC_SOFT"))

    def test_normalize_scenario_runtime_tuning_map_clamps_values(self):
        parsed = normalize_scenario_runtime_tuning_map(
            {
                "manual_hold": {"end_time_s": -5.0, "max_force_n": 1e9},
            },
            end_time_default=float(getattr(ui_defaults, "DEFAULT_SCENARIO_END_TIME_S", 8.0)),
            end_time_min=float(getattr(ui_defaults, "SCENARIO_END_TIME_MIN_S", 0.25)),
            end_time_max=float(getattr(ui_defaults, "SCENARIO_END_TIME_MAX_S", 60.0)),
            max_force_default=float(getattr(ui_defaults, "DEFAULT_SCENARIO_MAX_FORCE_N", 1.0)),
            max_force_min=float(getattr(ui_defaults, "SCENARIO_MAX_FORCE_MIN_N", 0.05)),
            max_force_max=float(getattr(ui_defaults, "SCENARIO_MAX_FORCE_MAX_N", 25.0)),
        )

        item = dict(parsed["manual_hold"])
        self.assertGreaterEqual(float(item["end_time_s"]), float(getattr(ui_defaults, "SCENARIO_END_TIME_MIN_S", 0.25)))
        self.assertLessEqual(float(item["max_force_n"]), float(getattr(ui_defaults, "SCENARIO_MAX_FORCE_MAX_N", 25.0)))

    def test_compute_position_target_bounds_from_specs(self):
        specs = [
            {"actuator_name": "finger_left", "min_value": -0.3, "max_value": 0.35, "is_lift": False},
            {"actuator_name": "cmd_lift", "min_value": -1.0, "max_value": 1.0, "is_lift": True},
        ]

        bounds = compute_position_target_bounds_from_specs(
            specs,
            is_finger_spec=lambda spec: str(spec.get("actuator_name", "")).startswith("finger"),
        )

        self.assertEqual(bounds, (-0.35, 0.35))


if __name__ == "__main__":
    unittest.main()
