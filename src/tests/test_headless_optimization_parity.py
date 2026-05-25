"""Regression tests for headless optimization parity with UI mode.

Role in runtime architecture:
    Validate that dashboard-launched headless runs receive the same optimization
    parameters as non-headless runs and save through the same result persistence
    convention.
Key collaborators:
    - ``robot_grasp.optimization.headless_runner``
    - ``robot_grasp.ui.dashboard.analysis.headless.OptimizationHeadlessMixin``
    - ``robot_grasp.ui.runtime.shared.persistence.PersistenceService``
Invariants and safety constraints:
    - Headless result names use the UI/persistence naming convention.
    - UI-exported optimization preferences are not dropped before subprocess launch.
    - Each XML in a headless batch starts from the exported runtime baseline.
"""

from __future__ import annotations

import collections
import json
import threading
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from robot_grasp.optimization.headless_runner import run_headless_optimization_batch
from robot_grasp.ui.runtime.shared.persistence import PersistenceService

from _test_helpers import BaseDummyOptimization, DummyState


class _PayloadDummyOptimization(BaseDummyOptimization):
    """Provide pure UI-control helpers needed by payload construction."""

    @staticmethod
    def _normalize_tip_body_type(raw_value: object) -> str:
        """Normalize tip-body values for the payload test double."""

        return str(raw_value or "tip_geom")


class _FakeHeadlessState:
    """Provide the small SharedState surface needed by the headless batch runner."""

    def __init__(self, root_dir: Path) -> None:
        """Initialize fake state with isolated optimization-result persistence."""

        self.lock = threading.RLock()
        self.persistence = PersistenceService(root_dir / "runtime", root_dir / "optimization_results")
        self.optimization_total_generations = 0
        self.optimization_generation_duration_history: list[float] = []
        self.optimization_generation_history: list[float] = []
        self.optimization_best_history: list[float] = []
        self.optimization_best_candidates: list[dict] = []
        self.optimization_per_family_best_history: dict[str, list[float]] = {}
        self.optimization_per_family_stats: dict[str, dict] = {}
        self.optimization_best_fitness = float("-inf")
        self.optimization_status = "idle"
        self.optimization_saved_result_name = ""
        self.reset_flag = False
        self.pid_kp = 1.0
        self.scenario_id = "manual_hold"
        self.sensor_model_overrides = {}
        self.scenario_runtime_tuning = {}
        self.scenario_end_time_s = 1.0
        self.grasped_object_material_override_params = {}

    def load_sensor_preferences(self) -> None:
        """Accept sensor-preference loading calls from the runner."""

    def load_controller(self, name: str) -> None:
        """Accept controller-profile loading calls from the runner."""

        _ = name

    def set_last_used_xml(self, xml_file: str) -> None:
        """Accept last-XML persistence calls from the runner."""

        self.last_xml_file = str(xml_file)

    def save_optimization_result(self, result_name: str, payload: dict) -> bool:
        """Save via the real persistence service and mirror SharedState bookkeeping."""

        ok, file_name = self.persistence.write_optimization_result(result_name, payload)
        if ok:
            with self.lock:
                self.optimization_saved_result_name = str(file_name)
        return bool(ok)


class _FakePhysics:
    """No-op physics thread stand-in for headless-runner tests."""

    def __init__(self, state: _FakeHeadlessState) -> None:
        """Store the fake state."""

        self.state = state

    def start(self) -> None:
        """Accept physics start calls from the runner."""


