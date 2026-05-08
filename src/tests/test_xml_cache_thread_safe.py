"""Regression and contract coverage for thread-safe XML build cache.

Role in runtime architecture:
    Verifies deterministic behavior and regression contracts for the
    thread-safe LRU XML build cache in ``robot_grasp.config.xml.builder``.
Key collaborators:
    - `robot_grasp.config.xml.builder.build_active_xml`
    - `robot_grasp.config.xml.builder.clear_xml_cache`
Invariants and safety constraints:
    - Tests encode deterministic and realism-critical contracts as explicit assertions.
    - Avoid brittle checks that depend on nondeterministic ordering or timing side effects.
"""

import collections
import os
import tempfile
import threading
import unittest

from robot_grasp.config.xml.builder import (
    _xml_build_cache,
    _xml_cache_lock,
    _XML_CACHE_MAX_SIZE,
    build_active_xml,
    clear_xml_cache,
)


_MINIMAL_XML = """\
<mujoco model="test">
  <option gravity="0 0 -9.81"/>
  <worldbody>
    <body name="target_cube" pos="0 0 0.02">
      <geom name="cube_geom" type="box" size="0.02 0.02 0.02" mass="0.05" friction="0.5"/>
    </body>
  </worldbody>
  <sensor>
    <touch name="tactile_left_tip" site="tip_left"/>
  </sensor>
</mujoco>
"""


class TestXmlCacheThreadSafe(unittest.TestCase):
    """Validate thread-safe concurrent access to the XML build cache."""

    def setUp(self):
        """Execute setUp."""
        clear_xml_cache()
        self.tmpfiles = []
        for i in range(8):
            xml_content = _MINIMAL_XML.replace("test", f"test_{i}")
            f = tempfile.NamedTemporaryFile(suffix=".xml", delete=False, mode="w")
            f.write(xml_content)
            f.close()
            self.tmpfiles.append(f.name)

    def tearDown(self):
        """Execute tearDown."""
        clear_xml_cache()
        for path in self.tmpfiles:
            try:
                os.unlink(path)
            except OSError:
                pass

    def test_xml_cache_thread_safe_concurrent_access(self):
        """Multiple threads building different XML files concurrently must not corrupt the cache."""
        errors = []
        results = {}
        barrier = threading.Barrier(len(self.tmpfiles))

        def worker(idx):
            try:
                barrier.wait(timeout=5)
                result = build_active_xml(
                    self.tmpfiles[idx],
                    active_sensors=["tactile_left_tip"],
                )
                results[idx] = result
            except Exception as exc:
                errors.append(exc)

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(len(self.tmpfiles))]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=10)

        self.assertEqual(len(errors), 0, f"Concurrent access errors: {errors}")
        self.assertEqual(len(results), len(self.tmpfiles))

        # Each result should contain its unique model name
        for i, result in results.items():
            self.assertIn(f"test_{i}", result)

    def test_xml_cache_thread_safe_same_key_concurrent(self):
        """Multiple threads requesting the same XML concurrently return identical results."""
        n_threads = 8
        results = [None] * n_threads
        errors = []
        barrier = threading.Barrier(n_threads)

        def worker(idx):
            try:
                barrier.wait(timeout=5)
                results[idx] = build_active_xml(
                    self.tmpfiles[0],
                    active_sensors=["tactile_left_tip"],
                )
            except Exception as exc:
                errors.append(exc)

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(n_threads)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=10)

        self.assertEqual(len(errors), 0, f"Concurrent access errors: {errors}")
        # All results should be identical
        for r in results:
            self.assertEqual(r, results[0])


class TestXmlCacheLruEviction(unittest.TestCase):
    """Validate LRU eviction ordering in the XML build cache."""

    def setUp(self):
        """Execute setUp."""
        clear_xml_cache()
        self.tmpfiles = []
        for i in range(6):
            xml_content = _MINIMAL_XML.replace("test", f"lru_{i}")
            f = tempfile.NamedTemporaryFile(suffix=".xml", delete=False, mode="w")
            f.write(xml_content)
            f.close()
            self.tmpfiles.append(f.name)

    def tearDown(self):
        """Execute tearDown."""
        clear_xml_cache()
        for path in self.tmpfiles:
            try:
                os.unlink(path)
            except OSError:
                pass

    def test_xml_cache_lru_eviction_order(self):
        """When the cache exceeds max size, the least recently used entry is evicted."""
        # Fill cache to capacity (4 entries)
        for i in range(4):
            build_active_xml(self.tmpfiles[i], active_sensors=["tactile_left_tip"])

        with _xml_cache_lock:
            self.assertEqual(len(_xml_build_cache), _XML_CACHE_MAX_SIZE)

        # Access entry 0 to make it most recently used
        build_active_xml(self.tmpfiles[0], active_sensors=["tactile_left_tip"])

        # Insert entry 4 -- should evict entry 1 (LRU), not entry 0
        build_active_xml(self.tmpfiles[4], active_sensors=["tactile_left_tip"])

        with _xml_cache_lock:
            self.assertEqual(len(_xml_build_cache), _XML_CACHE_MAX_SIZE)
            cached_values = list(_xml_build_cache.values())

        # Entry 0 should still be cached (it was touched)
        self.assertTrue(any("lru_0" in v for v in cached_values))
        # Entry 1 should have been evicted (it was the LRU)
        self.assertFalse(any("lru_1" in v for v in cached_values))
        # Entry 4 should be cached (most recent insert)
        self.assertTrue(any("lru_4" in v for v in cached_values))

    def test_xml_cache_max_size_respected(self):
        """Cache never exceeds the configured maximum size."""
        for i in range(6):
            build_active_xml(self.tmpfiles[i], active_sensors=["tactile_left_tip"])
            with _xml_cache_lock:
                self.assertLessEqual(len(_xml_build_cache), _XML_CACHE_MAX_SIZE)

    def test_xml_cache_is_ordered_dict(self):
        """Cache uses OrderedDict for LRU tracking."""
        self.assertIsInstance(_xml_build_cache, collections.OrderedDict)


class TestXmlCacheClear(unittest.TestCase):
    """Validate that clear_xml_cache removes all entries."""

    def setUp(self):
        """Execute setUp."""
        clear_xml_cache()
        self.tmpfiles = []
        for i in range(3):
            xml_content = _MINIMAL_XML.replace("test", f"clear_{i}")
            f = tempfile.NamedTemporaryFile(suffix=".xml", delete=False, mode="w")
            f.write(xml_content)
            f.close()
            self.tmpfiles.append(f.name)

    def tearDown(self):
        """Execute tearDown."""
        clear_xml_cache()
        for path in self.tmpfiles:
            try:
                os.unlink(path)
            except OSError:
                pass

    def test_xml_cache_clear_removes_all_entries(self):
        """clear_xml_cache empties the cache completely."""
        for i in range(3):
            build_active_xml(self.tmpfiles[i], active_sensors=["tactile_left_tip"])

        with _xml_cache_lock:
            self.assertGreater(len(_xml_build_cache), 0)

        clear_xml_cache()

        with _xml_cache_lock:
            self.assertEqual(len(_xml_build_cache), 0)

    def test_xml_cache_clear_on_empty_is_safe(self):
        """Clearing an already-empty cache does not raise."""
        clear_xml_cache()
        clear_xml_cache()
        with _xml_cache_lock:
            self.assertEqual(len(_xml_build_cache), 0)


if __name__ == "__main__":
    unittest.main()
