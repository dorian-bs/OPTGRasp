"""Regression and contract coverage for tests.test_scenario_force_target_sync.

Role in runtime architecture:
    Verifies deterministic behavior and regression contracts for runtime-critical modules.
Key collaborators:
    - `robot_grasp.ui.runtime.shared.defaults`
    - `robot_grasp.ui.runtime.physics.mixins.loop.PhysicsThreadLoopMixin`
Invariants and safety constraints:
    - Tests should encode deterministic and realism-critical contracts as explicit assertions.
    - Avoid brittle checks that depend on nondeterministic ordering or timing side effects.
"""

import threading
import unittest
from types import SimpleNamespace

import numpy as np

import robot_grasp.ui.runtime.shared.defaults as ui_defaults
from robot_grasp.ui.runtime.physics.mixins.loop import PhysicsThreadLoopMixin


class _DummyLoop(PhysicsThreadLoopMixin):
    def __init__(self):
        self.sys_time = 0.5
        self._active_scenario_id = "lift_cycle"
        self._scenario_settle_started_at = None
        self.scenario_stop_tail_s = 1.0
        self.scenario_settle_target_eps = 0.03
        self.scenario_settle_force_eps = 0.05
        self.scenario_settle_hold_s = 0.30
        self.state = SimpleNamespace(
            lock=threading.Lock(),
            control_mode=ui_defaults.DEFAULT_CONTROL_MODE,
            optimization_running=False,
            optimization_preview_done=False,
            target_force=0.0,
            scenario_end_time_s=float(getattr(ui_defaults, "DEFAULT_SCENARIO_END_TIME_S", 8.0)),
            scenario_max_force_n=float(getattr(ui_defaults, "DEFAULT_SCENARIO_MAX_FORCE_N", 1.0)),
            scenario_runtime_tuning={},
        )
        self.scenario_player = SimpleNamespace(
            scenario_id="lift_cycle",
            scenario=SimpleNamespace(
                target_force_times=np.array([0.0, 1.0], dtype=float),
                target_force_values=np.array([0.2, 1.0], dtype=float),
            ),
        )


