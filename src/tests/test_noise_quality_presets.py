"""Tests for the noise-quality preset table and helper API.

Role in runtime architecture:
    Locks the cost ordering and scale mapping for the optimisation
    manufacturing-cost fitness term.
Key collaborators:
    - ``robot_grasp.robotics.sensing.costs``
Invariants and safety constraints:
    - low must cost more than medium, which must cost more than high.
    - Each preset must expose all four noise components.
"""

import unittest

from robot_grasp.robotics.sensing.costs import (
    DEFAULT_NOISE_QUALITY_PRESET,
    NOISE_QUALITY_PRESET_OPTIONS,
    NOISE_QUALITY_PRESETS,
    canonical_noise_quality_preset,
    noise_quality_preset_cost,
    noise_quality_preset_scales,
)


class TestNoiseQualityPresets(unittest.TestCase):
    def test_options_match_table_keys(self):
        self.assertEqual(set(NOISE_QUALITY_PRESET_OPTIONS), set(NOISE_QUALITY_PRESETS.keys()))
        self.assertEqual(NOISE_QUALITY_PRESET_OPTIONS, ("ideal", "low", "medium", "high"))

    def test_cost_strictly_decreases_with_noise(self):
        c_low = noise_quality_preset_cost("low")
        c_med = noise_quality_preset_cost("medium")
        c_high = noise_quality_preset_cost("high")
        self.assertGreater(c_low, c_med)
        self.assertGreater(c_med, c_high)
        self.assertGreaterEqual(c_high, 0.0)

    def test_ideal_preset_has_zero_noise(self):
        scales = noise_quality_preset_scales("ideal")
        for value in scales.values():
            self.assertEqual(float(value), 0.0)
        self.assertEqual(noise_quality_preset_cost("ideal"), 0.0)

    def test_scales_have_four_components(self):
        for preset in NOISE_QUALITY_PRESET_OPTIONS:
            scales = noise_quality_preset_scales(preset)
            self.assertEqual(set(scales.keys()), {"white", "pink", "quantization", "impulse"})
            for value in scales.values():
                self.assertGreaterEqual(float(value), 0.0)

    def test_scales_increase_with_noisier_preset(self):
        low = noise_quality_preset_scales("low")
        high = noise_quality_preset_scales("high")
        for component in ("white", "pink", "quantization", "impulse"):
            self.assertLess(low[component], high[component])

    def test_canonical_defaults_for_unknown(self):
        self.assertEqual(canonical_noise_quality_preset(None), DEFAULT_NOISE_QUALITY_PRESET)
        self.assertEqual(canonical_noise_quality_preset("garbage"), DEFAULT_NOISE_QUALITY_PRESET)
        self.assertEqual(canonical_noise_quality_preset("LOW"), "low")
        self.assertEqual(canonical_noise_quality_preset(" Medium "), "medium")


if __name__ == "__main__":
    unittest.main()
