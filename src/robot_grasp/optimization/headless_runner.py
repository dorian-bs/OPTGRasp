"""Runtime module for robot_grasp.optimization.headless_runner.

Role in runtime architecture:
    Orchestrates optimization variables, scoring, and batch evaluation workflows.
Key collaborators:
    - `robot_grasp.config.paths.ASSETS_DIR`
    - `robot_grasp.config.runtime_logging.log_event`
    - `robot_grasp.config.scenarios.default_scenario_for_xml`
    - `robot_grasp.robotics.control.inference.actuator_limits.infer_lift_target_bounds`
Invariants and safety constraints:
    - Keep behavior deterministic for fixed inputs and fixed scenario state.
    - Keep interfaces explicit and avoid hidden compatibility shims.
"""

import json
import logging
import time
from pathlib import Path

from robot_grasp.config.paths import ASSETS_DIR
from robot_grasp.config.runtime_logging import log_event
from robot_grasp.robotics.robots.profiles import default_scenario_for_xml
from robot_grasp.robotics.control.inference.actuator_limits import infer_lift_target_bounds
from robot_grasp.ui.dashboard.interaction.controls import UIControlsMixin
from robot_grasp.ui.dashboard.analysis.optimization import UIOptimizationMixin
from robot_grasp.ui.runtime.physics import PhysicsThread
from robot_grasp.ui.runtime.shared import SharedState
import robot_grasp.ui.runtime.shared.defaults as ui_defaults


logger = logging.getLogger(__name__)


def discover_optimizable_xmls():
    """Discover XML assets that are valid optimization targets."""

    xmls = []
    for xml_path in ASSETS_DIR.rglob("*.xml"):
        rel_path = xml_path.relative_to(ASSETS_DIR).as_posix()
        if rel_path.startswith("mujoco_menagerie/") \
           or rel_path.startswith("pincer/more_finger") \
           or rel_path.startswith("pincer/unused") \
           or rel_path.startswith("robotiq_2f85") \
           or rel_path.startswith("validation"):
            continue
        xmls.append(rel_path)
    xmls.sort()
    return xmls


class HeadlessOptimizationSession(UIOptimizationMixin, UIControlsMixin):
    """Minimal non-DPG harness that reuses the UI optimization implementation."""

    def __init__(self, state, config):
        self.state = state
        self.available_xmls = []

        # Keep these maps present so inherited sync helpers are safe.
        self.optimization_sensor_group_checkbox_tags = {}
        self.optimization_sensor_family_checkbox_tags = {}
        self.optimization_scenario_checkbox_tags = {}

        opt_defaults = dict(ui_defaults.optimization_preferences_defaults())
        # Preserve previous headless defaults where they intentionally differed
        # from UI defaults.
        opt_defaults["optimization_controller_genes_text"] = ""

        def _cast_like(default_value, raw_value):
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

        self.optimization_selected_saved_result = ""
        self.optimization_selected_best_candidate = ""
        self.optimization_best_candidate_map = {}
        self.optimization_worker_thread = None


def _sanitize_result_suffix(xml_rel_path):
    safe = str(xml_rel_path).replace("/", "_").replace(".xml", "")
    return safe.replace(" ", "_")


def _wait_for_reset_cycle(state, timeout_s=12.0):
    deadline = time.time() + float(timeout_s)
    while time.time() < deadline:
        with state.lock:
            if not bool(getattr(state, "reset_flag", False)):
                return True
        time.sleep(0.05)
    return False


