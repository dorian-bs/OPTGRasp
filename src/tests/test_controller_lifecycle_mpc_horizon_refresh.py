"""Regression and contract coverage for tests.test_controller_lifecycle_mpc_horizon_refresh.

Role in runtime architecture:
    Verifies deterministic behavior and regression contracts for runtime-critical modules.
Key collaborators:
    - `robot_grasp.ui.runtime.physics.mixins.control_lifecycle.PhysicsThreadControlLifecycleMixin`
Invariants and safety constraints:
    - Tests should encode deterministic and realism-critical contracts as explicit assertions.
    - Avoid brittle checks that depend on nondeterministic ordering or timing side effects.
"""

import threading
import unittest
from types import SimpleNamespace

from robot_grasp.ui.runtime.physics.mixins.control_lifecycle import PhysicsThreadControlLifecycleMixin


class _DummyState:
    def __init__(self, controller_type="MPC", mpc_horizon=4):
        self.lock = threading.Lock()
        self.controller_type = controller_type
        self.mpc_horizon = int(mpc_horizon)


class _DummyRuntime(PhysicsThreadControlLifecycleMixin):
    def __init__(self, controller_type="MPC", state_horizon=4, active_horizon=4):
        self.state = _DummyState(controller_type=controller_type, mpc_horizon=state_horizon)
        self.ctrl = SimpleNamespace(N=int(active_horizon))
        self.init_calls = 0

    def init_controllers(self):
        """Rebuild controllers using the current state horizon value."""

        self.init_calls += 1
        requested = int(self.state.mpc_horizon)
        self.ctrl = SimpleNamespace(N=requested)


class TestControlLifecycleMpcHorizonRefresh(unittest.TestCase):
    """Implement TestControlLifecycleMpcHorizonRefresh behavior."""
    def test_refreshes_controller_when_mpc_horizon_changes(self):
        """Validate refreshes controller when mpc horizon changes."""
        runtime = _DummyRuntime(controller_type="MPC", state_horizon=4, active_horizon=4)
        with runtime.state.lock:
            runtime.state.mpc_horizon = 7

        updated = runtime._maybe_refresh_controller("MPC", "MPC")

        self.assertEqual(updated, "MPC")
        self.assertEqual(runtime.init_calls, 1)
        self.assertEqual(int(runtime.ctrl.N), 7)

    def test_does_not_refresh_when_mpc_horizon_is_unchanged(self):
        """Validate does not refresh when mpc horizon is unchanged."""
        runtime = _DummyRuntime(controller_type="MPC", state_horizon=6, active_horizon=6)

        updated = runtime._maybe_refresh_controller("MPC", "MPC")

        self.assertEqual(updated, "MPC")
        self.assertEqual(runtime.init_calls, 0)

    def test_keeps_existing_type_change_behavior(self):
        """Validate keeps existing type change behavior."""
        runtime = _DummyRuntime(controller_type="PID", state_horizon=8, active_horizon=4)

        updated = runtime._maybe_refresh_controller("PID", "MPC")

        self.assertEqual(updated, "PID")
        self.assertEqual(runtime.init_calls, 1)


if __name__ == "__main__":
    unittest.main()
