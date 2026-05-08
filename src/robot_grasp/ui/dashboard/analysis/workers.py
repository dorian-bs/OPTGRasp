"""Parallel process-pool workers for headless optimization evaluation.

Role in runtime architecture:
    Provide subprocess-level evaluation of optimization candidates via
    ProcessPoolExecutor.  Each worker boots its own PhysicsThread and
    SharedState so candidate evaluation runs in isolation from the UI
    thread.
Key collaborators:
    - `robot_grasp.ui.dashboard.analysis.orchestration.OptimizationOrchestrationMixin`
    - `robot_grasp.ui.runtime.physics.PhysicsThread`
    - `robot_grasp.ui.runtime.shared.SharedState`
Invariants and safety constraints:
    - Workers never import or call DearPyGui APIs.
    - Each worker process has exactly one PhysicsThread; health-check
      restarts on thread death.
    - The cross-process stop Event is checked before every evaluation.
"""

from __future__ import annotations

import atexit
import time

import numpy as np

from robot_grasp.config.runtime_logging import log_event
from robot_grasp.robotics.sensing import defaults as sensor_defaults
from robot_grasp.ui.dashboard.analysis.orchestration import (
    OptimizationOrchestrationMixin,
)
from robot_grasp.ui.dashboard.interaction.controls import UIControlsMixin
import robot_grasp.ui.runtime.shared.defaults as ui_defaults


_PARALLEL_BATCH_WORKER_CONTEXT: dict | None = None


class _ParallelBatchWorkerSession(OptimizationOrchestrationMixin, UIControlsMixin):
    """Minimal non-DPG session reused by hidden process workers.

    NOTE: ``UIControlsMixin`` is required despite the headless context — the
    orchestration mixin calls a number of pure helpers that live on
    ``UIControlsMixin`` (sensor name normalisation, tip-material defaults,
    scenario CSV parsing, …).  A future refactor should extract those pure
    helpers into a shared utility module so the worker can drop the dashboard
    dependency entirely; until then, do NOT remove this base class.
    """

    def __init__(
        self,
        state: object,
        config: dict,
        stop_event: object | None = None,
    ) -> None:
        """Initialize worker session from serialized config dictionary.

        Args:
            state: SharedState instance for this worker process.
            config: Optimization preference dictionary from the coordinator.
            stop_event: Cross-process Event for cooperative cancellation.
        """
        self.state = state
        self.available_xmls: list = []
        self._optimization_stop_event = stop_event

        self.optimization_sensor_group_checkbox_tags: dict = {}
        self.optimization_sensor_family_checkbox_tags: dict = {}
        self.optimization_scenario_checkbox_tags: dict = {}

        opt_defaults = dict(ui_defaults.optimization_preferences_defaults())

        def _cast_like(default_value: object, raw_value: object) -> object:
            if isinstance(default_value, bool):
                return bool(raw_value)
            if isinstance(default_value, int) and not isinstance(default_value, bool):
                try:
                    return int(raw_value)
                except (TypeError, ValueError):
                    return int(default_value)
            if isinstance(default_value, float):
                try:
                    return float(raw_value)
                except (TypeError, ValueError):
                    return float(default_value)
            return str(raw_value or "")

        for field_name, default_value in opt_defaults.items():
            raw_value = config.get(field_name, default_value)
            setattr(self, field_name, _cast_like(default_value, raw_value))

        self.optimization_selected_saved_result: str = ""
        self.optimization_selected_best_candidate: str = ""
        self.optimization_best_candidate_map: dict = {}
        self.optimization_worker_thread = None


def _parallel_batch_worker_wait_for_reset(
    state: object,
    timeout_s: float = 12.0,
) -> bool:
    """Block until the physics thread acknowledges a reset or timeout expires.

    Args:
        state: SharedState instance to poll.
        timeout_s: Maximum wall-clock seconds to wait.

    Returns:
        True when the reset completed within the deadline.
    """
    deadline = time.time() + float(max(0.1, timeout_s))
    while time.time() < deadline:
        with state.lock:
            if not bool(getattr(state, "reset_flag", False)):
                return True
        time.sleep(0.05)
    return False