class _FakeHeadlessSession:
    """Save deterministic fake optimization outputs for each runner invocation."""

    def __init__(self, state: _FakeHeadlessState, config: dict) -> None:
        """Initialize session and keep captured baselines for assertions."""

        self.state = state
        self.optimization_generations = int(config.get("optimization_generations", 1) or 1)
        self.optimization_result_name = ""
        self.captured_pid_kp_values: list[float] = []
        self.run_count = 0

    def _run_optimization_worker(self, progress_callback=None, raise_on_failure=False) -> None:
        """Pretend to run optimization and save a result using the active name."""

        _ = progress_callback
        _ = raise_on_failure
        self.run_count += 1
        with self.state.lock:
            self.captured_pid_kp_values.append(float(self.state.pid_kp))
        fitness = float(self.run_count)
        payload = {
            "best_fitness": fitness,
            "best_genome": {"pid_kp": float(self.state.pid_kp)},
            "best_candidates": [
                {
                    "candidate": {"pid_kp": float(self.state.pid_kp)},
                    "fitness": fitness,
                    "metrics": {},
                    "generation": self.run_count,
                }
            ],
        }
        self.state.save_optimization_result(self.optimization_result_name, payload)
        with self.state.lock:
            self.state.optimization_best_fitness = fitness
            self.state.optimization_status = f"finished | best={fitness:.4f}"
            self.state.optimization_best_candidates = list(payload["best_candidates"])
            self.state.optimization_total_generations = int(self.optimization_generations)
            self.state.optimization_generation_duration_history = [float(self.run_count)]
            self.state.optimization_generation_history = [fitness]
            self.state.optimization_best_history = [fitness]
            self.state.optimization_per_family_best_history = {
                "ideal": [fitness - 0.25],
                "N1": [fitness],
            }
            self.state.optimization_per_family_stats = {
                "ideal": {
                    "best_fitness": fitness - 0.25,
                    "generation": self.run_count,
                    "evaluated": 1,
                    "solution_cost_usd": 0.0,
                    "sigma": 0.1,
                },
                "N1": {
                    "best_fitness": fitness,
                    "generation": self.run_count,
                    "evaluated": 2,
                    "solution_cost_usd": 0.0,
                    "sigma": 0.2,
                },
            }
            # Simulate the real worker applying the best candidate after the run;
            # the next XML must still be restored to the exported baseline.
            self.state.pid_kp = 999.0


