import unittest

from opt_grasp.config.robot_profiles import (
    default_camera_for_xml,
    default_controller_profile_for_xml,
    default_scenario_for_xml,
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
        scenario = default_scenario_for_xml("workspace/assets/pincer/pincer_lifting.xml")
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


if __name__ == "__main__":
    unittest.main()
