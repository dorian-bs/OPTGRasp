"""Unit tests for XML builder — sensor filtering and runtime overrides."""

import os
import tempfile
import unittest
import xml.etree.ElementTree as ET

from robot_grasp.config.xml.builder import build_active_xml


# Minimal valid MuJoCo XML for testing
_MINIMAL_XML = """\
<mujoco model="test">
  <option gravity="0 0 -9.81"/>
  <worldbody>
    <body name="target_cube" pos="0 0 0.02">
      <geom name="cube_geom" type="box" size="0.02 0.02 0.02" mass="0.05" friction="0.5"/>
    </body>
    <body name="finger">
      <geom name="dist_geom_left" type="capsule" size="0.004 0.02"/>
      <geom name="dist_geom_right" type="capsule" size="0.004 0.02"/>
    </body>
  </worldbody>
  <sensor>
    <touch name="tactile_left_tip" site="tip_left"/>
    <touch name="tactile_right_tip" site="tip_right"/>
    <torque name="torque_left_j1" site="j1_left"/>
  </sensor>
</mujoco>
"""


class TestBuildActiveXmlSensorFiltering(unittest.TestCase):
    """Verify that non-active sensors are removed from output XML."""

    def setUp(self):
        self.tmpfile = tempfile.NamedTemporaryFile(suffix=".xml", delete=False, mode="w")
        self.tmpfile.write(_MINIMAL_XML)
        self.tmpfile.close()

    def tearDown(self):
        os.unlink(self.tmpfile.name)

    def test_only_active_sensors_retained(self):
        xml_str = build_active_xml(self.tmpfile.name, active_sensors=["tactile_left_tip"])
        root = ET.fromstring(xml_str)
        sensors = root.find("sensor")
        names = [child.get("name") for child in sensors]
        self.assertEqual(names, ["tactile_left_tip"])

    def test_all_sensors_retained_when_all_active(self):
        all_sensors = ["tactile_left_tip", "tactile_right_tip", "torque_left_j1"]
        xml_str = build_active_xml(self.tmpfile.name, active_sensors=all_sensors)
        root = ET.fromstring(xml_str)
        sensors = root.find("sensor")
        names = sorted(child.get("name") for child in sensors)
        self.assertEqual(names, sorted(all_sensors))

    def test_empty_active_sensors_removes_all(self):
        xml_str = build_active_xml(self.tmpfile.name, active_sensors=[])
        root = ET.fromstring(xml_str)
        sensors = root.find("sensor")
        self.assertEqual(len(list(sensors)), 0)


class TestBuildActiveXmlGravityOverride(unittest.TestCase):
    """Verify gravity scaling and direct override."""

    def setUp(self):
        self.tmpfile = tempfile.NamedTemporaryFile(suffix=".xml", delete=False, mode="w")
        self.tmpfile.write(_MINIMAL_XML)
        self.tmpfile.close()

    def tearDown(self):
        os.unlink(self.tmpfile.name)

    def test_gravity_scale_applied(self):
        xml_str = build_active_xml(self.tmpfile.name, active_sensors=[], gravity_scale=0.5)
        root = ET.fromstring(xml_str)
        option = root.find("option")
        gravity = option.get("gravity")
        parts = [float(x) for x in gravity.split()]
        # Original gz = -9.81, scaled by 0.5 → -4.905
        self.assertAlmostEqual(parts[2], -9.81 * 0.5, places=3)

    def test_gravity_scale_clamped_low(self):
        xml_str = build_active_xml(self.tmpfile.name, active_sensors=[], gravity_scale=0.01)
        root = ET.fromstring(xml_str)
        gravity = root.find("option").get("gravity")
        gz = float(gravity.split()[2])
        # Should be clamped to min=0.10 scale
        self.assertAlmostEqual(gz, -9.81 * 0.10, places=3)

    def test_direct_gravity_vector_override(self):
        xml_str = build_active_xml(self.tmpfile.name, active_sensors=[], gravity="0 0 -5.0")
        root = ET.fromstring(xml_str)
        gravity = root.find("option").get("gravity")
        self.assertEqual(gravity, "0 0 -5.0")


class TestBuildActiveXmlCubeOverride(unittest.TestCase):
    """Verify target cube parameter overrides."""

    def setUp(self):
        self.tmpfile = tempfile.NamedTemporaryFile(suffix=".xml", delete=False, mode="w")
        self.tmpfile.write(_MINIMAL_XML)
        self.tmpfile.close()

    def tearDown(self):
        os.unlink(self.tmpfile.name)

    def test_cube_mass_override(self):
        xml_str = build_active_xml(self.tmpfile.name, active_sensors=[], target_cube_mass=0.10)
        root = ET.fromstring(xml_str)
        for body in root.iter("body"):
            if body.get("name") == "target_cube":
                geom = body.find("geom")
                self.assertEqual(geom.get("mass"), "0.1")

    def test_cube_friction_override(self):
        xml_str = build_active_xml(self.tmpfile.name, active_sensors=[], target_cube_friction="1.5 0.5 0.01")
        root = ET.fromstring(xml_str)
        for body in root.iter("body"):
            if body.get("name") == "target_cube":
                geom = body.find("geom")
                self.assertEqual(geom.get("friction"), "1.5 0.5 0.01")


