"""Runtime module for robot_grasp.ui.runtime.app.

Role in runtime architecture:
    Provides supporting runtime utilities for the OPT simulator codebase.
Key collaborators:
    - `robot_grasp.robotics.control.inference.actuator_limits.infer_lift_target_bounds`
    - `robot_grasp.ui.dashboard.UIManager`
    - `robot_grasp.ui.runtime.physics.PhysicsThread`
    - `robot_grasp.ui.runtime.shared.SharedState`
Invariants and safety constraints:
    - Keep behavior deterministic for fixed inputs and fixed scenario state.
    - Keep interfaces explicit and avoid hidden compatibility shims.
"""


from robot_grasp.robotics.control.inference.actuator_limits import infer_lift_target_bounds
from robot_grasp.ui.dashboard import UIManager
from robot_grasp.ui.runtime.physics import PhysicsThread
from robot_grasp.ui.runtime.shared import SharedState
import robot_grasp.ui.runtime.shared.defaults as ui_defaults


def run_interactive_ui() -> None:
    """Bootstrap and run the interactive UI + physics runtime pair."""

    state = SharedState()

    try:
        startup_profile = SharedState.get_last_used_profile() or "default_config"
        state.load_controller(startup_profile)
    except Exception:
        pass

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


__all__ = ["run_interactive_ui"]