class TestHeadlessPayloadParity(unittest.TestCase):
    """Validate dashboard-built headless configs preserve UI preferences."""

    def test_headless_payload_contains_full_optimization_preferences(self):
        """Headless payload must include every non-headless preference key."""

        state = DummyState(lock=threading.RLock())
        ui = _PayloadDummyOptimization(
            state=state,
            optimization_seed=123,
            optimization_input_filter_methods_text="abg",
            optimization_evolution_use_moving_average=True,
            optimization_result_name="ui_named_run",
        )

        payload = ui._build_headless_optimization_payload()
        preferences = ui._optimization_preferences_payload()

        self.assertTrue(set(preferences).issubset(set(payload)))
        self.assertEqual(int(payload["optimization_seed"]), 123)
        self.assertEqual(str(payload["optimization_input_filter_methods_text"]), "abg")
        self.assertTrue(bool(payload["optimization_evolution_use_moving_average"]))
        self.assertEqual(str(payload["optimization_result_name"]), "ui_named_run")

    def test_headless_progress_syncs_per_family_graph_state(self):
        """Headless progress sync must hydrate per-family fitness plot fields."""

        state = DummyState(
            lock=threading.RLock(),
            optimization_total_generations=0,
            optimization_generation_duration_history=collections.deque(maxlen=8),
            optimization_generation_history=collections.deque(maxlen=8),
            optimization_best_history=collections.deque(maxlen=8),
            optimization_best_candidates=[],
            optimization_per_family_best_history={},
            optimization_per_family_stats={},
        )
        ui = _PayloadDummyOptimization(state=state)

        ui._sync_headless_progress_into_state(
            {
                "generation": 2,
                "generations": 5,
                "best_fitness": 1.5,
                "generation_duration_history": [3.0, 4.0],
                "generation_mean_history": [0.1, 0.2],
                "generation_best_history": [1.0, 1.5],
                "per_family_best_history": {
                    "ideal": [0.9, 1.1],
                    "N1": [1.0, 1.5],
                },
                "per_family_stats": {
                    "ideal": {
                        "best_fitness": 1.1,
                        "generation": 2,
                        "evaluated": 3,
                        "solution_cost_usd": 12.5,
                        "sigma": 0.01,
                    },
                    "N1": {
                        "best_fitness": 1.5,
                        "generation": 2,
                        "evaluated": 4,
                        "solution_cost_usd": 75.0,
                        "sigma": 0.02,
                    },
                },
            }
        )

        self.assertEqual(int(state.optimization_total_generations), 5)
        self.assertEqual(list(state.optimization_generation_duration_history), [3.0, 4.0])
        self.assertEqual(list(state.optimization_per_family_best_history["ideal"]), [0.9, 1.1])
        self.assertEqual(list(state.optimization_per_family_best_history["N1"]), [1.0, 1.5])
        self.assertAlmostEqual(float(state.optimization_per_family_stats["N1"]["best_fitness"]), 1.5)
        self.assertEqual(int(state.optimization_per_family_stats["N1"]["evaluated"]), 4)
        self.assertAlmostEqual(float(state.optimization_per_family_stats["N1"]["solution_cost_usd"]), 75.0)

    def test_headless_progress_clears_empty_evolution_histories(self):
        """Headless progress with no evolved categories must clear stale plot traces."""

        state = DummyState(
            lock=threading.RLock(),
            optimization_total_generations=0,
            optimization_generation_duration_history=collections.deque([1.0], maxlen=8),
            optimization_generation_history=collections.deque([0.5], maxlen=8),
            optimization_best_history=collections.deque([0.7], maxlen=8),
            optimization_best_candidates=[],
            optimization_per_family_best_history={},
            optimization_per_family_stats={},
            optimization_individual_index_history=collections.deque([1.0, 2.0], maxlen=8),
            optimization_evolved_numeric_history={"young": collections.deque([0.1, 0.2], maxlen=8)},
            optimization_evolved_categorical_fraction_history={
                "noise_quality_preset": {
                    "low": collections.deque([1.0, 0.5], maxlen=8),
                    "medium": collections.deque([0.0, 0.5], maxlen=8),
                    "high": collections.deque([0.0, 0.0], maxlen=8),
                }
            },
            optimization_evolved_categorical_raw_history={
                "noise_quality_preset": collections.deque(["low", "medium"], maxlen=8),
            },
            optimization_evolved_categorical_window_history={
                "noise_quality_preset": collections.deque(["medium"], maxlen=2),
            },
        )
        ui = _PayloadDummyOptimization(state=state)

        ui._sync_headless_progress_into_state(
            {
                "generation": 0,
                "generations": 5,
                "best_fitness": float("-inf"),
                "generation_duration_history": [],
                "generation_mean_history": [],
                "generation_best_history": [],
                "individual_index_history": [],
                "evolved_numeric_history": {},
                "evolved_categorical_fraction_history": {},
                "evolved_categorical_raw_history": {},
                "per_family_best_history": {},
                "per_family_stats": {},
            }
        )

        self.assertEqual(list(state.optimization_individual_index_history), [])
        self.assertEqual(state.optimization_evolved_numeric_history, {})
        self.assertEqual(state.optimization_evolved_categorical_fraction_history, {})
        self.assertEqual(state.optimization_evolved_categorical_raw_history, {})
        self.assertEqual(state.optimization_evolved_categorical_window_history, {})


