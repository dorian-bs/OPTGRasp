"""Regression and contract coverage for tests.test_dashboard_helpers.

Role in runtime architecture:
    Verifies deterministic behavior and regression contracts for runtime-critical modules.
Key collaborators:
    - `robot_grasp.ui.runtime.shared.defaults`
    - `robot_grasp.robotics.sensing.defaults`
    - `robot_grasp.ui.dashboard.helpers.bounds.infer_position_target_bounds`
    - `robot_grasp.ui.dashboard.helpers.bounds.sanitize_scenario_runtime_tuning`
Invariants and safety constraints:
    - Tests should encode deterministic and realism-critical contracts as explicit assertions.
    - Avoid brittle checks that depend on nondeterministic ordering or timing side effects.
"""

import unittest

import robot_grasp.ui.runtime.shared.defaults as ui_defaults
from robot_grasp.robotics.sensing import defaults as sensor_defaults
from robot_grasp.ui.dashboard.helpers.bounds import (
    infer_position_target_bounds,
    sanitize_scenario_runtime_tuning,
)
from robot_grasp.ui.dashboard.helpers.mapping import (
    categorical_label,
    numeric_label,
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
    """Validate dashboard helper normalization, mapping, and persistence payload contracts."""
    def test_force_command_mode_canonicalization_is_closed_loop(self):
        """Validate unsupported force mode tokens normalize to canonical closed-loop."""
        self.assertEqual(
            ui_defaults.canonical_force_command_mode("Open-loop"),
            ui_defaults.DEFAULT_FORCE_COMMAND_MODE,
        )
        self.assertEqual(
            ui_defaults.canonical_force_command_mode("closed_loop"),
            ui_defaults.DEFAULT_FORCE_COMMAND_MODE,
        )

    def test_normalize_range_pair_handles_non_iterable_payload(self):
        """Validate normalize range pair handles non iterable payload."""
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
        """Validate normalize plot slot assignments keeps unique valid values."""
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
        """Validate sensor sync grouping and peer resolution."""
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

    def test_numeric_label_shortens_pre_contact_velocity_scale(self):
        """Validate numeric evolution labels use compact pre-contact alias."""
        self.assertEqual(numeric_label("pre_contact_velocity_scale"), "pc_vel~")

    def test_categorical_label_shortens_noise_quality_preset(self):
        """Validate categorical evolution labels use compact noise aliases."""
        self.assertEqual(categorical_label("noise_quality_preset", "medium"), "nq=med")
        self.assertEqual(categorical_label("noise_quality_preset", "high"), "nq=hi")

    def test_parse_setup_recipe_pieces_rejects_legacy_top_level_shape(self):
        """Validate parse setup recipe pieces rejects legacy top level shape."""
        pieces = parse_setup_recipe_pieces(
            {
                "xml_map": {"xml_file": "a.xml"},
                "scenario": {"scenario_id": "manual_hold"},
            }
        )

        self.assertEqual(pieces.xml_map, {})
        self.assertEqual(pieces.scenario, {})

    def test_normalize_noise_components_ignores_legacy_single_noise_fields(self):
        """Validate normalize noise components ignores legacy single noise fields."""
        state = normalize_noise_components_from_xml_piece(
            {
                "sensor_noise_type": "pink",
                "sensor_noise_scale": 0.6,
            },
            ui_defaults,
        )

        for key in ui_defaults.SENSOR_NOISE_COMPONENT_KEYS:
            self.assertEqual(
                bool(state[key]["enabled"]),
                bool(ui_defaults.SENSOR_NOISE_COMPONENT_DEFAULT_ENABLED.get(key, False)),
            )
            self.assertAlmostEqual(
                float(state[key]["scale"]),
                float(ui_defaults.SENSOR_NOISE_COMPONENT_DEFAULT_SCALE.get(key, 0.0)),
                places=6,
            )

    def test_normalize_sensor_overrides_for_recipe_keeps_raw_fields(self):
        """Validate normalize sensor overrides for recipe keeps raw fields."""
        normalized = normalize_sensor_overrides_for_recipe(
            {
                "tactile_left_tip": {
                    "model": "N1",
                    "channel": "2",
                    "tip_body_type": "BASIC_SOFT",
                }
            },
            sensor_defaults,
        )

        cfg = dict(normalized["tactile_left_tip"])
        self.assertEqual(cfg["channel"], 2)
        self.assertEqual(cfg["tip_body_type"], "BASIC_SOFT")

    def test_sanitize_scenario_runtime_tuning_clamps_values(self):
        """Validate sanitize scenario runtime tuning clamps values."""
        parsed = sanitize_scenario_runtime_tuning(
            {
                "manual_hold": {"end_time_s": -5.0, "max_force_n": 1e9},
            },
            end_time_bounds=(
                float(ui_defaults.SCENARIO_END_TIME_MIN_S),
                float(ui_defaults.SCENARIO_END_TIME_MAX_S),
            ),
            max_force_bounds=(
                float(ui_defaults.SCENARIO_MAX_FORCE_MIN_N),
                float(ui_defaults.SCENARIO_MAX_FORCE_MAX_N),
            ),
        )

        item = dict(parsed["manual_hold"])
        self.assertGreaterEqual(float(item["end_time_s"]), float(ui_defaults.SCENARIO_END_TIME_MIN_S))
        self.assertLessEqual(float(item["max_force_n"]), float(ui_defaults.SCENARIO_MAX_FORCE_MAX_N))

    def test_sanitize_scenario_runtime_tuning_clamps_negative_max_force(self):
        """Validate sanitize scenario runtime tuning keeps max-force bounds positive."""
        parsed = sanitize_scenario_runtime_tuning(
            {
                "lift_cycle": {"max_force_n": -5.0},
            },
            end_time_bounds=(
                float(ui_defaults.SCENARIO_END_TIME_MIN_S),
                float(ui_defaults.SCENARIO_END_TIME_MAX_S),
            ),
            max_force_bounds=(
                float(ui_defaults.SCENARIO_MAX_FORCE_MIN_N),
                float(ui_defaults.SCENARIO_MAX_FORCE_MAX_N),
            ),
        )

        item = dict(parsed["lift_cycle"])
        self.assertAlmostEqual(
            float(item["max_force_n"]),
            float(ui_defaults.SCENARIO_MAX_FORCE_MIN_N),
            places=6,
        )

    def test_infer_position_target_bounds(self):
        """Validate infer position target bounds."""
        specs = [
            {"actuator_name": "finger_left", "min_value": -0.3, "max_value": 0.35, "is_lift": False},
            {"actuator_name": "cmd_lift", "min_value": -1.0, "max_value": 1.0, "is_lift": True},
        ]

        bounds = infer_position_target_bounds(
            specs,
            is_finger_spec=lambda spec: str(spec.get("actuator_name", "")).startswith("finger"),
        )

        self.assertEqual(bounds, (-0.35, 0.35))


if __name__ == "__main__":
    unittest.main()