class TestScenarioForceTargetSync(unittest.TestCase):
    """Implement TestScenarioForceTargetSync behavior."""
    def test_updates_target_force_for_non_manual_scenario(self):
        """Validate updates target force for non manual scenario."""
        loop = _DummyLoop()

        loop._sync_target_force_from_scenario()

        self.assertGreater(loop.state.target_force, 0.0)

    def test_default_scenario_uses_target_force_profile_when_present(self):
        """Validate default scenario can drive target force when profile data exists."""
        loop = _DummyLoop()
        loop.scenario_player.scenario_id = ui_defaults.DEFAULT_SCENARIO_ID

        loop._sync_target_force_from_scenario()

        self.assertGreater(loop.state.target_force, 0.0)

    def test_skips_non_force_control_mode(self):
        """Validate skips non force control mode."""
        loop = _DummyLoop()
        loop.state.target_force = 0.44
        loop.state.control_mode = "Position"

        loop._sync_target_force_from_scenario()

        self.assertAlmostEqual(loop.state.target_force, 0.44)

    def test_scales_target_force_to_configured_max_force(self):
        """Validate scales target force to configured max force."""
        loop = _DummyLoop()
        loop.state.scenario_max_force_n = 2.0

        loop._sync_target_force_from_scenario()

        # At t=0.5, base target is 0.6 from [0.2, 1.0]; scaled by 2.0/1.0.
        self.assertAlmostEqual(loop.state.target_force, 1.2, places=6)

    def test_supports_signed_target_force_for_release_trajectories(self):
        """Validate scenario force sync preserves negative target semantics."""
        loop = _DummyLoop()
        loop.state.scenario_max_force_n = 2.0
        loop.scenario_player.scenario = SimpleNamespace(
            target_force_times=np.array([0.0, 1.0], dtype=float),
            target_force_values=np.array([-0.2, -1.0], dtype=float),
        )

        loop._sync_target_force_from_scenario()

        # At t=0.5, base target is -0.6 from [-0.2, -1.0]; scaled by 2.0/1.0.
        self.assertAlmostEqual(loop.state.target_force, -1.2, places=6)

    def test_clamps_signed_target_to_symmetric_scenario_limit(self):
        """Validate signed scenario targets clamp symmetrically to max-force limit."""
        loop = _DummyLoop()
        loop.state.scenario_max_force_n = 0.4
        loop.scenario_player.scenario = SimpleNamespace(
            target_force_times=np.array([0.0, 1.0], dtype=float),
            target_force_values=np.array([-3.0, -3.0], dtype=float),
        )

        loop._sync_target_force_from_scenario()

        self.assertAlmostEqual(loop.state.target_force, -0.4, places=6)

    def test_clamps_positive_target_to_symmetric_scenario_limit(self):
        """Validate positive scenario targets clamp to the same symmetric max-force limit."""
        loop = _DummyLoop()
        loop.state.scenario_max_force_n = 0.4
        loop.scenario_player.scenario = SimpleNamespace(
            target_force_times=np.array([0.0, 1.0], dtype=float),
            target_force_values=np.array([3.0, 3.0], dtype=float),
        )

        loop._sync_target_force_from_scenario()

        self.assertAlmostEqual(loop.state.target_force, 0.4, places=6)

    def test_signed_interpolation_preserves_release_to_track_transition(self):
        """Validate signed interpolation keeps negative/positive phases across zero crossing."""
        loop = _DummyLoop()
        loop.state.scenario_max_force_n = 2.0
        loop.scenario_player.scenario = SimpleNamespace(
            target_force_times=np.array([0.0, 1.0], dtype=float),
            target_force_values=np.array([-1.0, 1.0], dtype=float),
        )

        loop.sys_time = 0.25
        loop._sync_target_force_from_scenario()
        release_target = float(loop.state.target_force)

        loop.sys_time = 0.75
        loop._sync_target_force_from_scenario()
        track_target = float(loop.state.target_force)

        self.assertLess(release_target, 0.0)
        self.assertGreater(track_target, 0.0)
        self.assertAlmostEqual(abs(release_target), abs(track_target), places=6)

    def test_manual_controller_mode_uses_configured_end_time_cutoff(self):
        """Validate manual controller mode uses configured end time cutoff."""
        loop = _DummyLoop()
        loop._active_scenario_id = ui_defaults.DEFAULT_SCENARIO_ID
        loop.state.scenario_end_time_s = 8.0
        loop.sys_time = 7.96

        should_pause = loop._scenario_should_pause(
            scenario_t_max=None,
            target=0.5,
            smart_force=0.4,
            peak_force=0.5,
        )

        self.assertTrue(should_pause)

    def test_scenario_max_time_is_clamped_by_configured_end_time(self):
        """Validate scenario max time is clamped by configured end time."""
        loop = _DummyLoop()
        loop.state.scenario_runtime_tuning = {
            "lift_cycle": {
                "end_time_s": 0.6,
            }
        }

        t_max = loop._scenario_max_time()

        self.assertAlmostEqual(t_max, 0.6, places=6)

    def test_scenario_max_time_uses_independent_per_scenario_values(self):
        """Validate scenario max time uses independent per scenario values."""
        loop = _DummyLoop()
        loop.state.scenario_runtime_tuning = {
            "lift_cycle": {"end_time_s": 0.6},
            "grip_pulses": {"end_time_s": 3.0},
        }

        t_lift = loop._scenario_max_time()
        loop.scenario_player.scenario_id = "grip_pulses"
        loop.scenario_player.scenario = SimpleNamespace(
            times=np.array([0.0, 7.3], dtype=float),
            target_force_times=np.array([0.0, 7.3], dtype=float),
            target_force_values=np.array([0.0, 1.0], dtype=float),
        )
        t_pulses = loop._scenario_max_time()

        self.assertAlmostEqual(t_lift, 0.6, places=6)
        self.assertAlmostEqual(t_pulses, 3.0, places=6)

    def test_manual_hold_uses_configured_end_time(self):
        """Validate manual hold uses configured end time."""
        loop = _DummyLoop()
        loop.scenario_player.scenario_id = ui_defaults.DEFAULT_SCENARIO_ID
        loop.scenario_player.scenario = SimpleNamespace(
            times=np.array([0.0, 5.0], dtype=float),
            target_force_times=np.array([0.0, 5.0], dtype=float),
            target_force_values=np.array([0.0, 0.0], dtype=float),
        )
        loop.state.scenario_runtime_tuning = {
            ui_defaults.DEFAULT_SCENARIO_ID: {"end_time_s": 11.0}
        }

        t_max = loop._scenario_max_time()

        self.assertAlmostEqual(t_max, 11.0, places=6)

    def test_optimization_running_disables_scenario_auto_pause(self):
        """Validate optimization running disables scenario auto pause."""
        loop = _DummyLoop()
        loop.state.optimization_running = True
        loop._active_scenario_id = ui_defaults.DEFAULT_SCENARIO_ID
        loop.state.scenario_end_time_s = 8.0
        loop.sys_time = 8.5

        should_pause = loop._scenario_should_pause(
            scenario_t_max=8.0,
            target=0.0,
            smart_force=0.0,
            peak_force=0.0,
        )

        self.assertFalse(should_pause)

    def test_optimization_preview_done_pauses_at_scenario_boundary(self):
        """Validate optimization preview pause request waits for scenario boundary."""
        loop = _DummyLoop()
        loop.state.optimization_running = True
        loop.state.optimization_preview_done = True

        loop.sys_time = 7.5
        early_pause = loop._scenario_should_pause(
            scenario_t_max=8.0,
            target=0.2,
            smart_force=0.2,
            peak_force=0.2,
        )
        self.assertFalse(early_pause)

        loop.sys_time = 8.0
        boundary_pause = loop._scenario_should_pause(
            scenario_t_max=8.0,
            target=0.2,
            smart_force=0.2,
            peak_force=0.2,
        )
        self.assertTrue(boundary_pause)

    def test_optimization_preview_done_pauses_without_scenario_max(self):
        """Validate preview pause request pauses when no scenario max time is available."""
        loop = _DummyLoop()
        loop.state.optimization_running = True
        loop.state.optimization_preview_done = True

        should_pause = loop._scenario_should_pause(
            scenario_t_max=None,
            target=0.2,
            smart_force=0.2,
            peak_force=0.2,
        )

        self.assertTrue(should_pause)


if __name__ == "__main__":
    unittest.main()