class TestHeadlessResultNamingAndBaseline(unittest.TestCase):
    """Validate headless result persistence and per-XML baseline isolation."""

    def test_headless_uses_ui_result_name_and_numeric_suffixes(self):
        """Repeated headless saves use UI-style duplicate suffixes, not XML suffixes."""

        with tempfile.TemporaryDirectory() as tmp_dir:
            root_dir = Path(tmp_dir)
            progress_file = root_dir / "progress.json"
            state = _FakeHeadlessState(root_dir)
            session_holder: dict[str, _FakeHeadlessSession] = {}

            def _session_factory(fake_state, config):
                session = _FakeHeadlessSession(fake_state, config)
                session_holder["session"] = session
                return session

            with mock.patch(
                "robot_grasp.optimization.headless_runner.infer_lift_target_bounds",
                return_value=(0.0, 1.0),
            ), mock.patch(
                "robot_grasp.optimization.headless_runner._wait_for_reset_cycle",
                return_value=True,
            ):
                results = run_headless_optimization_batch(
                    {
                        "optimization_sensor_model_strict_mode": True,
                        "optimization_result_name": "ui_named_run",
                        "optimization_generations": 1,
                        "pid_kp": 12.5,
                    },
                    ["pincer/two_finger/scene.xml", "pincer/three_finger/scene.xml"],
                    progress_file=str(progress_file),
                    state_factory=lambda: state,
                    physics_factory=_FakePhysics,
                    session_factory=_session_factory,
                )

            self.assertEqual(
                [str(row.get("result_file", "")) for row in results],
                ["ui_named_run.json", "ui_named_run_2.json"],
            )
            self.assertTrue((root_dir / "optimization_results" / "ui_named_run.json").exists())
            self.assertTrue((root_dir / "optimization_results" / "ui_named_run_2.json").exists())
            self.assertEqual(
                session_holder["session"].captured_pid_kp_values,
                [12.5, 12.5],
            )
            progress_payload = json.loads(progress_file.read_text(encoding="utf-8"))
            self.assertEqual(list(progress_payload.get("per_family_best_history", {}).keys()), ["ideal", "N1"])
            self.assertAlmostEqual(float(progress_payload["per_family_stats"]["N1"]["best_fitness"]), 2.0)
            self.assertAlmostEqual(float(progress_payload["per_family_stats"]["N1"]["solution_cost_usd"]), 0.0)

    def test_empty_headless_result_name_uses_opt_sequence(self):
        """Empty headless result names delegate to persistence opt_NNNN naming."""

        with tempfile.TemporaryDirectory() as tmp_dir:
            root_dir = Path(tmp_dir)
            state = _FakeHeadlessState(root_dir)

            with mock.patch(
                "robot_grasp.optimization.headless_runner.infer_lift_target_bounds",
                return_value=(0.0, 1.0),
            ), mock.patch(
                "robot_grasp.optimization.headless_runner._wait_for_reset_cycle",
                return_value=True,
            ):
                results = run_headless_optimization_batch(
                    {
                        "optimization_sensor_model_strict_mode": True,
                        "optimization_result_name": "",
                        "optimization_generations": 1,
                    },
                    ["pincer/two_finger/scene.xml"],
                    state_factory=lambda: state,
                    physics_factory=_FakePhysics,
                    session_factory=lambda fake_state, config: _FakeHeadlessSession(fake_state, config),
                )

            self.assertEqual(str(results[0].get("result_file", "")), "opt_0001.json")
            self.assertTrue((root_dir / "optimization_results" / "opt_0001.json").exists())

    def test_headless_fitness_grid_saves_each_run_in_named_folder(self):
        """Headless grid search saves one result per sampled fitness setting."""

        with tempfile.TemporaryDirectory() as tmp_dir:
            root_dir = Path(tmp_dir)
            state = _FakeHeadlessState(root_dir)

            with mock.patch(
                "robot_grasp.optimization.headless_runner.infer_lift_target_bounds",
                return_value=(0.0, 1.0),
            ), mock.patch(
                "robot_grasp.optimization.headless_runner._wait_for_reset_cycle",
                return_value=True,
            ):
                results = run_headless_optimization_batch(
                    {
                        "optimization_sensor_model_strict_mode": True,
                        "optimization_result_name": "grid_batch",
                        "optimization_generations": 1,
                        "optimization_fitness_grid_enabled": True,
                        "optimization_fitness_tracking_min": 0.0,
                        "optimization_fitness_tracking_max": 1.0,
                        "optimization_fitness_tracking_samples": 2,
                    },
                    ["pincer/two_finger/scene.xml"],
                    state_factory=lambda: state,
                    physics_factory=_FakePhysics,
                    session_factory=lambda fake_state, config: _FakeHeadlessSession(fake_state, config),
                )

            result_files = [str(row.get("result_file", "")) for row in results]
            self.assertEqual(len(result_files), 2)
            self.assertTrue(result_files[0].startswith("grid_batch/fitness_trk_0__"))
            self.assertTrue(result_files[1].startswith("grid_batch/fitness_trk_1__"))
            for file_name in result_files:
                self.assertTrue((root_dir / "optimization_results" / file_name).exists())


if __name__ == "__main__":
    unittest.main()
