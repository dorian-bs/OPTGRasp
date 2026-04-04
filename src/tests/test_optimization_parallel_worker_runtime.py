"""Regression tests for parallel optimization worker runtime wiring.

Role in runtime architecture:
    Verifies process-worker session helper availability and preview gating
    behavior used by process-parallel optimization evaluation.
Key collaborators:
    - `robot_grasp.ui.dashboard.analysis.optimization._ParallelBatchWorkerSession`
Invariants and safety constraints:
    - Keep worker session capable of applying candidate sensor/material updates.
    - Keep headless runs free of preview-evaluation overhead.
"""

import threading
import unittest

from robot_grasp.ui.dashboard.analysis.optimization import _ParallelBatchWorkerSession


class _DummyWorkerState:
    def __init__(self):
        self.lock = threading.RLock()
        self.headless_no_render = True


class TestOptimizationParallelWorkerRuntime(unittest.TestCase):
    """Validate parallel worker runtime helper and preview policy behavior."""

    def test_worker_session_exposes_sensor_helper_methods(self):
        """Validate worker session inherits helper methods used during candidate apply."""

        session = _ParallelBatchWorkerSession(_DummyWorkerState(), {})

        self.assertEqual(session._build_sensor_model_name("ideal"), "ideal")
        self.assertEqual(session._build_sensor_model_name("N1"), "N1")

        defaults = session._tip_material_defaults_for_profile("balanced")
        self.assertIn("young", defaults)
        self.assertIn("damping", defaults)
        self.assertIn("poisson", defaults)

    def test_parallel_preview_policy_disables_headless_preview(self):
        """Validate preview evaluation is disabled for headless worker sessions."""

        state = _DummyWorkerState()
        session = _ParallelBatchWorkerSession(state, {})

        self.assertFalse(session._parallel_preview_enabled())

        with state.lock:
            state.headless_no_render = False
        self.assertTrue(session._parallel_preview_enabled())

        self.assertTrue(session._parallel_preview_should_run(0, 8))
        self.assertFalse(session._parallel_preview_should_run(1, 8))


if __name__ == "__main__":
    unittest.main()