def _parallel_batch_worker_shutdown() -> None:
    """Clean up worker-local caches and stop the physics thread via atexit."""

    global _PARALLEL_BATCH_WORKER_CONTEXT  # noqa: PLW0603
    context = _PARALLEL_BATCH_WORKER_CONTEXT
    if context is None:
        return
    _PARALLEL_BATCH_WORKER_CONTEXT = None

    # Clear worker-local caches before exit.
    try:
        from robot_grasp.config.xml.builder import clear_xml_cache
        from robot_grasp.simulator.pinch_task import clear_model_cache

        clear_xml_cache()
        clear_model_cache()
    except Exception:  # safety-net: worker-local cache teardown must never raise at exit
        pass

    stop_event = context.get("stop_event")
    if stop_event is not None:
        try:
            stop_event.set()
        except Exception:  # safety-net: cross-process Event may already be torn down
            pass
    state = context.get("state")
    physics = context.get("physics")
    if state is not None:
        try:
            with state.lock:
                state.optimization_stop_requested = True
                state.mode = "pause"
        except Exception:  # safety-net: state may be partially constructed during exit
            pass
    if physics is not None and physics.is_alive():
        try:
            physics.join(timeout=2.0)
        except Exception:  # safety-net: best-effort thread join during shutdown
            pass


