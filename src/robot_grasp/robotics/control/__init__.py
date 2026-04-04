"""Runtime module for robot_grasp.robotics.control.

Role in runtime architecture:
    Implements bounded force-control logic and control inference utilities used by runtime closed loops.
Key collaborators:
    - `robot_grasp.robotics.control.force_intent.ForceControlPhase`
    - `robot_grasp.robotics.control.force_intent.ForceIntentPolicy`
    - `robot_grasp.robotics.control.force_intent.ForceIntentPolicyConfig`
    - `robot_grasp.robotics.control.inference.BilateralTopology`
Invariants and safety constraints:
    - Keep force outputs bounded and fallback semantics explicit under failure paths.
    - Preserve deterministic control cadence and anti-oscillation safety expectations.
"""

from .force_intent import (
    ForceControlPhase,
    ForceIntentPolicy,
    ForceIntentPolicyConfig,
)
from .inference import (
    BilateralTopology,
    GripperTopology,
    MultiActuatorTopology,
    SingleActuatorTopology,
    infer_gripper_topology,
    infer_lift_target_bounds,
    infer_pid_gain_bounds,
)
from .mpc import RobustGraspMPC
from .pid import PIDController

__all__ = [
    "PIDController",
    "RobustGraspMPC",
    "BilateralTopology",
    "GripperTopology",
    "MultiActuatorTopology",
    "SingleActuatorTopology",
    "infer_gripper_topology",
    "infer_lift_target_bounds",
    "infer_pid_gain_bounds",
    "ForceControlPhase",
    "ForceIntentPolicy",
    "ForceIntentPolicyConfig",
]
