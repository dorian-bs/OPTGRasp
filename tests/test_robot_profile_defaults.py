import unittest

from opt_grasp.config.robot_profiles import (
    default_camera_for_xml,
    default_controller_profile_for_xml,
    default_scenario_for_xml,
)


class TestRobotProfileDefaults(unittest.TestCase):
    def test_specific_camera_for_hanging_xml(self):
        camera = default_camera_for_xml("pincer/pincer_hanging.xml")
        self.assertEqual(camera.get("azimuth"), -90.0)
        self.assertEqual(camera.get("elevation"), -8.0)
        self.assertEqual(camera.get("distance"), 0.72)
        self.assertEqual(camera.get("lookat"), [0.0, 0.0, 0.25])

    def test_specific_scenario_for_lifting_xml(self):
        scenario = default_scenario_for_xml("workspace/assets/pincer/pincer_lifting.xml")
        self.assertEqual(scenario, "bench_lift")

    def test_profile_default_scenario_for_pincer_when_not_specific(self):
        scenario = default_scenario_for_xml("pincer/pincer_custom_variant.xml")
        self.assertEqual(scenario, "manual_hold")

    def test_specific_controller_profile_for_balanced_xml(self):
        profile = default_controller_profile_for_xml("pincer/pincer_balanced.xml")
        self.assertEqual(profile, "pincer_balanced_diagnostics.json")

    def test_fallback_camera_for_unknown_xml(self):
        camera = default_camera_for_xml("unknown_robot/scene.xml")
        self.assertEqual(camera.get("azimuth"), -90.0)
        self.assertEqual(camera.get("elevation"), -18.0)
        self.assertEqual(camera.get("distance"), 0.60)
        self.assertEqual(camera.get("lookat"), [0.0, 0.0, 0.10])


if __name__ == "__main__":
    unittest.main()
