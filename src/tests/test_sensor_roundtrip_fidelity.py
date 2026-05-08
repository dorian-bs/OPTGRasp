"""Forward/inverse roundtrip fidelity contract for every sensor family.

Role in runtime architecture:
    Encodes the per-family invariant that ``infer_force(read(F))`` reconstructs
    the applied force ``F`` within documented tolerances. For families whose
    physics is fundamentally non-invertible (D1 high-pass), the test asserts
    the documented behavior (transient tracking + static decay) instead.
Key collaborators:
    - ``robot_grasp.robotics.sensing.models``
    - ``robot_grasp.simulator.pinch_task.PinchTaskEnv._is_modeled_soft_touch_sensor``
Invariants and safety constraints:
    - Tolerances reflect the documented forward model; failure means the
      forward and inverse paths have drifted apart and must be reconciled.
"""

from __future__ import annotations

import math
import unittest

import numpy as np

from robot_grasp.robotics.sensing.models import (
    HallEffectSensor,
    IdealSensor,
    PassiveMechanicalSensor,
    PiezoelectricSensor,
    PiezoresistiveSensor,
)


class TestSensorRoundtripFidelity(unittest.TestCase):
    """Each sensor's `infer_force` must invert its `read` within tolerance."""

    def _ramp_and_hold(self, sensor, *, dt: float = 1e-3, ramp_steps: int = 200, hold_steps: int = 200, target_n: float = 3.0, context=None):
        readings = []
        recovered = []
        forces = []
        for i in range(ramp_steps):
            f = target_n * (i + 1) / ramp_steps
            readings.append(sensor.read(f, dt=dt, context=context))
            recovered.append(sensor.infer_force(readings[-1]))
            forces.append(f)
        for _ in range(hold_steps):
            readings.append(sensor.read(target_n, dt=dt, context=context))
            recovered.append(sensor.infer_force(readings[-1]))
            forces.append(target_n)
        return np.array(forces), np.array(readings), np.array(recovered)

    def test_ideal_roundtrip_exact(self):
        """Ideal pass-through must reconstruct force exactly."""
        sensor = IdealSensor()
        forces, _, recovered = self._ramp_and_hold(sensor, target_n=2.0)
        np.testing.assert_allclose(recovered, forces, atol=1e-9)

    def test_passive_p1_roundtrip_steady_state(self):
        """P1 inverse must recover applied force to within 5% at steady-state."""
        sensor = PassiveMechanicalSensor()
        forces, _, recovered = self._ramp_and_hold(sensor, target_n=2.0)
        err = abs(recovered[-1] - forces[-1])
        self.assertLess(err, 0.05 * forces[-1])

    def test_piezoresistive_r1_roundtrip(self):
        """R1 algebraic inversion is tight at steady-state."""
        sensor = PiezoresistiveSensor()
        forces, _, recovered = self._ramp_and_hold(sensor, target_n=2.0)
        err = abs(recovered[-1] - forces[-1])
        self.assertLess(err, 0.05 * forces[-1])

    def test_d1_tracks_transient_then_decays_at_static(self):
        """D1 must track during the ramp then decay during the static hold."""
        sensor = PiezoelectricSensor(noise_v_rms=0.0)
        forces, _, recovered = self._ramp_and_hold(
            sensor, dt=1e-3, ramp_steps=200, hold_steps=2000, target_n=3.0
        )
        peak_recovered = float(np.max(np.abs(recovered[:200])))
        self.assertGreater(peak_recovered, 0.5)
        end_recovered = abs(recovered[-1])
        self.assertLess(end_recovered, peak_recovered * 0.5)

    def test_hall_h1_normal_axis_roundtrip(self):
        """H1 axial inversion recovers normal force when contact is on-axis."""
        sensor = HallEffectSensor(saturate_limits=False)
        ctx = {"contact_xy": (0.0, 0.0)}
        forces, _, recovered = self._ramp_and_hold(
            sensor, dt=1e-3, ramp_steps=300, hold_steps=300, target_n=2.0, context=ctx
        )
        err = abs(recovered[-1] - forces[-1])
        self.assertLess(err, 0.10 * max(forces[-1], 1e-6))


class TestSoftTouchRoutingPolicy(unittest.TestCase):
    """All non-ideal families must be routed through modeled soft-touch force."""

    def test_non_ideal_families_are_modeled(self):
        """Soft-touch routing routes P1/N1/A2/R1/D1; excludes ideal and H1/HALL."""
        from robot_grasp.robotics.sensing import defaults as sensor_defaults

        _EXCLUDED = {"IDEAL", "H1", "HALL"}
        for model_name, expected in {
            "p1": True,
            "n1": True,
            "a2": True,
            "r1": True,
            "d1": True,
            "h1": False,
            "hall_h1": False,
            sensor_defaults.DEFAULT_SENSOR_MODEL: False,
        }.items():
            family = sensor_defaults.infer_sensor_family(model_name)
            is_modeled = bool(family) and family.upper() not in _EXCLUDED
            self.assertEqual(
                is_modeled,
                expected,
                f"Routing policy mismatch for {model_name} (family={family})",
            )


if __name__ == "__main__":
    unittest.main()
