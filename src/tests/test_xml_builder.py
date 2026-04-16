"""Regression and contract coverage for tests.test_xml_builder.

Role in runtime architecture:
    Verifies deterministic behavior and regression contracts for runtime-critical modules.
Key collaborators:
    - `robot_grasp.config.xml.builder.build_active_xml`
    - `robot_grasp.config.xml.tip_injection.xml_supports_modeled_tip_blocks_from_root`
    - `robot_grasp.robotics.sensing.defaults`
Invariants and safety constraints:
    - Tests should encode deterministic and realism-critical contracts as explicit assertions.
    - Avoid brittle checks that depend on nondeterministic ordering or timing side effects.
"""


import os
import tempfile
import unittest
import xml.etree.ElementTree as ET

from robot_grasp.config.xml.builder import build_active_xml
from robot_grasp.robotics.sensing.xml_injection import xml_supports_modeled_tip_blocks_from_root
from robot_grasp.robotics.sensing import defaults as sensor_defaults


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
        """Execute setUp."""
        self.tmpfile = tempfile.NamedTemporaryFile(suffix=".xml", delete=False, mode="w")
        self.tmpfile.write(_MINIMAL_XML)
        self.tmpfile.close()

    def tearDown(self):
        """Execute tearDown."""
        os.unlink(self.tmpfile.name)

    def test_only_active_sensors_retained(self):
        """Validate only active sensors retained."""
        xml_str = build_active_xml(self.tmpfile.name, active_sensors=["tactile_left_tip"])
        root = ET.fromstring(xml_str)
        sensors = root.find("sensor")
        names = [child.get("name") for child in sensors]
        self.assertEqual(names, ["tactile_left_tip"])

    def test_all_sensors_retained_when_all_active(self):
        """Validate all sensors retained when all active."""
        all_sensors = ["tactile_left_tip", "tactile_right_tip", "torque_left_j1"]
        xml_str = build_active_xml(self.tmpfile.name, active_sensors=all_sensors)
        root = ET.fromstring(xml_str)
        sensors = root.find("sensor")
        names = sorted(child.get("name") for child in sensors)
        self.assertEqual(names, sorted(all_sensors))

    def test_empty_active_sensors_removes_all(self):
        """Validate empty active sensors removes all."""
        xml_str = build_active_xml(self.tmpfile.name, active_sensors=[])
        root = ET.fromstring(xml_str)
        sensors = root.find("sensor")
        self.assertEqual(len(list(sensors)), 0)

    def test_object_material_preset_updates_target_cube_contact_fields(self):
        """Validate object material preset updates target cube contact fields."""
        xml_str = build_active_xml(
            self.tmpfile.name,
            active_sensors=["tactile_left_tip"],
            object_material_params={
                "friction": "0.55 0.08 0.003",
                "solref": "0.040 0.95",
                "solimp": "0.90 0.96 0.0020 0.5 2",
            },
        )
        root = ET.fromstring(xml_str)
        cube_geom = root.find(".//geom[@name='cube_geom']")
        self.assertIsNotNone(cube_geom)

        expected = {
            "friction": "0.55 0.08 0.003",
            "solref": "0.040 0.95",
            "solimp": "0.90 0.96 0.0020 0.5 2",
        }
        self.assertEqual(cube_geom.get("friction"), expected["friction"])
        self.assertEqual(cube_geom.get("solref"), expected["solref"])
        self.assertEqual(cube_geom.get("solimp"), expected["solimp"])

    def test_missing_object_material_params_keeps_original_object_contact_fields(self):
        """Validate missing object material params keeps original object contact fields."""
        xml_str = build_active_xml(
            self.tmpfile.name,
            active_sensors=["tactile_left_tip"],
            object_material_params=None,
        )
        root = ET.fromstring(xml_str)
        cube_geom = root.find(".//geom[@name='cube_geom']")
        self.assertIsNotNone(cube_geom)
        self.assertEqual(cube_geom.get("friction"), "0.5")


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
    """Validate family-specific soft tip block injection into modular XML scenes."""
    def setUp(self):
        """Execute setUp."""
        self.tmpfile = tempfile.NamedTemporaryFile(suffix=".xml", delete=False, mode="w")
        self.tmpfile.write(_MODULAR_TIP_XML)
        self.tmpfile.close()

    def tearDown(self):
        """Execute tearDown."""
        os.unlink(self.tmpfile.name)

    def test_injects_family_specific_soft_tip_block(self):
        """Validate injects family specific soft tip block."""
        cfg = {
            "tactile_left_tip": {"model": "N1", "channel": 0, "tip_body": "flexcomp"},
            "tactile_right_tip": {"model": "ideal", "channel": 0, "tip_body": "flexcomp"},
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
        self.assertEqual(len(right_flex_nodes), 1)
        self.assertEqual(right_flex_nodes[0].get("name"), "right_ideal_tip_soft")
        right_geom_names = {node.get("name") for node in right_anchor.findall("geom")}
        self.assertIn("right_distal_link_geom", right_geom_names)

    def test_injects_tip_xml_param_overrides_from_sensor_config(self):
        """Validate injects tip xml param overrides from sensor config."""
        cfg = {
            "tactile_left_tip": {
                "model": "N1",
                "channel": 0,
                "tip_body": "flexcomp",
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

    def test_family_default_material_profiles_drive_contact_fields(self):
        """Validate family default material profiles drive contact fields."""
        cfg = {
            "tactile_left_tip": {"model": "N1", "channel": 0},
            "tactile_right_tip": {"model": "A2", "channel": 0},
        }
        xml_str = build_active_xml(
            self.tmpfile.name,
            active_sensors=["tactile_left_tip", "tactile_right_tip"],
            sensor_config=cfg,
        )
        root = ET.fromstring(xml_str)

        left_anchor = next(b for b in root.iter("body") if b.get("name") == "left_tip_block_anchor")
        right_anchor = next(b for b in root.iter("body") if b.get("name") == "right_tip_block_anchor")

        left_geom = next(g for g in left_anchor.findall("geom") if g.get("name") == "left_distal_link_geom")
        right_geom = next(g for g in right_anchor.findall("geom") if g.get("name") == "right_distal_link_geom")

        n1_profile = sensor_defaults.default_tip_material_profile_for_family("N1")
        n1_contact = sensor_defaults.tip_contact_params_for_material_profile(n1_profile)
        self.assertEqual(left_geom.get("solref"), n1_contact["solref"])
        self.assertEqual(left_geom.get("solimp"), n1_contact["solimp"])
        self.assertEqual(left_geom.get("friction"), n1_contact["friction"])

        a2_profile = sensor_defaults.default_tip_material_profile_for_family("A2")
        a2_contact = sensor_defaults.tip_contact_params_for_material_profile(a2_profile)
        self.assertEqual(right_geom.get("solref"), a2_contact["solref"])
        self.assertEqual(right_geom.get("solimp"), a2_contact["solimp"])
        self.assertEqual(right_geom.get("friction"), a2_contact["friction"])

    def test_tip_material_profile_override_updates_contact_fields(self):
        """Validate tip material profile override updates contact fields."""
        cfg = {
            "tactile_left_tip": {
                "model": "N1",
                "channel": 0,
                "tip_xml": {"params": {"tip_material_profile": "human_touch"}},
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
        left_geom = next(g for g in left_anchor.findall("geom") if g.get("name") == "left_distal_link_geom")

        expected = sensor_defaults.tip_contact_params_for_material_profile("human_touch")
        self.assertEqual(left_geom.get("solref"), expected["solref"])
        self.assertEqual(left_geom.get("solimp"), expected["solimp"])
        self.assertEqual(left_geom.get("friction"), expected["friction"])

    def test_legacy_contact_profile_fields_are_rejected(self):
        """Validate legacy contact profile fields are rejected."""
        cfg = {
            "tactile_left_tip": {
                "model": "N1",
                "channel": 0,
                "tip_xml": {"params": {"tip_contact_profile": "human_touch"}},
            },
            "tactile_right_tip": {"model": "ideal", "channel": 0},
        }

        with self.assertRaisesRegex(ValueError, "Legacy tip profile fields are not supported"):
            build_active_xml(
                self.tmpfile.name,
                active_sensors=["tactile_left_tip", "tactile_right_tip"],
                sensor_config=cfg,
            )

    def test_explicit_contact_values_override_profile_defaults(self):
        """Validate explicit contact values override profile defaults."""
        cfg = {
            "tactile_left_tip": {
                "model": "N1",
                "channel": 0,
                "tip_xml": {
                    "params": {
                        "tip_material_profile": "soft_biomimetic",
                        "solref": "0.05 0.5",
                        "solimp": "0.91 0.99 0.0015 0.6 2",
                        "friction": "2.2 0.4 0.0007",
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
        left_geom = next(g for g in left_anchor.findall("geom") if g.get("name") == "left_distal_link_geom")

        self.assertEqual(left_geom.get("solref"), "0.05 0.5")
        self.assertEqual(left_geom.get("solimp"), "0.91 0.99 0.0015 0.6 2")
        self.assertEqual(left_geom.get("friction"), "2.2 0.4 0.0007")

    def test_partial_contact_override_is_rejected(self):
        """Validate partial contact override is rejected."""
        cfg = {
            "tactile_left_tip": {
                "model": "N1",
                "channel": 0,
                "tip_xml": {
                    "params": {
                        "solref": "0.05 0.5",
                        "tip_material_profile": "human_touch",
                    }
                },
            },
            "tactile_right_tip": {"model": "ideal", "channel": 0},
        }

        with self.assertRaisesRegex(ValueError, "set both solref and solimp or neither"):
            build_active_xml(
                self.tmpfile.name,
                active_sensors=["tactile_left_tip", "tactile_right_tip"],
                sensor_config=cfg,
            )

    def test_family_default_material_profiles_are_applied(self):
        """Validate family default material profiles are applied."""
        cfg = {
            "tactile_left_tip": {"model": "N1", "channel": 0, "tip_body": "flexcomp"},
            "tactile_right_tip": {"model": "A2", "channel": 0, "tip_body": "flexcomp"},
        }
        xml_str = build_active_xml(
            self.tmpfile.name,
            active_sensors=["tactile_left_tip", "tactile_right_tip"],
            sensor_config=cfg,
        )
        root = ET.fromstring(xml_str)

        left_anchor = next(b for b in root.iter("body") if b.get("name") == "left_tip_block_anchor")
        right_anchor = next(b for b in root.iter("body") if b.get("name") == "right_tip_block_anchor")
        left_tip_soft = next(f for f in left_anchor.findall("flexcomp") if f.get("name") == "left_n1_tip_soft")
        right_tip_soft = next(f for f in right_anchor.findall("flexcomp") if f.get("name") == "right_a2_tip_soft")

        left_elasticity = left_tip_soft.find("elasticity")
        right_elasticity = right_tip_soft.find("elasticity")
        self.assertIsNotNone(left_elasticity)
        self.assertIsNotNone(right_elasticity)

        n1_profile = sensor_defaults.default_tip_material_profile_for_family("N1")
        n1_material = sensor_defaults.tip_material_profile_params(n1_profile)
        self.assertEqual(left_elasticity.get("young"), n1_material["young"])
        self.assertEqual(left_elasticity.get("damping"), n1_material["damping"])

        a2_profile = sensor_defaults.default_tip_material_profile_for_family("A2")
        a2_material = sensor_defaults.tip_material_profile_params(a2_profile)
        self.assertEqual(right_elasticity.get("young"), a2_material["young"])
        self.assertEqual(right_elasticity.get("damping"), a2_material["damping"])

    def test_tip_material_profile_override_updates_elasticity_fields(self):
        """Validate tip material profile override updates elasticity fields."""
        cfg = {
            "tactile_left_tip": {
                "model": "N1",
                "channel": 0,
                "tip_body": "flexcomp",
                "tip_xml": {"params": {"tip_material_profile": "human_touch"}},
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
        left_tip_soft = next(f for f in left_anchor.findall("flexcomp") if f.get("name") == "left_n1_tip_soft")
        left_elasticity = left_tip_soft.find("elasticity")
        self.assertIsNotNone(left_elasticity)

        expected = sensor_defaults.tip_material_profile_params("human_touch")
        self.assertEqual(left_elasticity.get("young"), expected["young"])
        self.assertEqual(left_elasticity.get("damping"), expected["damping"])

    def test_explicit_material_values_override_profile_defaults(self):
        """Validate explicit material values override profile defaults."""
        cfg = {
            "tactile_left_tip": {
                "model": "N1",
                "channel": 0,
                "tip_body": "flexcomp",
                "tip_xml": {
                    "params": {
                        "tip_material_profile": "human_touch",
                        "young": "6.6e4",
                        "damping": "0.13",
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
        left_tip_soft = next(f for f in left_anchor.findall("flexcomp") if f.get("name") == "left_n1_tip_soft")
        left_elasticity = left_tip_soft.find("elasticity")
        self.assertIsNotNone(left_elasticity)

        self.assertEqual(left_elasticity.get("young"), "6.6e4")
        self.assertEqual(left_elasticity.get("damping"), "0.13")

    def test_n1_single_tip_is_embedded_with_internal_touch_site(self):
        """Validate n1 single tip is embedded with internal touch site."""
        cfg = {
            "tactile_left_tip": {"model": "N1", "channel": 0, "tip_body": "flexcomp"},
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
        fromto_vals = [float(v) for v in str(distal_geom.get("fromto") or "").split()]
        self.assertEqual(len(fromto_vals), 6)
        expected_flex_base_end = -sensor_defaults.DEFAULT_TIP_LENGTH_M * sensor_defaults.DEFAULT_FLEX_BASE_LENGTH_RATIO
        self.assertAlmostEqual(fromto_vals[5], expected_flex_base_end, places=6)
        self.assertEqual(tip_soft.get("dof"), "trilinear")
        self.assertEqual(tip_soft.get("dim"), "3")
        self.assertEqual(tip_soft.get("euler"), "180 0 0")
        self.assertEqual(tip_soft.find("pin").get("id"), "1 3 5 7")
        effective_tip_length = (
            sensor_defaults.DEFAULT_TIP_LENGTH_M * sensor_defaults.DEFAULT_FLEX_BASE_LENGTH_RATIO
        )
        expected_tip_z = -effective_tip_length * sensor_defaults.DEFAULT_TIP_CENTER_RATIO
        flex_touch_offset_m = float(sensor_defaults.DEFAULT_FLEX_TOUCH_OFFSET_M)
        expected_site_z = -(effective_tip_length * sensor_defaults.DEFAULT_TOUCH_SITE_RATIO + flex_touch_offset_m)
        self.assertAlmostEqual(float(str(tip_soft.get("pos")).split()[-1]), expected_tip_z, places=6)
        self.assertAlmostEqual(float(str(tip_site.get("pos")).split()[-1]), expected_site_z, places=6)

    def test_positive_axis_uses_proximal_pin_layers(self):
        """Validate positive axis uses proximal pin layers."""
        xml_positive = _MODULAR_TIP_XML.replace("-0.055", "0.055").replace("-0.0675", "0.0675")
        with tempfile.NamedTemporaryFile(suffix=".xml", delete=False, mode="w") as handle:
            handle.write(xml_positive)
            xml_path = handle.name

        try:
            cfg = {
                "tactile_left_tip": {"model": "N1", "channel": 0, "tip_body": "flexcomp"},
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

    def test_injects_basic_soft_tip_when_requested(self):
        """Validate injects basic soft tip when requested."""
        cfg = {
            "tactile_left_tip": {"model": "N1", "channel": 0, "tip_body": "basic_soft"},
            "tactile_right_tip": {"model": "ideal", "channel": 0},
        }
        xml_str = build_active_xml(
            self.tmpfile.name,
            active_sensors=["tactile_left_tip", "tactile_right_tip"],
            sensor_config=cfg,
        )
        root = ET.fromstring(xml_str)

        left_anchor = next(b for b in root.iter("body") if b.get("name") == "left_tip_block_anchor")
        self.assertEqual(len(left_anchor.findall("flexcomp")), 0)

        geom_names = {node.get("name") for node in left_anchor.findall("geom")}
        self.assertIn("left_n1_tip_soft_geom", geom_names)
        self.assertIn("left_distal_link_geom", geom_names)

        cavity_sites = [node for node in left_anchor.findall("site") if node.get("name") == "left_n1_cavity_site"]
        self.assertEqual(len(cavity_sites), 1)

    def test_tip_body_basic_soft_canonicalized(self):
        """Validate tip_body basic_soft is canonicalized correctly."""
        cfg = {
            "tactile_left_tip": {"model": "A2", "channel": 0, "tip_body": "basic_soft"},
            "tactile_right_tip": {"model": "ideal", "channel": 0},
        }
        xml_str = build_active_xml(
            self.tmpfile.name,
            active_sensors=["tactile_left_tip", "tactile_right_tip"],
            sensor_config=cfg,
        )
        root = ET.fromstring(xml_str)

        left_anchor = next(b for b in root.iter("body") if b.get("name") == "left_tip_block_anchor")
        self.assertEqual(len(left_anchor.findall("flexcomp")), 0)
        geom_names = {node.get("name") for node in left_anchor.findall("geom")}
        self.assertIn("left_a2_tip_soft_geom", geom_names)

    def test_ideal_basic_soft_injection_uses_ideal_geom_template(self):
        """Validate ideal basic soft injection uses ideal geom template."""
        cfg = {
            "tactile_left_tip": {"model": "ideal", "channel": 0, "tip_body": "basic_soft"},
            "tactile_right_tip": {"model": "ideal", "channel": 0},
        }
        xml_str = build_active_xml(
            self.tmpfile.name,
            active_sensors=["tactile_left_tip", "tactile_right_tip"],
            sensor_config=cfg,
        )
        root = ET.fromstring(xml_str)

        left_anchor = next(b for b in root.iter("body") if b.get("name") == "left_tip_block_anchor")
        self.assertEqual(len(left_anchor.findall("flexcomp")), 0)
        geom_names = {node.get("name") for node in left_anchor.findall("geom")}
        self.assertIn("left_ideal_tip_soft_geom", geom_names)
        self.assertIn("left_distal_link_geom", geom_names)

        tip_site = next(s for s in left_anchor.findall("site") if s.get("name") == "site_touch_left_tip")
        expected_site_z = -sensor_defaults.DEFAULT_TIP_LENGTH_M * sensor_defaults.DEFAULT_TOUCH_SITE_RATIO
        self.assertAlmostEqual(float(str(tip_site.get("pos")).split()[-1]), expected_site_z, places=6)

    def test_parametric_tip_length_and_diameter_drive_dependent_geometry(self):
        """Validate parametric tip length and diameter drive dependent geometry."""
        cfg = {
            "tactile_left_tip": {
                "model": "N1",
                "channel": 0,
                "tip_body": "flexcomp",
                "tip_xml": {
                    "params": {
                        "tip_length_m": "0.080",
                        "tip_diameter_m": "0.030",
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
        distal_geom = next(g for g in left_anchor.findall("geom") if g.get("name") == "left_distal_link_geom")
        tip_soft = next(f for f in left_anchor.findall("flexcomp") if f.get("name") == "left_n1_tip_soft")
        tip_site = next(s for s in left_anchor.findall("site") if s.get("name") == "site_touch_left_tip")

        # Distal endpoint follows requested tip length.
        fromto_vals = [float(v) for v in str(distal_geom.get("fromto") or "").split()]
        self.assertEqual(len(fromto_vals), 6)
        self.assertAlmostEqual(fromto_vals[5], -0.08 * sensor_defaults.DEFAULT_FLEX_BASE_LENGTH_RATIO, places=6)

        # Radius-dependent dimensions follow requested diameter.
        self.assertAlmostEqual(float(distal_geom.get("size")), 0.015, places=6)
        expected_site_size = (0.5 * 0.030) * sensor_defaults.DEFAULT_TIP_SITE_RADIUS_RATIO
        self.assertAlmostEqual(float(tip_site.get("size")), expected_site_size, places=6)

        # Derived center/site Z update with length through default ratios.
        effective_tip_length = 0.080 * sensor_defaults.DEFAULT_FLEX_BASE_LENGTH_RATIO
        expected_tip_z = -effective_tip_length * sensor_defaults.DEFAULT_TIP_CENTER_RATIO
        flex_touch_offset_m = float(sensor_defaults.DEFAULT_FLEX_TOUCH_OFFSET_M)
        expected_site_z = -(effective_tip_length * sensor_defaults.DEFAULT_TOUCH_SITE_RATIO + flex_touch_offset_m)
        self.assertAlmostEqual(float(str(tip_soft.get("pos")).split()[-1]), expected_tip_z, places=6)
        self.assertAlmostEqual(float(str(tip_site.get("pos")).split()[-1]), expected_site_z, places=6)

    def test_injected_distal_link_geoms_are_non_colliding(self):
        """Validate injected distal link geoms are non colliding."""
        cfg = {
            "tactile_left_tip": {"model": "N1", "channel": 0},
            "tactile_right_tip": {"model": "A2", "channel": 0, "tip_body": "basic_soft"},
        }
        xml_str = build_active_xml(
            self.tmpfile.name,
            active_sensors=["tactile_left_tip", "tactile_right_tip"],
            sensor_config=cfg,
        )
        root = ET.fromstring(xml_str)

        left_anchor = next(b for b in root.iter("body") if b.get("name") == "left_tip_block_anchor")
        right_anchor = next(b for b in root.iter("body") if b.get("name") == "right_tip_block_anchor")

        left_geom = next(g for g in left_anchor.findall("geom") if g.get("name") == "left_distal_link_geom")
        right_geom = next(g for g in right_anchor.findall("geom") if g.get("name") == "right_distal_link_geom")

        self.assertEqual(left_geom.get("contype"), "0")
        self.assertEqual(left_geom.get("conaffinity"), "0")
        self.assertEqual(right_geom.get("contype"), "0")
        self.assertEqual(right_geom.get("conaffinity"), "0")

    def test_basic_soft_material_overrides_drive_contact_impedance(self):
        """Validate basic soft material overrides drive contact impedance."""
        cfg = {
            "tactile_left_tip": {
                "model": "N1",
                "channel": 0,
                "tip_body": "basic_soft",
                "young": 12000.0,
                "damping": 0.12,
                "poisson": 0.31,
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
        left_geom = next(g for g in left_anchor.findall("geom") if g.get("name") == "left_distal_link_geom")

        expected_solref, expected_solimp = sensor_defaults.solref_solimp_from_material(
            young=12000.0,
            damping=0.12,
            poisson=0.31,
        )
        self.assertEqual(left_geom.get("solref"), expected_solref)
        self.assertEqual(left_geom.get("solimp"), expected_solimp)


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
    """Validate tip injection gate skips non-modular XML scenes unchanged."""
    def setUp(self):
        """Execute setUp."""
        self.tmpfile = tempfile.NamedTemporaryFile(suffix=".xml", delete=False, mode="w")
        self.tmpfile.write(_NON_MODULAR_TIP_XML)
        self.tmpfile.close()

    def tearDown(self):
        """Execute tearDown."""
        os.unlink(self.tmpfile.name)

    def test_non_modular_xml_is_left_unchanged(self):
        """Validate non modular xml is left unchanged."""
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
        """Validate modeled tip gate accepts alias and ignores disabled duplicate."""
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
