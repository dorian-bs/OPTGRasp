"""Tests for environment variable path overrides in robot_grasp.config.paths.

Role in runtime architecture:
    Verifies that OPT_DATA_ROOT, OPT_ASSETS_DIR, OPT_PERSISTENCE_DIR, and
    OPT_RESULTS_DIR environment variables correctly override default path
    constants, and that absent variables preserve default behavior.
Key collaborators:
    - ``robot_grasp.config.paths``
Invariants and safety constraints:
    - Environment variable overrides must not affect unrelated path constants.
    - Default behavior must be preserved when variables are absent.
"""

import importlib
import os
import unittest
from pathlib import Path
from unittest import mock


class TestPathEnvOverridesApplied(unittest.TestCase):
    """Verify that env vars override the corresponding path constants."""

    def _reload_paths(self):
        """Force-reimport paths module so module-level code re-evaluates."""
        import robot_grasp.config.paths as paths_mod
        importlib.reload(paths_mod)
        return paths_mod

    def test_opt_data_root_overrides_data_root_dir(self):
        """OPT_DATA_ROOT should override DATA_ROOT_DIR."""
        with mock.patch.dict(os.environ, {"OPT_DATA_ROOT": "/tmp/test_data"}):
            paths = self._reload_paths()
            self.assertEqual(paths.DATA_ROOT_DIR, Path("/tmp/test_data"))

    def test_opt_assets_dir_overrides_assets_dir(self):
        """OPT_ASSETS_DIR should override ASSETS_DIR."""
        with mock.patch.dict(os.environ, {"OPT_ASSETS_DIR": "/tmp/test_assets"}):
            paths = self._reload_paths()
            self.assertEqual(paths.ASSETS_DIR, Path("/tmp/test_assets"))

    def test_opt_persistence_dir_overrides_runtime_persistence_dir(self):
        """OPT_PERSISTENCE_DIR should override RUNTIME_PERSISTENCE_DIR."""
        with mock.patch.dict(os.environ, {"OPT_PERSISTENCE_DIR": "/tmp/test_persist"}):
            paths = self._reload_paths()
            self.assertEqual(paths.RUNTIME_PERSISTENCE_DIR, Path("/tmp/test_persist"))

    def test_opt_results_dir_overrides_optimization_results_dir(self):
        """OPT_RESULTS_DIR should override OPTIMIZATION_RESULTS_DIR."""
        with mock.patch.dict(os.environ, {"OPT_RESULTS_DIR": "/tmp/test_results"}):
            paths = self._reload_paths()
            self.assertEqual(paths.OPTIMIZATION_RESULTS_DIR, Path("/tmp/test_results"))


class TestPathDefaultsPreserved(unittest.TestCase):
    """Verify that absent env vars preserve default path values."""

    def _reload_paths(self):
        """Force-reimport paths module so module-level code re-evaluates."""
        import robot_grasp.config.paths as paths_mod
        importlib.reload(paths_mod)
        return paths_mod

    def test_default_data_root_dir(self):
        """DATA_ROOT_DIR should default to ROOT_DIR / 'data'."""
        env = {k: v for k, v in os.environ.items()
               if k not in ("OPT_DATA_ROOT", "OPT_ASSETS_DIR",
                            "OPT_PERSISTENCE_DIR", "OPT_RESULTS_DIR")}
        with mock.patch.dict(os.environ, env, clear=True):
            paths = self._reload_paths()
            self.assertEqual(paths.DATA_ROOT_DIR, paths.ROOT_DIR / "data")

    def test_default_assets_dir(self):
        """ASSETS_DIR should default to DATA_ROOT_DIR / 'assets'."""
        env = {k: v for k, v in os.environ.items()
               if k not in ("OPT_DATA_ROOT", "OPT_ASSETS_DIR",
                            "OPT_PERSISTENCE_DIR", "OPT_RESULTS_DIR")}
        with mock.patch.dict(os.environ, env, clear=True):
            paths = self._reload_paths()
            self.assertEqual(paths.ASSETS_DIR, paths.DATA_ROOT_DIR / "assets")

    def test_default_persistence_dir(self):
        """RUNTIME_PERSISTENCE_DIR should default to DATA_ROOT_DIR / 'control_profiles'."""
        env = {k: v for k, v in os.environ.items()
               if k not in ("OPT_DATA_ROOT", "OPT_ASSETS_DIR",
                            "OPT_PERSISTENCE_DIR", "OPT_RESULTS_DIR")}
        with mock.patch.dict(os.environ, env, clear=True):
            paths = self._reload_paths()
            self.assertEqual(
                paths.RUNTIME_PERSISTENCE_DIR,
                paths.DATA_ROOT_DIR / "control_profiles",
            )

    def test_default_results_dir(self):
        """OPTIMIZATION_RESULTS_DIR should default to DATA_ROOT_DIR / 'optimization_results'."""
        env = {k: v for k, v in os.environ.items()
               if k not in ("OPT_DATA_ROOT", "OPT_ASSETS_DIR",
                            "OPT_PERSISTENCE_DIR", "OPT_RESULTS_DIR")}
        with mock.patch.dict(os.environ, env, clear=True):
            paths = self._reload_paths()
            self.assertEqual(
                paths.OPTIMIZATION_RESULTS_DIR,
                paths.DATA_ROOT_DIR / "optimization_results",
            )


if __name__ == "__main__":
    unittest.main()
