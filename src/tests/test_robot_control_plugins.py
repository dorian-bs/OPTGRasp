"""Regression and contract coverage for tests.test_robot_control_plugins.

Role in runtime architecture:
    Verifies deterministic behavior and regression contracts for runtime-critical modules.
Key collaborators:
    - `robot_grasp.robotics.robots.control_plugins.plugin_detection_report`
    - `robot_grasp.robotics.robots.control_plugins.resolve_robot_control_plugin`
    - `robot_grasp.robotics.robots.profiles.RobotProfile`
    - `robot_grasp.robotics.control.inference.topology.BilateralTopology`
Invariants and safety constraints:
    - Tests should encode deterministic and realism-critical contracts as explicit assertions.
    - Avoid brittle checks that depend on nondeterministic ordering or timing side effects.
"""

import unittest
from types import SimpleNamespace
from unittest import mock

from robot_grasp.robotics.robots.control_plugins import (
    plugin_detection_report,
    resolve_robot_control_plugin,
)
from robot_grasp.robotics.robots.profiles import RobotProfile
from robot_grasp.robotics.control.inference.topology import BilateralTopology, MultiActuatorTopology, infer_gripper_topology


class TestRobotControlPlugins(unittest.TestCase):
    """Validate control plugin resolution and profile-based priority for robot XML paths."""
    def test_resolve_pincer_plugin_from_xml_path(self):
        """Validate resolve pincer plugin from xml path."""
        plugin = resolve_robot_control_plugin("pincer/pincer_four_finger_cube.xml")
        self.assertEqual(plugin.plugin_id, "pincer_family")

    def test_resolve_generic_plugin_for_unknown_xml(self):
        """Validate resolve generic plugin for unknown xml."""
        plugin = resolve_robot_control_plugin("unknown_robot/scene.xml")
        self.assertEqual(plugin.plugin_id, "generic")

    def test_profile_match_has_priority_over_xml_tokens(self):
        """Validate profile match has priority over xml tokens."""
        resolve_robot_control_plugin.cache_clear()
        with mock.patch(
            "robot_grasp.robotics.robots.control_plugins.resolve_robot_profile",
            return_value=RobotProfile(profile_id="robotiq_2f85"),
        ):
            plugin = resolve_robot_control_plugin("pincer/pincer_four_finger_cube.xml")
        self.assertEqual(plugin.plugin_id, "robotiq_2f85")
        resolve_robot_control_plugin.cache_clear()

    def test_plugin_detection_report_contains_expected_keys(self):
        """Validate plugin detection report contains expected keys."""
        report = plugin_detection_report("pincer/pincer_hanging.xml")
        self.assertIn("plugin_id", report)
        self.assertIn("plugin_is_generic", report)
        self.assertIn("plugin_profile_match", report)

    def test_topology_uses_custom_gripper_tokens(self):
        """Validate topology uses custom gripper tokens."""
        model = SimpleNamespace(nu=3)
        names = {
            0: "lift",
            1: "jaw_left",
            2: "jaw_right",
        }

        with mock.patch(
            "robot_grasp.robotics.control.inference.topology.mujoco.mj_id2name",
            side_effect=lambda _m, _obj, idx: names.get(int(idx), ""),
        ):
            topology = infer_gripper_topology(
                model,
                xml_rel_path="unknown.xml",
                lift_actuator_idx=0,
                fallback_gripper_idx=None,
                gripper_tokens=("jaw",),
            )

        self.assertIsNotNone(topology)
        if isinstance(topology, BilateralTopology):
            self.assertEqual(topology.left_indices, [1])
            self.assertEqual(topology.right_indices, [2])
        else:
            self.assertIsInstance(topology, MultiActuatorTopology)
            self.assertEqual(topology.actuator_indices, [1, 2])


if __name__ == "__main__":
    unittest.main()
