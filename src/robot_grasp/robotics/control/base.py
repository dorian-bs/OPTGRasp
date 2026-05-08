"""Controller base class for force-control policy execution.

Role in runtime architecture:
    Provides the abstract interface and shared infrastructure for all
    force-control implementations (PID, MPC).  Eliminates dynamic attribute
    injection and hasattr-based duck typing by declaring every force-intent
    field as an explicit class attribute.
Key collaborators:
    - ForceIntentPolicy (force_intent.py)
    - ReleaseContactState (force_intent.py)
    - FORCE_INTENT_DEFAULTS (defaults.py)
Invariants and safety constraints:
    - Force-control outputs must be bounded with explicit fallback behavior.
    - All force-intent attributes are explicit class attributes, not injected.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from robot_grasp.robotics.control.defaults import FORCE_INTENT_DEFAULTS
from robot_grasp.robotics.control.force_intent import (
    ForceIntentPolicy,
    ForceIntentPolicyConfig,
    ReleaseContactState,
)


class ControllerBase(ABC):
    """Abstract base for force controllers with force-intent infrastructure.

    Subclasses must implement :meth:`update` with their own signature and
    internal control law.  Shared infrastructure -- telemetry bookkeeping,
    force-intent default attributes, intent-policy synchronisation, and
    release-contact state management -- lives here so that every controller
    inherits it identically.
    """

    # -- Core output attributes ------------------------------------------------
    output_limit: float
    max_velocity: float

    # -- Telemetry (read by UI) ------------------------------------------------
    last_output: float
    last_error: float
    last_p: float
    last_i: float
    last_d: float

    # -- Force-intent infrastructure -------------------------------------------
    intent_policy: ForceIntentPolicy
    _release_contact_state: ReleaseContactState

    # -- All 22 force-intent defaults as explicit annotations ------------------
    pre_contact_force_threshold: float
    pre_contact_force_scale: float
    pre_contact_velocity_scale: float
    zero_target_touch_threshold: float
    zero_target_release_open_ratio: float
    release_target_threshold: float
    release_contact_threshold: float
    release_contact_hysteresis: float
    release_contact_confirm_steps: int
    release_noise_force_floor: float
    release_contact_filter_alpha: float
    release_contact_velocity_scale: float
    release_hold_nonnegative: bool
    release_full_scale_force: float
    release_base_open: float
    release_extra_open: float
    release_curve_gain: float
    low_force_target_threshold: float
    low_force_precontact_output_ratio: float
    low_force_velocity_scale: float
    observer_windup_target_threshold: float
    observer_windup_force_threshold: float
    open_loop_force_tolerance: float

    def __init__(self, output_limit: float, max_velocity: float) -> None:
        """Initialize shared controller limits, telemetry, and force-intent state.

        Args:
            output_limit: Absolute bound on control output magnitude.
            max_velocity: Maximum slew rate for output changes.
        """
        self.output_limit = float(output_limit)
        self.max_velocity = float(max_velocity)

        # Telemetry
        self.last_output = 0.0
        self.last_error = 0.0
        self.last_p = 0.0
        self.last_i = 0.0
        self.last_d = 0.0

        # Apply force-intent defaults as explicit attributes
        for key, value in FORCE_INTENT_DEFAULTS.items():
            setattr(self, key, value)

        # Force-intent policy and release state
        self.intent_policy = ForceIntentPolicy(ForceIntentPolicyConfig())
        self._release_contact_state = ReleaseContactState()

    @abstractmethod
    def update(self, measurement: float, dt: float, **kwargs) -> float:
        """Compute bounded control output for current measurement.

        Concrete implementations define their own positional/keyword
        arguments; the abstract signature uses ``**kwargs`` so that both
        PID and MPC variants satisfy the contract.
        """
        ...

    def _sync_intent_policy(self) -> None:
        """Propagate runtime-tunable force-intent fields to the policy object."""
        self.intent_policy.sync_from_source(self)

    def _update_release_contact_state(self, current_force: float) -> tuple[float, bool]:
        """Filter and debounce release contact state to suppress fingertip-noise spikes."""
        self._release_contact_state, release_force, in_contact = (
            self.intent_policy.update_release_contact_state(
                current_force=current_force,
                state=self._release_contact_state,
            )
        )
        return float(release_force), bool(in_contact)