class TestBuildActiveXmlFingertipOverride(unittest.TestCase):
    """Verify fingertip contact parameter overrides."""

    def setUp(self):
        self.tmpfile = tempfile.NamedTemporaryFile(suffix=".xml", delete=False, mode="w")
        self.tmpfile.write(_MINIMAL_XML)
        self.tmpfile.close()

    def tearDown(self):
        os.unlink(self.tmpfile.name)

    def test_fingertip_solref_applied_to_dist_geoms(self):
        xml_str = build_active_xml(self.tmpfile.name, active_sensors=[],
                                   fingertip_solref="0.01 0.5")
        root = ET.fromstring(xml_str)
        dist_geoms = [g for g in root.iter("geom") if "dist_geom" in g.get("name", "")]
        self.assertEqual(len(dist_geoms), 2)
        for geom in dist_geoms:
            self.assertEqual(geom.get("solref"), "0.01 0.5")


_MODULAR_TIP_XML = """\
<mujoco model="modular_tip_test">
    <custom>
        <numeric name="supports_modeled_tip_blocks" data="1"/>
    </custom>
    <worldbody>
        <body name="left_tip_block_anchor" pos="0 0 -0.055">
            <geom name="left_tip_shaft_geom" type="cylinder" fromto="0 0 0 0 0 -0.055" size="0.0125"/>
            <site name="site_touch_left_tip" pos="0 0 -0.0675" size="0.0135"/>
        </body>
        <body name="right_tip_block_anchor" pos="0 0 -0.055">
            <geom name="right_tip_shaft_geom" type="cylinder" fromto="0 0 0 0 0 -0.055" size="0.0125"/>
            <site name="site_touch_right_tip" pos="0 0 -0.0675" size="0.0135"/>
        </body>
    </worldbody>
    <sensor>
        <touch name="tactile_left_tip" site="site_touch_left_tip"/>
        <touch name="tactile_right_tip" site="site_touch_right_tip"/>
    </sensor>
</mujoco>
"""


class TestBuildActiveXmlTipInjection(unittest.TestCase):
    def setUp(self):
        self.tmpfile = tempfile.NamedTemporaryFile(suffix=".xml", delete=False, mode="w")
        self.tmpfile.write(_MODULAR_TIP_XML)
        self.tmpfile.close()

    def tearDown(self):
        os.unlink(self.tmpfile.name)

    def test_injects_family_specific_soft_tip_block(self):
        cfg = {
            "tactile_left_tip": {"model": "N1_normal", "channel": 0},
            "tactile_right_tip": {"model": "ideal", "channel": 0},
        }
        xml_str = build_active_xml(
            self.tmpfile.name,
            active_sensors=["tactile_left_tip", "tactile_right_tip"],
            sensor_config=cfg,
        )
        root = ET.fromstring(xml_str)

        left_anchor = next(b for b in root.iter("body") if b.get("name") == "left_tip_block_anchor")
        right_anchor = next(b for b in root.iter("body") if b.get("name") == "right_tip_block_anchor")

        left_flex_names = {node.get("name") for node in left_anchor.findall("flexcomp")}
        self.assertIn("left_n1_tip_shaft_soft", left_flex_names)
        self.assertIn("left_n1_tip_cap_soft", left_flex_names)

        right_flex_nodes = right_anchor.findall("flexcomp")
        self.assertEqual(len(right_flex_nodes), 0)
        right_geom_names = {node.get("name") for node in right_anchor.findall("geom")}
        self.assertIn("right_tip_shaft_geom", right_geom_names)


_NON_MODULAR_TIP_XML = """\
<mujoco model="non_modular_tip_test">
    <worldbody>
        <body name="left_tip_block_anchor" pos="0 0 -0.055">
            <geom name="left_tip_shaft_geom" type="cylinder" fromto="0 0 0 0 0 -0.055" size="0.0125"/>
        </body>
    </worldbody>
    <sensor>
        <touch name="tactile_left_tip" site="site_touch_left_tip"/>
    </sensor>
</mujoco>
"""


class TestBuildActiveXmlTipInjectionGate(unittest.TestCase):
    def setUp(self):
        self.tmpfile = tempfile.NamedTemporaryFile(suffix=".xml", delete=False, mode="w")
        self.tmpfile.write(_NON_MODULAR_TIP_XML)
        self.tmpfile.close()

    def tearDown(self):
        os.unlink(self.tmpfile.name)

    def test_non_modular_xml_is_left_unchanged(self):
        cfg = {"tactile_left_tip": {"model": "A2_normal", "channel": 0}}
        xml_str = build_active_xml(
            self.tmpfile.name,
            active_sensors=["tactile_left_tip"],
            sensor_config=cfg,
        )
        root = ET.fromstring(xml_str)
        anchor = next(b for b in root.iter("body") if b.get("name") == "left_tip_block_anchor")
        self.assertEqual(len(anchor.findall("flexcomp")), 0)
        self.assertEqual(len(anchor.findall("geom")), 1)


if __name__ == "__main__":
    unittest.main()
