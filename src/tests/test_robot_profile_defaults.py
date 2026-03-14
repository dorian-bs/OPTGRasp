import unittest

from robot_grasp.robotics.robots.profiles import (
    default_camera_for_xml,
    default_controller_profile_for_xml,
    default_scenario_for_xml,
    infer_binding_spec,
    profile_detection_report,
)


class TestRobotProfileDefaults(unittest.TestCase):
    def test_profile_camera_for_hanging_xml(self):
        camera = default_camera_for_xml("pincer/pincer_hanging.xml")
        self.assertEqual(camera.get("azimuth"), -90.0)
        self.assertEqual(camera.get("elevation"), -8.0)
        self.assertEqual(camera.get("distance"), 0.72)
        self.assertEqual(camera.get("lookat"), [0.0, 0.0, 0.25])

    def test_profile_default_scenario_for_lifting_xml(self):
        scenario = default_scenario_for_xml("data/assets/pincer/pincer_lifting.xml")
        self.assertEqual(scenario, "manual_hold")

    def test_profile_default_scenario_for_pincer_when_not_specific(self):
        scenario = default_scenario_for_xml("pincer/pincer_custom_variant.xml")
        self.assertEqual(scenario, "manual_hold")

    def test_no_forced_controller_profile_for_lifting_xml(self):
        profile = default_controller_profile_for_xml("pincer/pincer_lifting.xml")
        self.assertIsNone(profile)

    def test_fallback_camera_for_unknown_xml(self):
        camera = default_camera_for_xml("unknown_robot/scene.xml")
        self.assertEqual(camera.get("azimuth"), -90.0)
        self.assertEqual(camera.get("elevation"), -18.0)
        self.assertEqual(camera.get("distance"), 0.60)
        self.assertEqual(camera.get("lookat"), [0.0, 0.0, 0.10])

    def test_profile_detection_report_for_unknown_xml_uses_fallback(self):
        report = profile_detection_report("unknown_robot/scene.xml")
        self.assertFalse(report.get("xml_parse_ok"))
        self.assertTrue(report.get("using_fallback_defaults"))
        self.assertEqual(report.get("camera_profile"), "workspace_default")

    def test_infer_binding_spec_for_four_finger_topology_uses_9d(self):
        spec = infer_binding_spec("pincer/pincer_four_finger_cube.xml", nu=9)
        self.assertIsNotNone(spec)
        self.assertEqual(spec.binding_id, "generic_9d")
        self.assertEqual(spec.channel_to_index.get("front_j1"), 3)
        self.assertEqual(spec.channel_to_index.get("back_j2"), 8)

    def test_infer_binding_spec_depends_on_actuator_count(self):
        spec = infer_binding_spec("unknown_robot/scene.xml", nu=7)
        self.assertIsNotNone(spec)
        self.assertEqual(spec.binding_id, "generic_7d")
        self.assertEqual(spec.channel_to_index.get("middle_j1"), 3)

    def test_profile_detection_report_for_four_finger_cube_xml(self):
        report = profile_detection_report("pincer/pincer_four_finger_cube.xml")
        self.assertIsInstance(report.get("xml_parse_ok"), bool)
        self.assertEqual(report.get("detected_profile_id"), "pincer_four_finger_cube")
        self.assertFalse(report.get("using_fallback_defaults"))


if __name__ == "__main__":
    unittest.main()
