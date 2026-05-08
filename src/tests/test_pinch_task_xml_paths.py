"""Regression and contract coverage for tests.test_pinch_task_xml_paths.

Role in runtime architecture:
    Verifies deterministic behavior and regression contracts for runtime-critical modules.
Key collaborators:
    - `robot_grasp.simulator.pinch_task.PinchTaskEnv`
    - `robot_grasp.simulator.pinch_task._detect_soft_touch_sensor_names`
    - `robot_grasp.simulator.pinch_task._prepare_xml_string_for_loading`
Invariants and safety constraints:
    - Tests should encode deterministic and realism-critical contracts as explicit assertions.
    - Avoid brittle checks that depend on nondeterministic ordering or timing side effects.
"""


from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET
import mujoco
from unittest import mock

import numpy as np

from robot_grasp.simulator.pinch_task import (
  PinchTaskEnv,
  _detect_soft_touch_sensor_names,
  _prepare_xml_string_for_loading,
)
from robot_grasp.simulator.contact_analysis import FingertipContactSample


def _make_manifold(
    *,
    channel="tactile_left_tip",
    normal_force_n=0.0,
    tangent_force_n=0.0,
    penetration_depth_m=0.0,
    local_xyz=(0.0, 0.0, 0.0),
    surface_xy=(0.0, 0.0),
    contact_count=1,
    contact_index=0,
):
    return FingertipContactSample(
        channel=channel,
        normal_force_n=float(normal_force_n),
        tangent_force_n=float(tangent_force_n),
        penetration_depth_m=float(penetration_depth_m),
        local_xyz=tuple(float(v) for v in local_xyz),
        surface_xy=None if surface_xy is None else (float(surface_xy[0]), float(surface_xy[1])),
        contact_count=int(contact_count),
        contact_index=int(contact_index),
    )

# ---------------------------------------------------------------------------
# Shared minimal XML constants
# ---------------------------------------------------------------------------

_MINIMAL_SINGLE_FINGER_XML = """\
<mujoco model="test_single_finger">
  <worldbody>
    <body name="finger">
      <geom name="pad" type="box" size="0.01 0.01 0.01" pos="0 0 0.01"/>
      <site name="site_touch_left_tip" pos="0 0 0.02" size="0.003" type="sphere"/>
    </body>
  </worldbody>
  <sensor>
    <touch name="tactile_left_tip" site="site_touch_left_tip"/>
  </sensor>
</mujoco>"""

_MINIMAL_DUAL_FINGER_XML = """\
<mujoco model="test_dual_finger">
  <worldbody>
    <body name="finger_left">
      <site name="site_touch_left_tip" pos="0 0 0.02" size="0.003" type="sphere"/>
    </body>
    <body name="finger_right">
      <site name="site_touch_right_tip" pos="0 0 0.02" size="0.003" type="sphere"/>
    </body>
  </worldbody>
  <sensor>
    <touch name="tactile_left_tip" site="site_touch_left_tip"/>
    <touch name="tactile_right_tip" site="site_touch_right_tip"/>
  </sensor>
</mujoco>"""


