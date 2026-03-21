import unittest

from robot_grasp.robotics.control import defaults as control_defaults
from robot_grasp.robotics.sensing import defaults as sensor_defaults
import robot_grasp.ui.runtime.shared.defaults as ui_defaults


class TestControlDefaultsModule(unittest.TestCase):
    def test_export_defaults_contains_expected_sections(self):
        exported = control_defaults.export_defaults()
        self.assertIn("catalog", exported)
        self.assertIn("pid", exported)
        self.assertIn("mpc", exported)
        self.assertEqual(
            exported["catalog"]["default_controller_type"],
            control_defaults.DEFAULT_CONTROLLER_TYPE,
        )

    def test_default_tuning_for_controller(self):
        pid = control_defaults.default_tuning_for_controller("pid")
        mpc = control_defaults.default_tuning_for_controller("MPC")
        self.assertSetEqual(set(pid.keys()), {"kp", "ki", "kd"})
        self.assertSetEqual(set(mpc.keys()), {"q", "r", "lf", "ld", "horizon"})


class TestSensingDefaultsModule(unittest.TestCase):
    def test_export_defaults_contains_expected_sections(self):
        exported = sensor_defaults.export_defaults()
        self.assertIn("sensor_model", exported)
        self.assertIn("tip_geometry", exported)
        self.assertIn("tip_contact_profiles", exported)

    def test_default_tip_profiles_for_family(self):
        profiles = sensor_defaults.default_tip_profiles_for_family("N1")
        self.assertEqual(
            profiles["contact"],
            sensor_defaults.TIP_CONTACT_PROFILE_FORCE_TRACKING,
        )
        self.assertEqual(
            profiles["material"],
            sensor_defaults.TIP_MATERIAL_PROFILE_FORCE_TRACKING,
        )


class TestUiDefaultsModule(unittest.TestCase):
    def test_export_defaults_contains_expected_sections(self):
        exported = ui_defaults.export_defaults()
        self.assertIn("runtime", exported)
        self.assertIn("control", exported)
        self.assertIn("plot", exported)
        self.assertIn("optimization", exported)

    def test_controller_type_specific_helpers(self):
        self.assertEqual(
            ui_defaults.default_sampling_rate_for_controller("PID"),
            ui_defaults.DEFAULT_PID_CONTROLLER_SAMPLING_RATE_HZ,
        )
        self.assertEqual(
            ui_defaults.default_sampling_rate_for_controller("MPC"),
            ui_defaults.DEFAULT_MPC_CONTROLLER_SAMPLING_RATE_HZ,
        )
        self.assertEqual(
            ui_defaults.default_input_filter_alpha_for_controller("PID"),
            ui_defaults.DEFAULT_PID_CONTROLLER_INPUT_FILTER_ALPHA,
        )
        self.assertEqual(
            ui_defaults.default_input_filter_alpha_for_controller("MPC"),
            ui_defaults.DEFAULT_MPC_CONTROLLER_INPUT_FILTER_ALPHA,
        )

    def test_export_defaults_is_copy(self):
        exported = ui_defaults.export_defaults()
        exported["runtime"]["mode"] = "mutated"
        self.assertEqual(ui_defaults.RUNTIME_DEFAULTS["mode"], ui_defaults.DEFAULT_MODE)


if __name__ == "__main__":
    unittest.main()
