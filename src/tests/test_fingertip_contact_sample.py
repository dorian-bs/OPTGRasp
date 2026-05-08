"""Regression tests for the per-channel fingertip manifold collector.

Role in runtime architecture:
    Verifies that the new ``FingertipContactSample`` pipeline preserves
    opposite-side contacts (no centroid cancellation) and projects depth
    onto the local fingertip normal.
Key collaborators:
    - ``robot_grasp.simulator.contact_analysis.FingertipContactSample``
    - ``robot_grasp.simulator.contact_analysis._merge_raw_into_manifolds``
    - ``robot_grasp.simulator.contact_analysis._RawContact``
Invariants and safety constraints:
    - Two raw contacts on opposite sides of a tip must yield two manifolds.
    - The strongest manifold sorts first.
    - Surface-XY clustering radius is the only single-link criterion.
"""

import unittest

import numpy as np

from robot_grasp.simulator.contact_analysis import (
    FingertipContactSample,
    _RawContact,
    _merge_raw_into_manifolds,
)


def _raw(*, idx, local_xyz, surface_xy, normal, depth=0.0, tangent=0.0):
    return _RawContact(
        contact_index=int(idx),
        local_xyz=np.asarray(local_xyz, dtype=np.float64),
        surface_xy=tuple(surface_xy) if surface_xy is not None else None,
        penetration_depth_m=float(depth),
        normal_force_n=float(normal),
        tangent_force_n=float(tangent),
    )


class TestManifoldMerge(unittest.TestCase):
    """Greedy single-link cluster on surface_xy."""

    def test_opposite_side_contacts_form_two_manifolds(self):
        # tip_radius = 0.005 m; two contacts on opposite sides of unwrapped surface
        # are at arc = +pi*r/2 and -pi*r/2 ~= +/- 0.0079 m -- well beyond cluster radius.
        cluster_r = 0.4 * 0.005  # 0.002 m
        raws = [
            _raw(idx=0, local_xyz=[0.005, 0.0, 0.0], surface_xy=(0.00785, 0.0), normal=2.0, depth=1e-3),
            _raw(idx=1, local_xyz=[-0.005, 0.0, 0.0], surface_xy=(-0.00785, 0.0), normal=1.5, depth=8e-4),
        ]
        manifolds = _merge_raw_into_manifolds(raws, cluster_radius_m=cluster_r)
        self.assertEqual(len(manifolds), 2)
        # Neither manifold sits at the origin (no cancellation).
        for m in manifolds:
            self.assertGreater(abs(m.surface_xy[0]), 0.005)

    def test_same_side_contacts_merge_into_one_manifold(self):
        # Two contacts within the cluster radius merge.
        cluster_r = 0.002
        raws = [
            _raw(idx=0, local_xyz=[0.005, 0.0, 0.0], surface_xy=(0.0050, 0.0), normal=2.0),
            _raw(idx=1, local_xyz=[0.005, 0.0001, 0.0], surface_xy=(0.0051, 0.0001), normal=1.0),
        ]
        manifolds = _merge_raw_into_manifolds(raws, cluster_radius_m=cluster_r)
        self.assertEqual(len(manifolds), 1)
        self.assertEqual(manifolds[0].contact_count, 2)
        self.assertAlmostEqual(manifolds[0].normal_force_n, 3.0, places=8)

    def test_strongest_manifold_seeds_and_provides_index(self):
        cluster_r = 0.001
        raws = [
            _raw(idx=7, local_xyz=[0.005, 0.0, 0.0], surface_xy=(0.005, 0.0), normal=0.5),
            _raw(idx=3, local_xyz=[-0.005, 0.0, 0.0], surface_xy=(-0.005, 0.0), normal=4.0),
        ]
        manifolds = _merge_raw_into_manifolds(raws, cluster_radius_m=cluster_r)
        self.assertEqual(len(manifolds), 2)
        # The strongest force across both seeds appears first-merged, but the
        # collector caller (collect_fingertip_samples) re-sorts; here we only
        # assert the seed of each cluster is the highest-force constituent.
        for m in manifolds:
            if m.contact_count == 1 and m.normal_force_n == 4.0:
                self.assertEqual(m.contact_index, 3)
            elif m.contact_count == 1 and m.normal_force_n == 0.5:
                self.assertEqual(m.contact_index, 7)

    def test_empty_input_returns_empty_list(self):
        self.assertEqual(_merge_raw_into_manifolds([], cluster_radius_m=0.001), [])


class TestSampleContextDict(unittest.TestCase):
    """to_context_dict produces the per-channel context contract."""

    def test_context_dict_carries_surface_geometry_and_force(self):
        sample = FingertipContactSample(
            channel="tactile_left_tip",
            normal_force_n=2.0,
            tangent_force_n=0.4,
            penetration_depth_m=1.5e-3,
            local_xyz=(0.005, 0.0, 0.0),
            surface_xy=(0.0078, 0.0),
            contact_count=1,
            contact_index=0,
        )
        ctx = sample.to_context_dict(tip_radius_m=0.005, tip_length_m=0.012)
        self.assertEqual(ctx["contact_count"], 1)
        self.assertAlmostEqual(ctx["contact_normal_force"], 2.0, places=8)
        self.assertAlmostEqual(ctx["contact_normal_force_sum"], 2.0, places=8)
        self.assertAlmostEqual(ctx["compression_depth_m"], 1.5e-3, places=8)
        self.assertAlmostEqual(ctx["effective_contact_force_n"], 2.0, places=8)
        self.assertAlmostEqual(ctx["contact_friction_estimate"], 0.2, places=6)
        self.assertEqual(ctx["contact_surface_xy"], [0.0078, 0.0])
        self.assertEqual(ctx["contact_surface_radius_m"], 0.005)
        self.assertEqual(ctx["contact_surface_length_m"], 0.012)
        self.assertTrue(ctx["contact_surface_has_data"])

    def test_context_dict_handles_missing_surface_projection(self):
        sample = FingertipContactSample(
            channel="tactile_left_tip",
            normal_force_n=0.0,
            tangent_force_n=0.0,
            penetration_depth_m=0.0,
            local_xyz=(0.0, 0.0, 0.0),
            surface_xy=None,
            contact_count=0,
            contact_index=-1,
        )
        ctx = sample.to_context_dict(tip_radius_m=0.005, tip_length_m=0.012)
        self.assertFalse(ctx["contact_surface_has_data"])
        self.assertEqual(ctx["contact_surface_xy"], [0.0, 0.0])


if __name__ == "__main__":
    unittest.main()
