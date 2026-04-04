"""Regression and contract coverage for tests.test_physics_thread_gripper_mapping.

Role in runtime architecture:
    Verifies deterministic behavior and regression contracts for runtime-critical modules.
Key collaborators:
    - `robot_grasp.robotics.control.force_intent.ForceIntentPolicy`
    - `robot_grasp.robotics.control.force_intent.ForceIntentPolicyConfig`
    - `robot_grasp.robotics.control.inference.topology.MultiActuatorTopology`
    - `robot_grasp.robotics.sensing.utils.torque_scalar`
Invariants and safety constraints:
    - Tests should encode deterministic and realism-critical contracts as explicit assertions.
    - Avoid brittle checks that depend on nondeterministic ordering or timing side effects.
"""

import unittest
from types import SimpleNamespace
from unittest import mock

import numpy as np

from robot_grasp.robotics.control.force_intent import ForceIntentPolicy, ForceIntentPolicyConfig
from robot_grasp.robotics.control.pid import PIDController
from robot_grasp.robotics.control.inference.topology import MultiActuatorTopology
from robot_grasp.robotics.sensing.utils import torque_scalar
from robot_grasp.ui.runtime.physics import PhysicsThread
from robot_grasp.ui.runtime.shared import SharedState


class TestPhysicsThreadGripperMapping(unittest.TestCase):
    """Implement TestPhysicsThreadGripperMapping behavior."""
    def _build_thread(self, out_limit=1.0):
        state = SharedState()
        state.out_limit = float(out_limit)
        worker = PhysicsThread(state)
        worker.gripper_actuator_idx = 0
        return worker

    def test_unlimited_actuator_passthroughs_force_command(self):
        """Validate unlimited actuator passthroughs force command."""
        worker = self._build_thread(out_limit=1.0)
        worker.env = SimpleNamespace(
            model=SimpleNamespace(
                actuator_ctrllimited=np.array([0], dtype=np.int32),
                actuator_ctrlrange=np.array([[0.0, 0.0]], dtype=np.float64),
            )
        )

        mapped = worker._map_gripper_command_to_ctrl(1.75)
        self.assertAlmostEqual(mapped, 1.75)

    def test_limited_actuator_maps_from_normalized_command(self):
        """Validate limited actuator maps from normalized command."""
        worker = self._build_thread(out_limit=1.0)
        worker.env = SimpleNamespace(
            model=SimpleNamespace(
                actuator_ctrllimited=np.array([1], dtype=np.int32),
                actuator_ctrlrange=np.array([[-2.0, 2.0]], dtype=np.float64),
            )
        )

        mapped = worker._map_gripper_command_to_ctrl(0.5)
        self.assertAlmostEqual(mapped, 1.0)

    def test_noncanonical_force_mode_falls_back_to_closed_loop_updates(self):
        """Validate unsupported force-command tokens still run closed-loop control."""
        worker = self._build_thread(out_limit=1.0)

        class _CountingController:
            def __init__(self):
                self.calls = 0

            def update(self, *args, **kwargs):
                self.calls += 1
                return 0.42

        worker.ctrl = _CountingController()
        worker.gripper_force_sign = 1.0

        grip_cmd = worker._compute_gripper_commands(
            control_cfg={
                "target_force": 1.6,
                "control_type": "PID",
                "control_mode": "Force",
                "force_command_mode": "Open-loop",
                "position_target": 0.0,
            },
            measured_force=0.25,
        )

        self.assertAlmostEqual(grip_cmd, 0.42)
        self.assertEqual(worker.ctrl.calls, 1)
        self.assertFalse(worker._direct_open_loop_target_met)
        self.assertAlmostEqual(worker._direct_open_loop_feedback_force, 0.0)

    def test_noncanonical_force_mode_ignores_ideal_force_shortcuts(self):
        """Validate unsupported force-command mode does not use ideal-force open-loop path."""
        worker = self._build_thread(out_limit=1.0)

        worker.ctrl = mock.Mock(output_limit=0.6, max_velocity=2.0)
        worker.ctrl.update.return_value = 0.3
        worker.gripper_force_sign = 1.0

        cfg = {
            "target_force": 1.0,
            "control_type": "PID",
            "control_mode": "Force",
            "force_command_mode": "Open-loop",
            "position_target": 0.0,
        }

        grip_cmd = worker._compute_gripper_commands(
            control_cfg=cfg,
            measured_force=0.2,
            ideal_force=1.2,
        )

        args, kwargs = worker.ctrl.update.call_args
        self.assertAlmostEqual(float(args[0]), 0.2)
        self.assertAlmostEqual(float(args[2]), 1.0)
        self.assertEqual(kwargs, {})
        self.assertAlmostEqual(grip_cmd, 0.3)
        self.assertFalse(worker._direct_open_loop_target_met)
        self.assertAlmostEqual(worker._direct_open_loop_feedback_force, 0.0)

    def test_closed_loop_zero_target_holds_barely_open_command(self):
        """Validate closed-loop zero target settles to a small open command."""
        worker = self._build_thread(out_limit=1.0)
        worker.ctrl = PIDController(kp=1.0, ki=0.0, kd=0.0, setpoint=0.0, output_limit=1.0, max_velocity=2.5)
        worker.ctrl.zero_target_release_open_ratio = 0.02
        worker.gripper_force_sign = 1.0

        grip_cmd = 0.0
        for _ in range(8):
            grip_cmd = worker._compute_gripper_commands(
                control_cfg={
                    "target_force": 0.0,
                    "control_type": "PID",
                    "control_mode": "Force",
                    "force_command_mode": "Closed-loop",
                    "position_target": 0.0,
                },
                measured_force=0.0,
            )

        self.assertLess(grip_cmd, -0.005)
        self.assertGreater(grip_cmd, -0.08)

    def test_closed_loop_negative_half_newton_target_opens_gripper(self):
        """A -0.5N target should command a clearly open gripper posture."""
        worker = self._build_thread(out_limit=1.0)
        worker.ctrl = PIDController(kp=1.0, ki=0.0, kd=0.0, setpoint=-0.5, output_limit=1.0, max_velocity=2.5)
        worker.gripper_force_sign = 1.0

        grip_cmd = 0.0
        for _ in range(8):
            grip_cmd = worker._compute_gripper_commands(
                control_cfg={
                    "target_force": -0.5,
                    "control_type": "PID",
                    "control_mode": "Force",
                    "force_command_mode": "Closed-loop",
                    "position_target": 0.0,
                },
                measured_force=0.0,
            )

        self.assertLess(grip_cmd, -0.18)

    def test_compute_force_observation_prefers_modeled_ideal_force_map(self):
        """Validate compute force observation prefers modeled ideal force map."""
        worker = self._build_thread(out_limit=1.0)
        worker.env = SimpleNamespace(sensor_processors={})
        worker.sensor_force_signs = {"tactile_left_tip": 1.0}
        worker.tactile_force_sign = 1.0

        obs = {
            "tactile_left_tip": 2.4,
            "__ideal_forces__": {"tactile_left_tip": 1.75},
        }

        result = worker._compute_force_observation(obs)
        raw_ideal_force = float(result[5])
        tactile_ideal_force_map = dict(result[6])

        self.assertAlmostEqual(float(raw_ideal_force), 1.75, places=6)
        self.assertIn("tactile_left_tip", tactile_ideal_force_map)
        self.assertAlmostEqual(float(tactile_ideal_force_map["tactile_left_tip"]), 1.75, places=6)

    def test_controller_input_filter_can_be_disabled(self):
        """Validate controller input filter can be disabled."""
        worker = self._build_thread(out_limit=1.0)
        worker._smart_force_filter_enabled = True
        worker._smart_force_filter_method = "lpf"
        worker._smart_force_alpha = 0.2
        worker._smart_force_filtered = 0.0

        filtered_value = worker._stabilize_smart_force(1.0, peak_force=1.0)
        self.assertLess(float(filtered_value), 1.0)

        worker._smart_force_filter_enabled = False
        unfiltered_value = worker._stabilize_smart_force(2.5, peak_force=2.5)
        self.assertAlmostEqual(float(unfiltered_value), 2.5, places=6)
        self.assertAlmostEqual(float(worker._smart_force_filtered), 2.5, places=6)

    def test_abg_filter_bounds_extreme_parameter_spikes(self):
        """Validate abg filter bounds extreme parameter spikes."""
        worker = self._build_thread(out_limit=1.0)
        worker._smart_force_filter_enabled = True
        worker._smart_force_filter_method = "abg"
        worker._smart_force_alpha = 0.95
        worker._smart_force_beta = 1.0
        worker._smart_force_gamma = 1.0
        worker._smart_force_filtered = 0.0
        worker._smart_force_velocity = 0.0
        worker._smart_force_acceleration = 0.0
        worker._smart_force_filter_initialized = False
        worker.controller_rate_hz = 50.0
        worker._controller_last_dt_s = 1.0 / 50.0

        with worker.state.lock:
            worker.state.target_force = 25.0
            worker.state.scenario_max_force_n = 25.0

        sequence = [0.0, 25.0, 0.0, 18.0, 0.0] * 20
        outputs = [float(worker._stabilize_smart_force(raw, peak_force=raw)) for raw in sequence]
        outputs.extend(float(worker._stabilize_smart_force(0.0, peak_force=0.0)) for _ in range(20))

        self.assertTrue(all(np.isfinite(v) for v in outputs))
        self.assertLessEqual(max(outputs), 55.0)
        self.assertLessEqual(outputs[-1], 2.0)

    def test_robust_lpf_filter_suppresses_single_outlier(self):
        """Validate robust lpf filter suppresses single outlier."""
        worker = self._build_thread(out_limit=1.0)
        worker._smart_force_filter_enabled = True
        worker._smart_force_filter_method = "robust_lpf"
        worker._smart_force_alpha = 1.0
        worker._smart_force_beta = 1.0
        worker._smart_force_gamma = 1.0
        worker._smart_force_filtered = 0.0
        worker._smart_force_velocity = 0.0
        worker._smart_force_acceleration = 0.0
        worker._smart_force_filter_initialized = False

        with worker.state.lock:
            worker.state.target_force = 2.0
            worker.state.scenario_max_force_n = 2.0

        sequence = [0.5, 0.5, 20.0, 0.5, 0.5, 0.5]
        outputs = [float(worker._stabilize_smart_force(raw, peak_force=raw)) for raw in sequence]

        self.assertTrue(all(np.isfinite(v) for v in outputs))
        self.assertLess(outputs[2], 6.0)
        self.assertLess(outputs[3], outputs[2])
        self.assertLess(outputs[-1], 2.0)

    def test_open_loop_policy_converges_without_steady_state_offset(self):
        """Validate open loop policy converges without steady state offset."""
        policy = ForceIntentPolicy(ForceIntentPolicyConfig())
        target = 2.0
        output = 0.0
        target_met = False

        for _ in range(500):
            measured = float(output)
            _du, output, target_met = policy.open_loop_direct_command(
                last_output=float(output),
                ideal_force=float(measured),
                target_f0=float(target),
                dt=1.0 / 50.0,
                output_limit=2.1,
                max_velocity=2.0,
            )

        self.assertTrue(target_met)
        self.assertGreaterEqual(float(output), 1.99)

    def test_closed_loop_force_mode_auto_scales_output_limit_for_unlimited_actuator(self):
        """Validate closed loop force mode auto scales output limit for unlimited actuator."""
        worker = self._build_thread(out_limit=0.55)
        worker.env = SimpleNamespace(
            model=SimpleNamespace(
                nu=1,
                actuator_ctrllimited=np.array([0], dtype=np.int32),
                actuator_ctrlrange=np.array([[0.0, 0.0]], dtype=np.float64),
            )
        )

        class _TrackingController:
            def __init__(self):
                self.output_limit = 0.55
                self.max_velocity = 2.0
                self.last_p = 0.0
                self.last_i = 0.0
                self.last_d = 0.0
                self.last_error = 0.0
                self.last_output = 0.0
                self.seen_limit = None

            def update(self, measurement, dt, target_force=None):
                self.seen_limit = float(self.output_limit)
                self.last_output = float(self.output_limit)
                return float(self.output_limit)

        worker.ctrl = _TrackingController()
        worker.gripper_force_sign = 1.0

        grip_cmd = worker._compute_gripper_commands(
            control_cfg={
                "target_force": 2.0,
                "control_type": "PID",
                "control_mode": "Force",
                "force_command_mode": "Closed-loop",
                "position_target": 0.0,
            },
            measured_force=0.0,
        )

        self.assertIsNotNone(worker.ctrl.seen_limit)
        self.assertGreater(worker.ctrl.seen_limit, 2.0)
        self.assertAlmostEqual(grip_cmd, worker.ctrl.seen_limit)

    def test_closed_loop_force_mode_keeps_user_limit_for_limited_actuator(self):
        """Validate closed loop force mode keeps user limit for limited actuator."""
        worker = self._build_thread(out_limit=0.55)
        worker.env = SimpleNamespace(
            model=SimpleNamespace(
                nu=1,
                actuator_ctrllimited=np.array([1], dtype=np.int32),
                actuator_ctrlrange=np.array([[-1.0, 1.0]], dtype=np.float64),
            )
        )

        class _TrackingController:
            def __init__(self):
                self.output_limit = 0.55
                self.max_velocity = 2.0
                self.last_p = 0.0
                self.last_i = 0.0
                self.last_d = 0.0
                self.last_error = 0.0
                self.last_output = 0.0
                self.seen_limit = None

            def update(self, measurement, dt, target_force=None):
                self.seen_limit = float(self.output_limit)
                self.last_output = float(self.output_limit)
                return float(self.output_limit)

        worker.ctrl = _TrackingController()
        worker.gripper_force_sign = 1.0

        grip_cmd = worker._compute_gripper_commands(
            control_cfg={
                "target_force": 2.0,
                "control_type": "PID",
                "control_mode": "Force",
                "force_command_mode": "Closed-loop",
                "position_target": 0.0,
            },
            measured_force=0.0,
        )

        self.assertIsNotNone(worker.ctrl.seen_limit)
        self.assertAlmostEqual(worker.ctrl.seen_limit, 0.55)
        self.assertAlmostEqual(grip_cmd, 0.55)

    def test_closed_loop_pid_uses_controller_sampling_rate_for_dt(self):
        """Validate closed loop pid uses controller sampling rate for dt."""
        worker = self._build_thread(out_limit=0.8)
        worker.env = SimpleNamespace(
            model=SimpleNamespace(
                nu=1,
                actuator_ctrllimited=np.array([1], dtype=np.int32),
                actuator_ctrlrange=np.array([[-1.0, 1.0]], dtype=np.float64),
            )
        )
        worker.controller_rate_hz = 125.0

        class _TrackingController:
            def __init__(self):
                self.output_limit = 0.8
                self.max_velocity = 2.0
                self.last_p = 0.0
                self.last_i = 0.0
                self.last_d = 0.0
                self.last_error = 0.0
                self.last_output = 0.0
                self.seen_dt = None

            def update(self, measurement, dt, target_force=None):
                self.seen_dt = float(dt)
                self.last_output = 0.1
                return 0.1

        worker.ctrl = _TrackingController()
        worker.gripper_force_sign = 1.0

        worker._compute_gripper_commands(
            control_cfg={
                "target_force": 1.0,
                "control_type": "PID",
                "control_mode": "Force",
                "force_command_mode": "Closed-loop",
                "position_target": 0.0,
            },
            measured_force=0.0,
        )

        self.assertIsNotNone(worker.ctrl.seen_dt)
        self.assertAlmostEqual(worker.ctrl.seen_dt, 1.0 / 125.0, places=9)

    def test_step_env_action_prefers_step_physics_fast_path(self):
        """Validate step env action prefers step physics fast path."""
        worker = self._build_thread(out_limit=0.8)
        calls = []

        class _FastEnv:
            def step_physics(self, action=None, nstep=1):
                calls.append((float(action[0]), int(nstep)))

            def step(self, action=None):
                raise AssertionError("legacy env.step should not be called when step_physics exists")

        worker.env = _FastEnv()
        worker.control_steps = 7
        worker.sim_dt = 0.002
        worker.sys_time = 1.0

        worker._step_env_action(np.array([0.3], dtype=np.float64))

        self.assertEqual(calls, [(0.3, 7)])
        self.assertAlmostEqual(worker.sys_time, 1.014, places=9)

    def test_multi_topology_weights_are_applied_per_finger(self):
        """Validate multi topology weights are applied per finger."""
        worker = self._build_thread(out_limit=1.0)
        worker.env = SimpleNamespace(model=SimpleNamespace())
        worker.gripper_topology = MultiActuatorTopology(
            actuator_indices=[1, 2, 3, 4, 5, 6, 7, 8],
            actuator_dirs=[-1.0, -1.0, -1.0, -1.0, 1.0, 1.0, -1.0, -1.0],
        )

        name_map = {
            1: "cmd_left_j1",
            2: "cmd_left_j2",
            3: "cmd_front_j1",
            4: "cmd_front_j2",
            5: "cmd_right_j1",
            6: "cmd_right_j2",
            7: "cmd_back_j1",
            8: "cmd_back_j2",
        }

        with mock.patch(
            "robot_grasp.ui.runtime.physics.mixins.actuation.mujoco.mj_id2name",
            side_effect=lambda _model, _obj, idx: name_map.get(int(idx), ""),
        ):
            offsets = worker._topology_joint_offsets(
                1.0,
                {"prox_weight": 0.4, "dist_weight": 0.6},
            )

        self.assertAlmostEqual(offsets[1], -0.4)
        self.assertAlmostEqual(offsets[2], -0.6)
        self.assertAlmostEqual(offsets[3], -0.4)
        self.assertAlmostEqual(offsets[4], -0.6)
        self.assertAlmostEqual(offsets[5], 0.4)
        self.assertAlmostEqual(offsets[6], 0.6)
        self.assertAlmostEqual(offsets[7], -0.4)
        self.assertAlmostEqual(offsets[8], -0.6)

    def test_torque_scalar_uses_signed_dominant_component_for_3d_torque(self):
        """Validate torque scalar uses signed dominant component for 3d torque."""
        obs = {
            "torque_front_j1": np.array([0.7, 0.0, 0.0], dtype=np.float64),
            "torque_back_j1": np.array([0.0, 0.0, -0.8], dtype=np.float64),
        }
        self.assertAlmostEqual(torque_scalar(obs, "torque_front_j1"), 0.7)
        self.assertAlmostEqual(torque_scalar(obs, "torque_back_j1"), -0.8)

    def test_aggregate_tactile_force_multi_finger_uses_mean(self):
        """Validate aggregate tactile force multi finger uses mean."""
        values = [1.0, 1.0, 0.2, 0.2]
        agg = PhysicsThread._aggregate_tactile_force(values)
        self.assertAlmostEqual(agg, float(np.mean(values)), places=9)

    def test_group_force_balance_scales_boost_weaker_groups(self):
        """Validate group force balance scales boost weaker groups."""
        worker = self._build_thread(out_limit=1.0)
        worker._latest_tactile_force_map = {
            "tactile_left_tip": 1.0,
            "tactile_right_tip": 1.0,
            "tactile_front_tip": 0.2,
            "tactile_back_tip": 0.2,
        }
        scales = worker._group_force_balance_scales(
            ["left", "front", "right", "back"],
            balance_gain=0.6,
        )
        self.assertGreater(scales["front"], scales["left"])
        self.assertGreater(scales["back"], scales["right"])
        self.assertGreater(scales["front"], 1.0)
        self.assertLess(scales["left"], 1.0)


if __name__ == "__main__":
    unittest.main()