def _write_progress_file(progress_path, payload):
    if progress_path is None:
        return
    try:
        tmp_path = progress_path.with_suffix(progress_path.suffix + ".tmp")
        with tmp_path.open("w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2)
        tmp_path.replace(progress_path)
    except Exception:
        pass


def run_headless_optimization_batch(config, xml_list, *, result_prefix="", progress_file=""):
    """Run optimization batch with one physics thread and no renderer."""

    xmls = [str(x) for x in list(xml_list or []) if str(x).strip()]
    if not xmls:
        raise ValueError("No XML files selected for headless optimization.")

    progress_path = None
    if str(progress_file or "").strip():
        progress_path = Path(str(progress_file)).resolve()

    state = SharedState()
    try:
        startup_profile = str(config.get("active_profile", "") or "")
        if startup_profile:
            state.load_controller(startup_profile)
    except Exception:
        pass

    state.load_sensor_preferences()
    state.headless_no_render = True
    state.sensor_model_strict_mode = bool(config.get("optimization_sensor_model_strict_mode", True))
    state.xml_file = xmls[0]
    state.set_last_used_xml(state.xml_file)
    state.lift_target_min, state.lift_target_max = infer_lift_target_bounds(state.xml_file)
    state.scenario_id = default_scenario_for_xml(state.xml_file)
    state.target_force = float(config.get("target_force", 0.0) or 0.0)
    state.position_target = 0.0
    state.lift_target = 0.0

    physics = PhysicsThread(state)
    physics.start()

    session = HeadlessOptimizationSession(state, config)
    results = []

    for xml_rel_path in xmls:
        xml_index = int(len(results))
        with state.lock:
            state.xml_file = str(xml_rel_path)
            state.scenario_id = default_scenario_for_xml(xml_rel_path)
            state.reset_flag = True
        if not _wait_for_reset_cycle(state):
            raise RuntimeError(
                f"Runtime reset timed out for xml '{xml_rel_path}'. Strict sensor model checks may have rejected the active sensor configuration."
            )

        suffix = _sanitize_result_suffix(xml_rel_path)
        base_name = str(result_prefix or config.get("optimization_result_name", "") or "headless_opt")
        session.optimization_result_name = f"{base_name}_{suffix}"

        _write_progress_file(
            progress_path,
            {
                "xml": str(xml_rel_path),
                "xml_index": int(xml_index),
                "xml_total": int(len(xmls)),
                "generation": 0,
                "best_fitness": float("-inf"),
                "generation_mean_history": [],
                "generation_best_history": [],
                "status": f"running {xml_rel_path} generation 0/{int(session.optimization_generations)}",
                "done": False,
            },
        )

        log_event(
            logger,
            logging.INFO,
            "headless_optimization_xml_start",
            "Running headless optimization for XML",
            xml=str(xml_rel_path),
            result_name=str(session.optimization_result_name),
            xml_index=int(xml_index),
            xml_total=int(len(xmls)),
        )

        def _on_generation_progress(_payload):
            with state.lock:
                mean_hist = [float(v) for v in list(getattr(state, "optimization_generation_history", []))]
                best_hist = [float(v) for v in list(getattr(state, "optimization_best_history", []))]
                best_fit = float(getattr(state, "optimization_best_fitness", float("-inf")))
                status = str(getattr(state, "optimization_status", "") or "")
                generation = int(getattr(state, "optimization_generation", 0) or 0)

            _write_progress_file(
                progress_path,
                {
                    "xml": str(xml_rel_path),
                    "xml_index": int(xml_index),
                    "xml_total": int(len(xmls)),
                    "generation": int(generation),
                    "best_fitness": float(best_fit),
                    "generation_mean_history": mean_hist,
                    "generation_best_history": best_hist,
                    "status": str(status),
                    "done": bool(_payload.get("done", False)),
                },
            )

        session._run_optimization_worker(progress_callback=_on_generation_progress, raise_on_failure=True)

        with state.lock:
            result_entry = {
                "xml": str(xml_rel_path),
                "result_file": str(getattr(state, "optimization_saved_result_name", "") or ""),
                "best_fitness": float(getattr(state, "optimization_best_fitness", float("-inf"))),
                "status": str(getattr(state, "optimization_status", "") or ""),
            }
            results.append(
                dict(result_entry)
            )

        _write_progress_file(
            progress_path,
            {
                "xml": str(xml_rel_path),
                "xml_index": int(xml_index),
                "xml_total": int(len(xmls)),
                "generation": int(session.optimization_generations),
                "best_fitness": float(result_entry["best_fitness"]),
                "generation_mean_history": [float(v) for v in list(getattr(state, "optimization_generation_history", []))],
                "generation_best_history": [float(v) for v in list(getattr(state, "optimization_best_history", []))],
                "status": str(result_entry["status"]),
                "done": True,
            },
        )

    return results
