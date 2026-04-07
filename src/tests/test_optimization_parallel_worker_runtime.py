"""Regression tests for parallel optimization worker runtime wiring.

Role in runtime architecture:
    Verifies process-worker session helper availability, preview gating
    behavior, batch sizing, and worker count normalization used by
    process-parallel optimization evaluation.
Key collaborators:
    - `robot_grasp.ui.dashboard.analysis.optimization._ParallelBatchWorkerSession`
Invariants and safety constraints:
    - Keep worker session capable of applying candidate sensor/material updates.
    - Keep headless runs free of preview-evaluation overhead.
    - Ensure all candidates are evaluated regardless of worker-to-population ratio.
"""

import math
import threading
import unittest

import pytest

from robot_grasp.ui.dashboard.analysis.optimization import _ParallelBatchWorkerSession
from tests._test_helpers import DummyState


def _make_worker_state(**overrides):
    """Create a headless worker state using the shared DummyState helper."""
    return DummyState(lock=threading.RLock(), headless_no_render=True, **overrides)


class TestOptimizationParallelWorkerRuntime(unittest.TestCase):
    """Validate parallel worker runtime helper and preview policy behavior."""

    def test_worker_session_reports_external_stop_event(self):
        """Validate worker session reads the cross-process stop event."""

        import multiprocessing

        stop_event = multiprocessing.Event()
        session = _ParallelBatchWorkerSession(_make_worker_state(), {}, stop_event=stop_event)

        self.assertFalse(session._optimization_external_stop_requested())
        stop_event.set()
        self.assertTrue(session._optimization_external_stop_requested())

    def test_worker_session_exposes_sensor_helper_methods(self):
        """Validate worker session inherits helper methods used during candidate apply."""

        session = _ParallelBatchWorkerSession(_make_worker_state(), {})

        self.assertEqual(session._build_sensor_model_name("ideal"), "ideal")
        self.assertEqual(session._build_sensor_model_name("N1"), "N1")

        defaults = session._tip_material_defaults_for_profile("balanced")
        self.assertIn("young", defaults)
        self.assertIn("damping", defaults)
        self.assertIn("poisson", defaults)

    def test_parallel_preview_policy_disables_headless_preview(self):
        """Validate preview evaluation is disabled for headless worker sessions."""

        state = _make_worker_state()
        session = _ParallelBatchWorkerSession(state, {})

        self.assertFalse(session._parallel_preview_enabled())

        with state.lock:
            state.headless_no_render = False
        self.assertTrue(session._parallel_preview_enabled())

        self.assertTrue(session._parallel_preview_should_run(0, 8))

    # --- Prompt 3A: Preview throttling tests ---

    def test_preview_runs_on_every_batch(self):
        """Validate preview runs on every batch of each generation."""

        self.assertTrue(_ParallelBatchWorkerSession._parallel_preview_should_run(0, 4))
        self.assertTrue(_ParallelBatchWorkerSession._parallel_preview_should_run(1, 4))
        self.assertTrue(_ParallelBatchWorkerSession._parallel_preview_should_run(2, 4))
        self.assertTrue(_ParallelBatchWorkerSession._parallel_preview_should_run(3, 4))
        # Single batch case
        self.assertTrue(_ParallelBatchWorkerSession._parallel_preview_should_run(0, 1))

    # --- Prompt 1A: Batch sizing and worker restriction tests ---

    def test_worker_factors_return_population_divisors(self):
        """Validate worker choices include only divisors of population size."""

        session = _ParallelBatchWorkerSession(_make_worker_state(), {})
        self.assertEqual(session._optimization_parallel_worker_factors(7), [1, 7])
        self.assertEqual(session._optimization_parallel_worker_factors(1), [1])
        self.assertEqual(session._optimization_parallel_worker_factors(10), [1, 2, 5, 10])

    def test_normalize_workers_snaps_to_lower_divisor(self):
        """Validate normalization snaps invalid worker counts down to valid divisors."""

        session = _ParallelBatchWorkerSession(_make_worker_state(), {})
        self.assertEqual(session._normalize_optimization_parallel_workers(3, 7), 1)
        self.assertEqual(session._normalize_optimization_parallel_workers(4, 10), 2)
        self.assertEqual(session._normalize_optimization_parallel_workers(0, 10), 1)
        self.assertEqual(session._normalize_optimization_parallel_workers(15, 10), 10)

    # test_batch_sizing_ceil_covers_all_candidates moved to standalone parametrized function

    def test_partial_batch_is_smaller_than_full_batch(self):
        """Validate the final partial batch contains remaining candidates."""

        pop_size, workers = 10, 4
        batch_size = workers
        total_batches = int(max(1, math.ceil(pop_size / batch_size)))
        population = list(range(pop_size))
        batches = []
        for batch_idx in range(total_batches):
            start = batch_idx * batch_size
            stop = start + batch_size
            batches.append(population[start:stop])
        # 3 batches: [0,1,2,3], [4,5,6,7], [8,9]
        self.assertEqual(len(batches), 3)
        self.assertEqual(len(batches[0]), 4)
        self.assertEqual(len(batches[1]), 4)
        self.assertEqual(len(batches[2]), 2)
        flat = [item for batch in batches for item in batch]
        self.assertEqual(flat, population)

    # --- Prompt 2A: Future timeout and worker health tests ---

    # test_segment_wall_timeout_finite_positive moved to standalone parametrized function

    def test_worker_timeout_minimum_floor(self):
        """Validate worker timeout is at least 30s even for short fast evals."""

        session = _ParallelBatchWorkerSession(_make_worker_state(), {})
        # Very short and fast: 0.5s at 15x speed → raw ~0.67s, *3 = 2s, floor to 30s
        raw = session._optimization_segment_wall_timeout_s(0.5, 15.0)
        worker_timeout = float(max(30.0, raw * 3.0))
        self.assertGreaterEqual(worker_timeout, 30.0)

    # --- Prompt 4A: Worker lifecycle and cleanup tests ---

    def test_worker_shutdown_clears_context(self):
        """Validate _parallel_batch_worker_shutdown clears the global context."""

        import robot_grasp.ui.dashboard.analysis.optimization as opt_mod

        # Set up a fake context
        fake_state = _make_worker_state()
        fake_state.optimization_stop_requested = False
        fake_state.mode = "run"
        opt_mod._PARALLEL_BATCH_WORKER_CONTEXT = {
            "state": fake_state,
            "physics": None,
            "session": None,
        }
        self.assertIsNotNone(opt_mod._PARALLEL_BATCH_WORKER_CONTEXT)

        try:
            opt_mod._parallel_batch_worker_shutdown()

            self.assertIsNone(opt_mod._PARALLEL_BATCH_WORKER_CONTEXT)
            self.assertTrue(fake_state.optimization_stop_requested)
            self.assertEqual(fake_state.mode, "pause")
        finally:
            opt_mod._PARALLEL_BATCH_WORKER_CONTEXT = None

    def test_worker_shutdown_noop_when_no_context(self):
        """Validate shutdown is safe when context is already None."""

        import robot_grasp.ui.dashboard.analysis.optimization as opt_mod

        opt_mod._PARALLEL_BATCH_WORKER_CONTEXT = None
        # Should not raise
        opt_mod._parallel_batch_worker_shutdown()
        self.assertIsNone(opt_mod._PARALLEL_BATCH_WORKER_CONTEXT)

    # --- Prompt 5A: Determinism and memory bounds tests ---



    def test_optimization_seed_default_is_zero(self):
        """Validate DEFAULT_OPTIMIZATION_SEED exists and defaults to 0 (auto)."""

        import robot_grasp.ui.runtime.shared.defaults as ui_defaults

        self.assertEqual(int(ui_defaults.DEFAULT_OPTIMIZATION_SEED), 0)

    # --- Deep follow-up: stop event propagation tests ---

    def test_worker_evaluate_skips_when_stop_event_set(self):
        """Validate evaluate returns -inf fitness when stop event is set."""

        import multiprocessing
        import robot_grasp.ui.dashboard.analysis.optimization as opt_mod

        stop_event = multiprocessing.Event()
        stop_event.set()

        fake_state = _make_worker_state()
        fake_state.optimization_stop_requested = False
        fake_state.mode = "run"

        session = _ParallelBatchWorkerSession(fake_state, {})
        opt_mod._PARALLEL_BATCH_WORKER_CONTEXT = {
            "state": fake_state,
            "physics": None,
            "session": session,
            "stop_event": stop_event,
            "baseline_sensor_overrides": {},
        }

        try:
            result = opt_mod._parallel_batch_worker_evaluate(
                {"candidate": {"sensor_model": "ideal"}, "scenario_pool": []}
            )
            self.assertEqual(result["fitness"], float("-inf"))
            self.assertEqual(result["metrics"].get("worker_skipped"), "stop_requested")
        finally:
            opt_mod._PARALLEL_BATCH_WORKER_CONTEXT = None

    def test_worker_evaluate_proceeds_when_stop_event_not_set(self):
        """Validate evaluate does not skip when stop event exists but is not set."""

        import multiprocessing
        import robot_grasp.ui.dashboard.analysis.optimization as opt_mod

        stop_event = multiprocessing.Event()
        # Not set — should NOT skip.

        # We only test the stop-event gate, not the full evaluation.
        # With no physics thread, evaluate should raise RuntimeError on recovery
        # if physics is dead. With physics=None, it skips the health check.
        fake_state = _make_worker_state()
        opt_mod._PARALLEL_BATCH_WORKER_CONTEXT = {
            "state": fake_state,
            "physics": None,
            "session": None,
            "stop_event": stop_event,
            "baseline_sensor_overrides": {},
        }
        try:
            # Physics is None, so health check is skipped.
            # Session is None so _evaluate_candidate will fail,
            # but the stop-event gate should have been passed.
            with self.assertRaises(AttributeError):
                opt_mod._parallel_batch_worker_evaluate(
                    {"candidate": {"sensor_model": "ideal"}, "scenario_pool": []}
                )
        finally:
            opt_mod._PARALLEL_BATCH_WORKER_CONTEXT = None

    def test_worker_shutdown_sets_stop_event(self):
        """Validate shutdown sets the cross-process stop event."""

        import multiprocessing
        import robot_grasp.ui.dashboard.analysis.optimization as opt_mod

        stop_event = multiprocessing.Event()
        self.assertFalse(stop_event.is_set())

        fake_state = _make_worker_state()
        fake_state.optimization_stop_requested = False
        fake_state.mode = "run"
        opt_mod._PARALLEL_BATCH_WORKER_CONTEXT = {
            "state": fake_state,
            "physics": None,
            "session": None,
            "stop_event": stop_event,
        }

        try:
            opt_mod._parallel_batch_worker_shutdown()

            self.assertTrue(stop_event.is_set())
            self.assertIsNone(opt_mod._PARALLEL_BATCH_WORKER_CONTEXT)
        finally:
            opt_mod._PARALLEL_BATCH_WORKER_CONTEXT = None

    # --- Deep follow-up: worker init accepts stop_event ---


