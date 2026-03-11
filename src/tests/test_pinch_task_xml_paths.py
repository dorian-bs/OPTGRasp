"""Regression tests for XML path resolution in PinchTaskEnv string loads."""

from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET

from robot_grasp.config.simulation.pinch_task import _prepare_xml_string_for_loading


class TestPinchTaskXmlPathResolution(unittest.TestCase):
    def test_relative_paths_are_absolutized_from_xml_dir(self):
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
        xml_in = """\
<mujoco model="test">
  <asset>
    <mesh file="driver.stl"/>
  </asset>
</mujoco>
"""
        self.assertEqual(_prepare_xml_string_for_loading(xml_in, xml_path=None), xml_in)


if __name__ == "__main__":
    unittest.main()
