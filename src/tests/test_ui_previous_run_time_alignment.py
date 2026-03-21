import unittest

from robot_grasp.ui.dashboard.mixins.runtime import UIRuntimeMixin


class TestUIPreviousRunTimeAlignment(unittest.TestCase):
    def test_overlay_time_axis_rebases_when_not_full_history(self):
        raw = [12.5, 12.7, 13.0]

        aligned = UIRuntimeMixin._overlay_time_axis(raw, full_history=False)

        self.assertAlmostEqual(aligned[0], 0.0, places=9)
        self.assertAlmostEqual(aligned[1], 0.2, places=9)
        self.assertAlmostEqual(aligned[2], 0.5, places=9)

    def test_overlay_time_axis_keeps_absolute_when_full_history(self):
        raw = [12.5, 12.7, 13.0]

        aligned = UIRuntimeMixin._overlay_time_axis(raw, full_history=True)

        self.assertEqual(aligned, raw)


if __name__ == "__main__":
    unittest.main()