def _parallel_batch_worker_init(
    config: dict,
    baseline: dict,
    stop_event: object | None = None,
) -> None:
    """Boot a worker-local SharedState and PhysicsThread for candidate evaluation.

    Args:
        config: Serialized optimization preferences from the coordinator.
        baseline: Snapshot of the coordinator's SharedState at run start.
        stop_event: Cross-process Event shared with the coordinator.
    """
    global _PARALLEL_BATCH_WORKER_CONTEXT  # noqa: PLW0603

    from robot_grasp.robotics.robots.profiles import default_scenario_for_xml
    from robot_grasp.robotics.control.inference.actuator_limits import (
        infer_lift_target_bounds,
    )
    from robot_grasp.ui.runtime.physics import PhysicsThread
    from robot_grasp.ui.runtime.shared import SharedState

    cfg = dict(config or {})
    base = dict(baseline or {})

    state = SharedState()
    try:
        startup_profile = str(
            base.get(
                "active_profile",
                cfg.get("active_profile", ""),
            )
            or ""
        )
        if startup_profile:
            state.load_controller(startup_profile)
    except Exception:  # safety-net: optional startup profile load is best-effort
        pass

    state.load_sensor_preferences()
    state.headless_no_render = True

    xml_file = str(
        base.get("xml_file", ui_defaults.DEFAULT_XML_FILE)
        or ui_defaults.DEFAULT_XML_FILE
    )
    if xml_file:
        state.xml_file = xml_file
        state.set_last_used_xml(xml_file)
        try:
            state.lift_target_min, state.lift_target_max = infer_lift_target_bounds(
                xml_file
            )
        except Exception:  # safety-net: lift-target inference is advisory; defaults stand
            pass

    scenario_fallback = (
        default_scenario_for_xml(xml_file)
        if xml_file
        else str(ui_defaults.DEFAULT_SCENARIO_ID)
    )
    with state.lock:
        state.sensor_model_overrides = {
            str(k): dict(v)
            for k, v in dict(base.get("sensor_model_overrides", {}) or {}).items()
            if isinstance(k, str) and isinstance(v, dict)
        }
        state.scenario_id = str(
            base.get("scenario_id", scenario_fallback) or scenario_fallback
        )
        state.scenario_runtime_tuning = {
            str(k): dict(v)
            for k, v in dict(
                base.get("scenario_runtime_tuning", {}) or {}
            ).items()
            if isinstance(k, str) and isinstance(v, dict)
        }
        state.scenario_end_time_s = float(
            base.get(
                "scenario_end_time_s",
                getattr(ui_defaults, "DEFAULT_SCENARIO_END_TIME_S", 8.0),
            )
        )
        state.sensor_model_strict_mode = bool(
            cfg.get("optimization_sensor_model_strict_mode", True)
        )
        state.grasped_object_material_preset = str(
            ui_defaults.canonical_object_material_preset(
                base.get(
                    "grasped_object_material_preset",
                    getattr(
                        ui_defaults, "DEFAULT_OBJECT_MATERIAL_PRESET", "balanced"
                    ),
                )
            )
        )
        state.grasped_object_material_override_params = dict(
            base.get("grasped_object_material_override_params", {}) or {}
        )
        state.target_force = float(
            base.get("target_force", ui_defaults.DEFAULT_TARGET_FORCE)
        )
        state.controller_type = str(
            base.get("controller_type", ui_defaults.DEFAULT_CONTROLLER_TYPE)
            or ui_defaults.DEFAULT_CONTROLLER_TYPE
        )
        for key in (
            "pid_kp",
            "pid_ki",
            "pid_kd",
            "mpc_q",
            "mpc_r",
            "mpc_lf",
            "mpc_ld",
            "out_limit",
            "max_vel",
            "pre_contact_velocity_scale",
            "controller_sampling_rate_hz",
            "controller_input_filter_alpha",
            "controller_input_filter_beta",
            "controller_input_filter_gamma",
            "pid_controller_input_filter_alpha",
            "mpc_controller_input_filter_alpha",
            "pid_controller_input_filter_beta",
            "mpc_controller_input_filter_beta",
            "pid_controller_input_filter_gamma",
            "mpc_controller_input_filter_gamma",
            "pid_controller_sampling_rate_hz",
            "mpc_controller_sampling_rate_hz",
            "topology_prox_weight",
            "topology_dist_weight",
            "topology_balance_gain",
            "topology_cross_coupling",
        ):
            if key in base:
                setattr(state, key, float(base.get(key, getattr(state, key, 0.0))))
        if "mpc_horizon" in base:
            state.mpc_horizon = int(
                base.get("mpc_horizon", ui_defaults.DEFAULT_MPC_HORIZON)
            )
        state.controller_input_filter_enabled = bool(
            base.get(
                "controller_input_filter_enabled",
                ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_ENABLED,
            )
        )
        state.controller_input_filter_method = str(
            ui_defaults.canonical_input_filter_method(
                base.get(
                    "controller_input_filter_method",
                    getattr(
                        ui_defaults,
                        "DEFAULT_CONTROLLER_INPUT_FILTER_METHOD",
                        "lpf",
                    ),
                )
            )
        )
        state.pid_controller_input_filter_method = str(
            ui_defaults.canonical_input_filter_method(
                base.get(
                    "pid_controller_input_filter_method",
                    getattr(
                        ui_defaults,
                        "DEFAULT_PID_CONTROLLER_INPUT_FILTER_METHOD",
                        "lpf",
                    ),
                )
            )
        )
        state.mpc_controller_input_filter_method = str(
            ui_defaults.canonical_input_filter_method(
                base.get(
                    "mpc_controller_input_filter_method",
                    getattr(
                        ui_defaults,
                        "DEFAULT_MPC_CONTROLLER_INPUT_FILTER_METHOD",
                        "abg",
                    ),
                )
            )
        )
        state.optimization_speed_scale = float(
            np.clip(
                float(
                    cfg.get(
                        "optimization_runtime_speed_scale",
                        getattr(
                            ui_defaults,
                            "DEFAULT_OPTIMIZATION_RUNTIME_SPEED_SCALE",
                            1.0,
                        ),
                    )
                ),
                float(
                    getattr(
                        ui_defaults, "OPTIMIZATION_RUNTIME_SPEED_SCALE_MIN", 0.25
                    )
                ),
                float(
                    getattr(
                        ui_defaults, "OPTIMIZATION_RUNTIME_SPEED_SCALE_MAX", 22.0
                    )
                ),
            )
        )
        # Workers run at maximum speed — pacing is skipped for headless
        # processes (see PhysicsThread._apply_optimization_runtime_pacing).
        state.optimization_running = True
        state.optimization_stop_requested = False
        state.mode = "run"
        state.reset_flag = True

    physics = PhysicsThread(state)
    physics.start()
    if not _parallel_batch_worker_wait_for_reset(state):
        raise RuntimeError("Parallel worker runtime reset timed out.")

    session = _ParallelBatchWorkerSession(state, cfg, stop_event=stop_event)
    _PARALLEL_BATCH_WORKER_CONTEXT = {
        "state": state,
        "physics": physics,
        "session": session,
        "stop_event": stop_event,
        "baseline_sensor_overrides": {
            str(k): dict(v)
            for k, v in dict(
                base.get("sensor_model_overrides", {}) or {}
            ).items()
            if isinstance(k, str) and isinstance(v, dict)
        },
    }

    atexit.register(_parallel_batch_worker_shutdown)