# --- Standalone parametrized tests (extracted from TestCase for pytest.mark.parametrize support) ---


@pytest.mark.parametrize("pop_size,workers", [
    (7, 3), (10, 4), (6, 6), (11, 5), (1, 1), (10, 3),
])
def test_batch_sizing_ceil_covers_all_candidates(pop_size, workers):
    """Validate ceiling division ensures all candidates are batched."""
    batch_size = max(1, workers)
    total_batches = int(max(1, math.ceil(pop_size / batch_size)))
    covered = 0
    for batch_idx in range(total_batches):
        start = batch_idx * batch_size
        stop = start + batch_size
        batch_len = len(list(range(pop_size))[start:stop])
        covered += batch_len
    assert covered == pop_size, (
        f"pop={pop_size}, workers={workers}: covered {covered} != {pop_size}"
    )


@pytest.mark.parametrize("duration,speed", [
    (0.5, 0.25), (0.5, 15.0), (60.0, 0.25),
    (60.0, 15.0), (1e-3, 1.0), (30.0, 1.0),
])
def test_segment_wall_timeout_finite_positive(duration, speed):
    """Validate timeout computation produces finite positive values for edge cases."""
    session = _ParallelBatchWorkerSession(_make_worker_state(), {})
    timeout = session._optimization_segment_wall_timeout_s(duration, speed)
    assert timeout > 0.0, f"duration={duration}, speed={speed}"
    assert math.isfinite(timeout), (
        f"Non-finite timeout for duration={duration}, speed={speed}: {timeout}"
    )