class TestPinchTaskXmlPathResolution(unittest.TestCase):
    """Validate XML path absolutization and compiler attribute resolution for scene loading."""
    def test_relative_paths_are_absolutized_from_xml_dir(self):
        """Validate relative paths are absolutized from xml dir."""
        xml_in = """\
<mujoco model="test">
  <compiler meshdir="assets" texturedir="textures"/>
  <include file="parts/hand.xml"/>
  <asset>
    <mesh name="driver" file="driver.stl"/>
    <mesh name="driver2" file="assets/driver2.stl"/>
    <texture name="env" type="cube" file="skybox.png"/>
  </asset>
</mujoco>
"""
        with tempfile.TemporaryDirectory() as tmp_dir:
            xml_path = Path(tmp_dir) / "scene" / "model.xml"
            xml_path.parent.mkdir(parents=True, exist_ok=True)
            xml_path.write_text(xml_in, encoding="utf-8")

            xml_out = _prepare_xml_string_for_loading(xml_in, xml_path=str(xml_path))
            root = ET.fromstring(xml_out)

            compiler = root.find("compiler")
            self.assertIsNotNone(compiler)
            self.assertEqual(compiler.get("meshdir"), str((xml_path.parent / "assets").resolve()))
            self.assertEqual(compiler.get("texturedir"), str((xml_path.parent / "textures").resolve()))

            include = root.find("include")
            mesh = root.find("./asset/mesh")
            mesh2 = root.findall("./asset/mesh")[1]
            tex = root.find("./asset/texture")
            self.assertIsNotNone(include)
            self.assertIsNotNone(mesh)
            self.assertIsNotNone(mesh2)
            self.assertIsNotNone(tex)
            self.assertEqual(include.get("file"), str((xml_path.parent / "parts/hand.xml").resolve()))
            self.assertEqual(mesh.get("file"), "driver.stl")
            self.assertEqual(mesh2.get("file"), str((xml_path.parent / "assets/driver2.stl").resolve()))
            self.assertEqual(tex.get("file"), "skybox.png")

    def test_missing_xml_path_keeps_string_unchanged(self):
        """Validate missing xml path keeps string unchanged."""
        xml_in = """\
<mujoco model="test">
  <asset>
    <mesh file="driver.stl"/>
  </asset>
</mujoco>
"""
        self.assertEqual(_prepare_xml_string_for_loading(xml_in, xml_path=None), xml_in)

    def test_step_routes_through_step_physics(self):
        """Validate step routes through step physics and returns observations."""
        env = PinchTaskEnv.__new__(PinchTaskEnv)
        call_log = {}

        def _fake_step_physics(action=None, nstep=1):
            call_log["action"] = action
            call_log["nstep"] = int(nstep)

        env.step_physics = _fake_step_physics
        env._get_observations = lambda: {"ok": 1.0}

        obs = PinchTaskEnv.step(env, action=np.array([0.2], dtype=np.float64))

        self.assertIsInstance(call_log.get("action"), np.ndarray)
        self.assertEqual(call_log.get("nstep"), 1)
        self.assertEqual(obs, {"ok": 1.0})

    def test_detect_soft_touch_sensor_names_finds_flexcomp_sites(self):
        """Validate detect soft touch sensor names finds flexcomp sites."""
        xml_in = """\
<mujoco model="soft_tip_test">
  <worldbody>
    <body name="finger">
      <body name="left_tip">
        <site name="site_touch_left" pos="0 0 0" size="0.01" type="sphere"/>
        <flexcomp name="left_soft" type="ellipsoid" count="3 3 3" spacing="0.005" mass="0.01" radius="0.001"/>
      </body>
      <body name="right_tip">
        <site name="site_touch_right" pos="0 0 0" size="0.01" type="sphere"/>
      </body>
    </body>
  </worldbody>
  <sensor>
    <touch name="tactile_left_tip" site="site_touch_left"/>
    <touch name="tactile_right_tip" site="site_touch_right"/>
  </sensor>
</mujoco>
"""
        names = _detect_soft_touch_sensor_names(xml_in)
        self.assertEqual(names, {"tactile_left_tip"})

    def test_detect_soft_touch_sensor_names_returns_empty_without_sensor_block(self):
        """Validate detect soft touch sensor names returns empty without sensor block."""
        xml_in = """\
<mujoco model="soft_tip_test">
  <worldbody>
    <body name="finger">
      <body name="left_tip">
        <site name="site_touch_left" pos="0 0 0" size="0.01" type="sphere"/>
        <flexcomp name="left_soft" type="ellipsoid" count="3 3 3" spacing="0.005" mass="0.01" radius="0.001"/>
      </body>
    </body>
  </worldbody>
</mujoco>
"""
        self.assertEqual(_detect_soft_touch_sensor_names(xml_in), set())

    def test_get_observations_exports_modeled_ideal_force_map(self):
        """Validate get observations exports modeled ideal force map."""
        xml_in = _MINIMAL_SINGLE_FINGER_XML.replace(
            'model="test_single_finger"', 'model="ideal_force_map_test"'
        )
        env = PinchTaskEnv(
            xml_in,
            sensor_config={"tactile_left_tip": {"model": "N1", "channel": 0}},
            load_from_path=False,
        )
        env._is_modeled_soft_touch_sensor = lambda sensor_name: str(sensor_name) == "tactile_left_tip"
        env._build_contact_context = lambda sensor_name, raw_scalar=None: {
            "effective_contact_force_n": 1.9,
            "compression_depth_m": 6e-4,
        }

        obs = env._get_observations()
        ideal_map = obs.get("__ideal_forces__", {})

        self.assertIsInstance(ideal_map, dict)
        self.assertIn("tactile_left_tip", ideal_map)
        self.assertAlmostEqual(float(ideal_map["tactile_left_tip"]), 1.9, places=6)

    def test_modeled_contact_context_is_zero_without_near_contact(self):
        """Validate modeled contact context is zero without near contact."""
        xml_in = _MINIMAL_SINGLE_FINGER_XML.replace(
            'model="test_single_finger"', 'model="idle_touch_guard_test"'
        )
        env = PinchTaskEnv(
            xml_in,
            sensor_config={"tactile_left_tip": {"model": "N1", "channel": 0}},
            load_from_path=False,
        )
        env._is_modeled_soft_touch_sensor = lambda sensor_name: str(sensor_name) == "tactile_left_tip"
        env._is_n1_soft_touch_sensor = lambda sensor_name: str(sensor_name) == "tactile_left_tip"
        env._get_fingertip_manifolds = lambda sensor_name: []

        ctx = env._build_contact_context("tactile_left_tip", raw_scalar=2.5)

        self.assertIsInstance(ctx, dict)
        self.assertAlmostEqual(float(ctx.get("contact_normal_force", -1.0)), 0.0, places=8)
        self.assertAlmostEqual(float(ctx.get("effective_contact_force_n", -1.0)), 0.0, places=8)
        self.assertAlmostEqual(float(ctx.get("compression_depth_m", -1.0)), 0.0, places=8)

    def test_modeled_effective_force_prefers_raw_touch_over_single_contact_normal(self):
        """Validate modeled effective force prefers raw touch over single contact normal."""
        xml_in = _MINIMAL_SINGLE_FINGER_XML.replace(
            'model="test_single_finger"', 'model="ideal_force_priority_test"'
        )
        env = PinchTaskEnv(
            xml_in,
            sensor_config={"tactile_left_tip": {"model": "N1", "channel": 0}},
            load_from_path=False,
        )
        env._is_modeled_soft_touch_sensor = lambda sensor_name: str(sensor_name) == "tactile_left_tip"
        env._is_n1_soft_touch_sensor = lambda sensor_name: str(sensor_name) == "tactile_left_tip"
        env._get_fingertip_manifolds = lambda sensor_name: [
            _make_manifold(normal_force_n=1.4, contact_count=1, contact_index=0),
        ]

        with mock.patch("robot_grasp.simulator.pinch_task.mujoco.mj_contactForce") as mock_force:
            def _fill_wrench(_model, _data, _contact_idx, wrench):
                wrench[:] = 0.0
                wrench[0] = 1.4

            mock_force.side_effect = _fill_wrench
            ctx = env._build_contact_context("tactile_left_tip", raw_scalar=15.0)

        self.assertIsInstance(ctx, dict)
        self.assertAlmostEqual(float(ctx.get("contact_normal_force", -1.0)), 1.4, places=8)
        self.assertAlmostEqual(float(ctx.get("contact_normal_force_sum", -1.0)), 1.4, places=8)
        self.assertAlmostEqual(float(ctx.get("effective_contact_force_n", -1.0)), 15.0, places=8)

    def test_modeled_effective_force_promotes_contact_sum_when_raw_under_reports(self):
        """Validate modeled effective force promotes contact sum when raw under reports."""
        xml_in = _MINIMAL_SINGLE_FINGER_XML.replace(
            'model="test_single_finger"', 'model="ideal_force_underreport_test"'
        )
        env = PinchTaskEnv(
            xml_in,
            sensor_config={"tactile_left_tip": {"model": "N1", "channel": 0}},
            load_from_path=False,
        )
        env._is_modeled_soft_touch_sensor = lambda sensor_name: str(sensor_name) == "tactile_left_tip"
        env._is_n1_soft_touch_sensor = lambda sensor_name: str(sensor_name) == "tactile_left_tip"
        env._get_fingertip_manifolds = lambda sensor_name: [
            _make_manifold(normal_force_n=1.2, contact_count=3, contact_index=0),
        ]

        with mock.patch("robot_grasp.simulator.pinch_task.mujoco.mj_contactForce") as mock_force:
            def _fill_wrench(_model, _data, _contact_idx, wrench):
                wrench[:] = 0.0

            mock_force.side_effect = _fill_wrench
            ctx = env._build_contact_context("tactile_left_tip", raw_scalar=0.03)

        self.assertIsInstance(ctx, dict)
        self.assertAlmostEqual(float(ctx.get("contact_normal_force", -1.0)), 1.2, places=8)
        self.assertAlmostEqual(float(ctx.get("contact_normal_force_sum", -1.0)), 1.2, places=8)
        self.assertAlmostEqual(float(ctx.get("effective_contact_force_n", -1.0)), 1.2, places=8)
        self.assertEqual(int(ctx.get("contact_count", -1)), 3)

    def test_modeled_effective_force_is_clipped_to_stability_cap(self):
        """Validate modeled effective force is clipped to stability cap."""
        xml_in = _MINIMAL_SINGLE_FINGER_XML.replace(
            'model="test_single_finger"', 'model="ideal_force_clip_test"'
        )
        env = PinchTaskEnv(
            xml_in,
            sensor_config={"tactile_left_tip": {"model": "N1", "channel": 0}},
            load_from_path=False,
            ideal_force_clip_n=200.0,
        )
        env._is_modeled_soft_touch_sensor = lambda sensor_name: str(sensor_name) == "tactile_left_tip"
        env._is_n1_soft_touch_sensor = lambda sensor_name: str(sensor_name) == "tactile_left_tip"
        env._get_fingertip_manifolds = lambda sensor_name: [
            _make_manifold(normal_force_n=350.0, contact_count=4, contact_index=0),
        ]

        with mock.patch("robot_grasp.simulator.pinch_task.mujoco.mj_contactForce") as mock_force:
            def _fill_wrench(_model, _data, _contact_idx, wrench):
                wrench[:] = 0.0

            mock_force.side_effect = _fill_wrench
            ctx = env._build_contact_context("tactile_left_tip", raw_scalar=0.02)

        self.assertIsInstance(ctx, dict)
        self.assertAlmostEqual(float(ctx.get("effective_contact_force_n", -1.0)), 200.0, places=8)

    def test_contact_filter_ignores_internal_flex_rigid_branch_contacts(self):
        """Validate contact filter ignores internal flex rigid branch contacts."""
        xml_in = _MINIMAL_SINGLE_FINGER_XML.replace(
            'model="test_single_finger"', 'model="internal_contact_filter_test"'
        )
        env = PinchTaskEnv(
            xml_in,
            sensor_config={"tactile_left_tip": {"model": "N1", "channel": 0}},
            load_from_path=False,
        )

        site_body_id = int(env._sensor_site_body_ids.get("tactile_left_tip", -1))
        self.assertGreaterEqual(site_body_id, 0)

        pad_geom_id = int(mujoco.mj_name2id(env.model, mujoco.mjtObj.mjOBJ_GEOM, "pad"))
        self.assertGreaterEqual(pad_geom_id, 0)

        env.data = mock.Mock()
        env.data.contact = [mock.Mock(geom1=-1, geom2=pad_geom_id)]

        touches_branch = env._contact_touches_site_branch(0, site_body_id)
        self.assertFalse(touches_branch)

    def test_surface_projection_maps_cylinder_region(self):
        """Validate surface projection maps cylinder region."""
        xml_in = _MINIMAL_SINGLE_FINGER_XML.replace(
            'model="test_single_finger"', 'model="surface_projection_cylinder_test"'
        )
        env = PinchTaskEnv(
            xml_in,
            sensor_config={"tactile_left_tip": {"model": "A2", "channel": 0}},
            load_from_path=False,
        )

        r = float(env._sensor_tip_radius_m("tactile_left_tip"))
        proj = env._surface_projection_xy("tactile_left_tip", np.array([r, 0.0, 0.0], dtype=np.float64))

        self.assertIsInstance(proj, list)
        self.assertAlmostEqual(float(proj[0]), 0.0, places=8)
        self.assertAlmostEqual(float(proj[1]), 0.0, places=8)

    def test_surface_projection_maps_distal_cap_region(self):
        """Validate surface projection maps distal cap region."""
        xml_in = _MINIMAL_SINGLE_FINGER_XML.replace(
            'model="test_single_finger"', 'model="surface_projection_cap_test"'
        )
        env = PinchTaskEnv(
            xml_in,
            sensor_config={"tactile_left_tip": {"model": "A2", "channel": 0}},
            load_from_path=False,
        )

        r = float(env._sensor_tip_radius_m("tactile_left_tip"))
        half_len = 0.5 * float(env._sensor_tip_length_m("tactile_left_tip"))
        proj = env._surface_projection_xy(
            "tactile_left_tip",
            np.array([0.0, 0.0, half_len + r], dtype=np.float64),
        )

        self.assertIsInstance(proj, list)
        self.assertAlmostEqual(float(proj[0]), 0.0, places=8)
        self.assertAlmostEqual(float(proj[1]), half_len + r, places=8)

    def test_surface_projection_maps_negative_cap_region(self):
        """Validate surface projection maps negative cap region."""
        xml_in = _MINIMAL_SINGLE_FINGER_XML.replace(
            'model="test_single_finger"', 'model="surface_projection_negative_cap_test"'
        )
        env = PinchTaskEnv(
            xml_in,
            sensor_config={"tactile_left_tip": {"model": "A2", "channel": 0}},
            load_from_path=False,
        )

        r = float(env._sensor_tip_radius_m("tactile_left_tip"))
        half_len = 0.5 * float(env._sensor_tip_length_m("tactile_left_tip"))
        proj = env._surface_projection_xy(
            "tactile_left_tip",
            np.array([0.0, 0.0, -half_len - r], dtype=np.float64),
        )

        self.assertIsInstance(proj, list)
        self.assertAlmostEqual(float(proj[0]), 0.0, places=8)
        self.assertAlmostEqual(float(proj[1]), -half_len - r, places=8)

    def test_surface_projection_canonicalizes_right_tip_half_turn(self):
        """Validate surface projection canonicalizes right tip half turn."""
        xml_in = _MINIMAL_DUAL_FINGER_XML.replace(
            'model="test_dual_finger"', 'model="surface_projection_right_canonical_test"'
        )
        env = PinchTaskEnv(
            xml_in,
            sensor_config={
                "tactile_left_tip": {"model": "A2", "channel": 0},
                "tactile_right_tip": {"model": "A2", "channel": 1},
            },
            load_from_path=False,
        )

        r = float(env._sensor_tip_radius_m("tactile_right_tip"))
        proj = env._surface_projection_xy("tactile_right_tip", np.array([-r, 0.0, 0.0], dtype=np.float64))

        self.assertIsInstance(proj, list)
        self.assertAlmostEqual(float(proj[0]), 0.0, places=8)
        self.assertAlmostEqual(float(proj[1]), 0.0, places=8)

    def test_surface_projection_left_right_symmetric_for_mirrored_inputs(self):
        """Mirrored local coords on left/right tips produce mirrored arc coordinates."""
        xml_in = _MINIMAL_DUAL_FINGER_XML.replace(
            'model="test_dual_finger"', 'model="surface_projection_lr_mirror_test"'
        )
        env = PinchTaskEnv(
            xml_in,
            sensor_config={
                "tactile_left_tip": {"model": "A2", "channel": 0},
                "tactile_right_tip": {"model": "A2", "channel": 1},
            },
            load_from_path=False,
        )
        r_left = float(env._sensor_tip_radius_m("tactile_left_tip"))
        r_right = float(env._sensor_tip_radius_m("tactile_right_tip"))
        # Same axial slice, x>0 on left and x<0 on right (mirrored across the
        # body) should both land on the same arc coordinate after the right-tip
        # canonicalization.
        local_left = np.array([0.6 * r_left, 0.4 * r_left, 0.0], dtype=np.float64)
        local_right = np.array([-0.6 * r_right, -0.4 * r_right, 0.0], dtype=np.float64)
        proj_left = env._surface_projection_xy("tactile_left_tip", local_left)
        proj_right = env._surface_projection_xy("tactile_right_tip", local_right)
        self.assertAlmostEqual(float(proj_left[0]), float(proj_right[0]), places=8)
        self.assertAlmostEqual(float(proj_left[1]), float(proj_right[1]), places=8)

    def test_weighted_local_point_uses_site_frame_anchor(self):
        """Validate weighted local point uses site frame anchor."""
        xml_in = _MINIMAL_SINGLE_FINGER_XML.replace(
            'model="test_single_finger"', 'model="weighted_local_site_frame_test"'
        )
        env = PinchTaskEnv(
            xml_in,
            sensor_config={"tactile_left_tip": {"model": "A2", "channel": 0}},
            load_from_path=False,
        )
        site_id = int(env._sensor_site_ids.get("tactile_left_tip", -1))
        site_body_id = int(env._sensor_site_body_ids.get("tactile_left_tip", -1))
        self.assertGreaterEqual(site_id, 0)
        self.assertGreaterEqual(site_body_id, 0)

        contact_pos = np.array([1.1, 2.0, 3.0], dtype=np.float64)
        env.data = mock.Mock()
        env.data.ncon = 1
        env.data.contact = [mock.Mock(pos=contact_pos, geom1=0, geom2=1)]
        env.data.site_xpos = np.array([[1.0, 2.0, 3.0]], dtype=np.float64)
        env.data.site_xmat = np.array([[1.0, 0.0, 0.0,
                                        0.0, 1.0, 0.0,
                                        0.0, 0.0, 1.0]], dtype=np.float64)
        env._contact_touches_site_branch = lambda idx, bid: (int(idx) == 0 and int(bid) == site_body_id)

        with mock.patch("robot_grasp.simulator.pinch_task.mujoco.mj_contactForce") as mock_force:
            def _fill_wrench(_model, _data, _contact_idx, wrench):
                wrench[:] = 0.0
                wrench[0] = 2.0

            mock_force.side_effect = _fill_wrench
            metrics = env._scan_contact_metrics_for_site("tactile_left_tip", site_id)
            local_xyz = metrics.get("weighted_local")
            total_force = float(metrics.get("weighted_force_sum", 0.0))
            used = int(metrics.get("weighted_count", 0))

        self.assertIsNotNone(local_xyz)
        self.assertAlmostEqual(float(local_xyz[0]), 0.1, places=8)
        self.assertAlmostEqual(float(local_xyz[1]), 0.0, places=8)
        self.assertAlmostEqual(float(local_xyz[2]), 0.0, places=8)
        self.assertAlmostEqual(float(total_force), 2.0, places=8)
        self.assertEqual(int(used), 1)


if __name__ == "__main__":
    unittest.main()
