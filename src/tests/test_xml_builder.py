"""Unit tests for XML builder — sensor filtering and tip injection."""

import os
import tempfile
import unittest
import xml.etree.ElementTree as ET

from robot_grasp.config.xml.builder import build_active_xml
from robot_grasp.config.xml.tip_injection import xml_supports_modeled_tip_blocks_from_root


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
            "tactile_left_tip": {"model": "N1", "channel": 0},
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
        self.assertIn("left_n1_tip_soft", left_flex_names)
        self.assertEqual(len(left_flex_names), 1)

        right_flex_nodes = right_anchor.findall("flexcomp")
        self.assertEqual(len(right_flex_nodes), 0)
        right_geom_names = {node.get("name") for node in right_anchor.findall("geom")}
        self.assertIn("right_tip_shaft_geom", right_geom_names)

    def test_injects_tip_xml_param_overrides_from_sensor_config(self):
        cfg = {
            "tactile_left_tip": {
                "model": "N1",
                "channel": 0,
                "tip_xml": {
                    "params": {
                        "young": "5.5e4",
                        "damping": "0.11",
                        "tip_site_size": "0.0200",
                    }
                },
            },
            "tactile_right_tip": {"model": "ideal", "channel": 0},
        }

        xml_str = build_active_xml(
            self.tmpfile.name,
            active_sensors=["tactile_left_tip", "tactile_right_tip"],
            sensor_config=cfg,
        )
        root = ET.fromstring(xml_str)

        left_anchor = next(b for b in root.iter("body") if b.get("name") == "left_tip_block_anchor")
        tip_soft = next(f for f in left_anchor.findall("flexcomp") if f.get("name") == "left_n1_tip_soft")
        elasticity = tip_soft.find("elasticity")
        self.assertIsNotNone(elasticity)
        self.assertEqual(elasticity.get("young"), "5.5e4")
        self.assertEqual(elasticity.get("damping"), "0.11")

        tip_site = next(s for s in left_anchor.findall("site") if s.get("name") == "site_touch_left_tip")
        self.assertEqual(tip_site.get("size"), "0.0200")

    def test_n1_single_tip_is_embedded_with_internal_touch_site(self):
        cfg = {
            "tactile_left_tip": {"model": "N1", "channel": 0},
            "tactile_right_tip": {"model": "ideal", "channel": 0},
        }
        xml_str = build_active_xml(
            self.tmpfile.name,
            active_sensors=["tactile_left_tip", "tactile_right_tip"],
            sensor_config=cfg,
        )
        root = ET.fromstring(xml_str)

        left_anchor = next(b for b in root.iter("body") if b.get("name") == "left_tip_block_anchor")
        tip_soft = next(f for f in left_anchor.findall("flexcomp") if f.get("name") == "left_n1_tip_soft")
        distal_geom = next(g for g in left_anchor.findall("geom") if g.get("name") == "left_distal_link_geom")
        tip_site = next(s for s in left_anchor.findall("site") if s.get("name") == "site_touch_left_tip")

        self.assertEqual(distal_geom.get("type"), "cylinder")
        self.assertEqual(distal_geom.get("size"), "0.0125")
        self.assertEqual(tip_soft.get("dof"), "trilinear")
        self.assertEqual(tip_soft.get("dim"), "3")
        self.assertEqual(tip_soft.get("euler"), "180 0 0")
        self.assertEqual(tip_soft.find("pin").get("id"), "1 3 5 7")
        self.assertEqual(tip_soft.get("pos"), "0 0 -0.032")
        self.assertEqual(tip_site.get("pos"), "0 0 -0.055")

    def test_positive_axis_uses_proximal_pin_layers(self):
        xml_positive = _MODULAR_TIP_XML.replace("-0.055", "0.055").replace("-0.0675", "0.0675")
        with tempfile.NamedTemporaryFile(suffix=".xml", delete=False, mode="w") as handle:
            handle.write(xml_positive)
            xml_path = handle.name

        try:
            cfg = {
                "tactile_left_tip": {"model": "N1", "channel": 0},
                "tactile_right_tip": {"model": "ideal", "channel": 0},
            }
            xml_str = build_active_xml(
                xml_path,
                active_sensors=["tactile_left_tip", "tactile_right_tip"],
                sensor_config=cfg,
            )
            root = ET.fromstring(xml_str)

            left_anchor = next(b for b in root.iter("body") if b.get("name") == "left_tip_block_anchor")
            tip_soft = next(f for f in left_anchor.findall("flexcomp") if f.get("name") == "left_n1_tip_soft")

            self.assertEqual(tip_soft.find("pin").get("id"), "0 2 4 6")
            self.assertEqual(tip_soft.get("euler"), "0 0 0")
        finally:
            os.unlink(xml_path)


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
        cfg = {"tactile_left_tip": {"model": "A2", "channel": 0}}
        xml_str = build_active_xml(
            self.tmpfile.name,
            active_sensors=["tactile_left_tip"],
            sensor_config=cfg,
        )
        root = ET.fromstring(xml_str)
        anchor = next(b for b in root.iter("body") if b.get("name") == "left_tip_block_anchor")
        self.assertEqual(len(anchor.findall("flexcomp")), 0)
        self.assertEqual(len(anchor.findall("geom")), 1)

    def test_modeled_tip_gate_accepts_alias_and_ignores_disabled_duplicate(self):
        xml_text = """\
<mujoco model="gated_tip_test">
    <custom>
        <numeric name="supports_modeled_tip_blocks" data="0"/>
        <numeric name="supports_modeled_tips" data="1"/>
    </custom>
</mujoco>
"""
        root = ET.fromstring(xml_text)
        self.assertTrue(xml_supports_modeled_tip_blocks_from_root(root))


if __name__ == "__main__":
    unittest.main()
