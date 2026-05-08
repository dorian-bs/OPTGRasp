"""Bootstrap the interactive UI and coordinate graceful shutdown.

Role in runtime architecture:
    Entry point that wires SharedState, PhysicsThread, and UIManager into a
    running session. On window close it orchestrates an orderly teardown:
    signal the physics thread, persist controller state, and log each step.
Key collaborators:
    - `robot_grasp.robotics.control.inference.actuator_limits.infer_lift_target_bounds`
    - `robot_grasp.ui.dashboard.UIManager`
    - `robot_grasp.ui.runtime.physics.PhysicsThread`
    - `robot_grasp.ui.runtime.shared.SharedState`
    - `robot_grasp.config.runtime_logging.log_event`
Invariants and safety constraints:
    - Keep behavior deterministic for fixed inputs and fixed scenario state.
    - Keep interfaces explicit and avoid hidden compatibility shims.
    - PhysicsThread is a daemon: if the graceful path fails, the process still exits.
"""


import logging

from robot_grasp.config.runtime_logging import log_event
from robot_grasp.robotics.control.inference.actuator_limits import infer_lift_target_bounds
from robot_grasp.ui.dashboard import UIManager
from robot_grasp.ui.runtime.physics import PhysicsThread
from robot_grasp.ui.runtime.shared import SharedState
import robot_grasp.ui.runtime.shared.defaults as ui_defaults

_logger = logging.getLogger(__name__)

_SHUTDOWN_JOIN_TIMEOUT_S = 2.0
_OPTIMIZATION_SHUTDOWN_TIMEOUT_S = 10.0


def _graceful_shutdown(
    physics_worker: PhysicsThread,
    state: SharedState,
    ui: UIManager | None = None,
) -> None:
    """Run the ordered shutdown sequence after the UI window closes.

    Each step is individually guarded so a failure in one does not prevent the
    remaining steps from executing.  The physics thread is a daemon, so if
    everything fails the process will still terminate.
    """
    log_event(_logger, logging.INFO, "shutdown_start", "UI closed, starting graceful shutdown")

    # 1. Signal any running optimization to stop so its worker pool is cleaned up.
    try:
        if ui is not None:
            stop_event = getattr(ui, "_optimization_stop_event", None)
            if stop_event is not None:
                stop_event.set()
            with state.lock:
                state.optimization_stop_requested = True
            worker_thread = getattr(ui, "optimization_worker_thread", None)
            if worker_thread is not None and worker_thread.is_alive():
                log_event(_logger, logging.INFO, "shutdown_optimization_join_start",
                          "Waiting for optimization worker thread to finish")
                worker_thread.join(timeout=_OPTIMIZATION_SHUTDOWN_TIMEOUT_S)
                if worker_thread.is_alive():
                    log_event(_logger, logging.WARNING, "shutdown_optimization_join_timeout",
                              "Optimization worker thread did not stop within timeout")
                else:
                    log_event(_logger, logging.INFO, "shutdown_optimization_joined",
                              "Optimization worker thread joined cleanly")
    except (RuntimeError, OSError):
        log_event(_logger, logging.WARNING, "shutdown_optimization_stop_failed",
                  "Failed to stop optimization worker")

    # 2. Signal the physics thread to stop.
    try:
        physics_worker.request_stop()
        log_event(_logger, logging.INFO, "shutdown_stop_requested", "Physics thread stop requested")
    except (RuntimeError, OSError):
        log_event(_logger, logging.WARNING, "shutdown_stop_request_failed",
                  "Failed to request physics thread stop")

    # 3. Wait for the physics thread to finish.
    try:
        physics_worker.join(timeout=_SHUTDOWN_JOIN_TIMEOUT_S)
        if physics_worker.is_alive():
            log_event(_logger, logging.WARNING, "shutdown_join_timeout",
                      "Physics thread did not stop within timeout, daemon will be killed on exit")
        else:
            log_event(_logger, logging.INFO, "shutdown_thread_joined",
                      "Physics thread joined cleanly")
    except (RuntimeError, OSError):
        log_event(_logger, logging.WARNING, "shutdown_join_failed",
                  "Exception while joining physics thread")

    # 4. Persist controller state.
    try:
        saved = state.save_controller()
        if saved:
            log_event(_logger, logging.INFO, "shutdown_state_saved",
                      "Controller state saved successfully")
        else:
            log_event(_logger, logging.WARNING, "shutdown_state_save_skipped",
                      "Controller state save returned False (possibly protected profile)")
    except (OSError, ValueError, KeyError):
        log_event(_logger, logging.WARNING, "shutdown_state_save_failed",
                  "Failed to save controller state on shutdown")

    log_event(_logger, logging.INFO, "shutdown_complete", "Graceful shutdown sequence finished")


def run_interactive_ui() -> None:
    """Bootstrap and run the interactive UI + physics runtime pair."""

    state = SharedState()

    try:
        startup_profile = SharedState.get_last_used_profile() or "default_config"
        state.load_controller(startup_profile)
    except (OSError, ValueError, KeyError):
        log_event(_logger, logging.WARNING, "startup_profile_load_failed",
                  "Failed to load startup profile, using defaults")

    # Re-apply UI-level preferences that should override profile defaults.
    state.load_plot_preferences()
    state.load_sensor_preferences()

    available_xmls = UIManager.discover_xmls()
    if not available_xmls:
        raise RuntimeError("No XML files found under the project assets directory")

    last_xml = SharedState.get_last_used_xml()
    if isinstance(last_xml, str) and last_xml in available_xmls:
        state.xml_file = last_xml
    else:
        state.xml_file = available_xmls[0]
        if isinstance(last_xml, str) and last_xml:
            log_event(
                _logger,
                logging.WARNING,
                "startup_last_xml_unavailable",
                "Last used XML was unavailable; falling back to first discovered XML",
                last_xml=last_xml,
                selected_xml=state.xml_file,
            )

    state.set_last_used_xml(state.xml_file)
    state.lift_target_min, state.lift_target_max = infer_lift_target_bounds(state.xml_file)
    state.scenario_id = "manual_hold"

    state.target_force = float(ui_defaults.DEFAULT_TARGET_FORCE)
    state.position_target = 0.0
    state.lift_target = 0.0

    physics_worker = PhysicsThread(state)
    physics_worker.start()

    ui = UIManager(state, available_xmls)
    ui.build()
    ui.run()

    # --- DearPyGui window closed; begin graceful shutdown ---
    _graceful_shutdown(physics_worker, state, ui)


__all__ = ["run_interactive_ui"]