def _parallel_batch_worker_evaluate(task_payload: dict) -> dict:
    """Evaluate a single candidate in the worker-local runtime.

    Args:
        task_payload: Dictionary with ``candidate`` and ``scenario_pool`` keys.

    Returns:
        Result dictionary with ``candidate``, ``fitness``, and ``metrics``.
    """
    global _PARALLEL_BATCH_WORKER_CONTEXT
    if _PARALLEL_BATCH_WORKER_CONTEXT is None:
        raise RuntimeError("Parallel batch worker was not initialized.")

    payload = dict(task_payload or {})
    candidate = dict(payload.get("candidate", {}) or {})

    # Early exit when coordinator signals stop via cross-process Event.
    stop_event = _PARALLEL_BATCH_WORKER_CONTEXT.get("stop_event")
    if stop_event is not None and stop_event.is_set():
        return {
            "candidate": candidate,
            "fitness": float("-inf"),
            "metrics": {"worker_skipped": "stop_requested"},
        }

    # Health check with auto-recovery: restart PhysicsThread if it died.
    physics = _PARALLEL_BATCH_WORKER_CONTEXT.get("physics")
    if physics is not None and not physics.is_alive():
        state = _PARALLEL_BATCH_WORKER_CONTEXT.get("state")
        try:
            from robot_grasp.ui.runtime.physics import (
                PhysicsThread as _RecoveryPhysicsThread,
            )

            with state.lock:
                state.mode = "run"
                state.reset_flag = True
            new_physics = _RecoveryPhysicsThread(state)
            new_physics.start()
            if not _parallel_batch_worker_wait_for_reset(state):
                raise RuntimeError("Recovery reset timed out.")
            _PARALLEL_BATCH_WORKER_CONTEXT["physics"] = new_physics
            log_event(
                "optimization.worker_physics_recovered", severity="warning"
            )
        except Exception as exc:  # safety-net: any recovery failure is fatal — wrap and re-raise
            raise RuntimeError(
                f"Worker PhysicsThread died and recovery failed: {exc}"
            ) from exc

    scenario_pool = [
        str(v) for v in list(payload.get("scenario_pool", []) or []) if str(v)
    ]

    session = _PARALLEL_BATCH_WORKER_CONTEXT.get("session")
    baseline_sensor_overrides = (
        _PARALLEL_BATCH_WORKER_CONTEXT.get("baseline_sensor_overrides") or {}
    )
    fitness, metrics = session._evaluate_candidate(
        candidate,
        baseline_sensor_overrides,
        scenario_pool=scenario_pool,
        rng=None,
    )

    row_candidate = dict(candidate)
    eval_scenario = str((metrics or {}).get("eval_scenario_id", "") or "")
    if eval_scenario:
        row_candidate["scenario_id"] = eval_scenario

    return {
        "candidate": row_candidate,
        "fitness": float(fitness),
        "metrics": metrics or {},
    }
