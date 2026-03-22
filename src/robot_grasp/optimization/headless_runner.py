import json
import time
from pathlib import Path

from robot_grasp.config.paths import ASSETS_DIR
from robot_grasp.config.scenarios import default_scenario_for_xml
from robot_grasp.robotics.control.inference.actuator_limits import infer_lift_target_bounds
from robot_grasp.ui.dashboard.mixins.controls import UIControlsMixin
from robot_grasp.ui.dashboard.mixins.optimization import UIOptimizationMixin
from robot_grasp.ui.runtime.physics import PhysicsThread
from robot_grasp.ui.runtime.shared import SharedState
import robot_grasp.ui.runtime.shared.defaults as ui_defaults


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

        # Optimization fields expected by UIOptimizationMixin.
        self.optimization_sensor_groups_text = str(config.get("optimization_sensor_groups_text", "") or "")
        self.optimization_link_selected_tips = bool(config.get("optimization_link_selected_tips", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_LINK_SELECTED_TIPS", True)))
        self.optimization_sensor_families_text = str(config.get("optimization_sensor_families_text", "ideal, N1") or "ideal, N1")
        self.optimization_scenarios_text = str(config.get("optimization_scenarios_text", "") or "")
        self.optimization_pop_size = int(config.get("optimization_pop_size", ui_defaults.DEFAULT_OPTIMIZATION_POPULATION_SIZE))
        self.optimization_generations = int(config.get("optimization_generations", ui_defaults.DEFAULT_OPTIMIZATION_GENERATIONS))
        self.optimization_eval_duration_s = float(config.get("optimization_eval_duration_s", ui_defaults.DEFAULT_OPTIMIZATION_EVAL_DURATION_S))
        self.optimization_mutation_std_ratio = float(config.get("optimization_mutation_std_ratio", ui_defaults.DEFAULT_OPTIMIZATION_MUTATION_STD_RATIO))
        self.optimization_elite_count = int(config.get("optimization_elite_count", ui_defaults.DEFAULT_OPTIMIZATION_ELITE_COUNT))
        self.optimization_young_min = float(config.get("optimization_young_min", ui_defaults.OPT_YOUNG_MIN))
        self.optimization_young_max = float(config.get("optimization_young_max", ui_defaults.OPT_YOUNG_MAX))
        self.optimization_damping_min = float(config.get("optimization_damping_min", ui_defaults.OPT_DAMPING_MIN))
        self.optimization_damping_max = float(config.get("optimization_damping_max", ui_defaults.OPT_DAMPING_MAX))
        self.optimization_poisson_min = float(config.get("optimization_poisson_min", ui_defaults.OPT_POISSON_MIN))
        self.optimization_poisson_max = float(config.get("optimization_poisson_max", ui_defaults.OPT_POISSON_MAX))
        self.optimization_coevolve_material = bool(config.get("optimization_coevolve_material", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_COEVOLVE_MATERIAL", True)))
        self.optimization_material_mode = str(config.get("optimization_material_mode", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_MATERIAL_MODE", "continuous")) or "continuous")
        self.optimization_material_presets_text = str(config.get("optimization_material_presets_text", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_MATERIAL_PRESETS", "balanced, force_tracking, human_touch")) or "")
        self.optimization_object_material_presets_text = str(
            config.get(
                "optimization_object_material_presets_text",
                ", ".join([str(v) for v in list(getattr(ui_defaults, "OBJECT_MATERIAL_PRESET_OPTIONS", ("balanced",)))]),
            )
            or ""
        )
        self.optimization_material_fixed_family = str(config.get("optimization_material_fixed_family", "balanced") or "balanced")
        self.optimization_material_fixed_young = float(config.get("optimization_material_fixed_young", ui_defaults.OPT_YOUNG_MIN))
        self.optimization_material_fixed_damping = float(config.get("optimization_material_fixed_damping", ui_defaults.OPT_DAMPING_MIN))
        self.optimization_material_fixed_poisson = float(config.get("optimization_material_fixed_poisson", ui_defaults.OPT_POISSON_MIN))

        self.optimization_coevolve_controller = bool(config.get("optimization_coevolve_controller", ui_defaults.DEFAULT_OPTIMIZATION_COEVOLVE_CONTROLLER))
        self.optimization_controller_genes_text = str(config.get("optimization_controller_genes_text", "") or "")
        self.optimization_use_current_values_for_fixed = bool(config.get("optimization_use_current_values_for_fixed", True))
        self.optimization_controller_types_text = str(config.get("optimization_controller_types_text", ui_defaults.DEFAULT_OPTIMIZATION_CONTROLLER_TYPES))

        self.optimization_pid_kp_min = float(config.get("optimization_pid_kp_min", ui_defaults.DEFAULT_OPTIMIZATION_PID_KP_MIN))
        self.optimization_pid_kp_max = float(config.get("optimization_pid_kp_max", ui_defaults.DEFAULT_OPTIMIZATION_PID_KP_MAX))
        self.optimization_pid_ki_min = float(config.get("optimization_pid_ki_min", ui_defaults.DEFAULT_OPTIMIZATION_PID_KI_MIN))
        self.optimization_pid_ki_max = float(config.get("optimization_pid_ki_max", ui_defaults.DEFAULT_OPTIMIZATION_PID_KI_MAX))
        self.optimization_pid_kd_min = float(config.get("optimization_pid_kd_min", ui_defaults.DEFAULT_OPTIMIZATION_PID_KD_MIN))
        self.optimization_pid_kd_max = float(config.get("optimization_pid_kd_max", ui_defaults.DEFAULT_OPTIMIZATION_PID_KD_MAX))
        self.optimization_mpc_q_min = float(config.get("optimization_mpc_q_min", ui_defaults.DEFAULT_OPTIMIZATION_MPC_Q_MIN))
        self.optimization_mpc_q_max = float(config.get("optimization_mpc_q_max", ui_defaults.DEFAULT_OPTIMIZATION_MPC_Q_MAX))
        self.optimization_mpc_r_min = float(config.get("optimization_mpc_r_min", ui_defaults.DEFAULT_OPTIMIZATION_MPC_R_MIN))
        self.optimization_mpc_r_max = float(config.get("optimization_mpc_r_max", ui_defaults.DEFAULT_OPTIMIZATION_MPC_R_MAX))
        self.optimization_mpc_lf_min = float(config.get("optimization_mpc_lf_min", ui_defaults.DEFAULT_OPTIMIZATION_MPC_LF_MIN))
        self.optimization_mpc_lf_max = float(config.get("optimization_mpc_lf_max", ui_defaults.DEFAULT_OPTIMIZATION_MPC_LF_MAX))
        self.optimization_mpc_ld_min = float(config.get("optimization_mpc_ld_min", ui_defaults.DEFAULT_OPTIMIZATION_MPC_LD_MIN))
        self.optimization_mpc_ld_max = float(config.get("optimization_mpc_ld_max", ui_defaults.DEFAULT_OPTIMIZATION_MPC_LD_MAX))
        self.optimization_mpc_horizon_min = int(config.get("optimization_mpc_horizon_min", ui_defaults.DEFAULT_OPTIMIZATION_MPC_HORIZON_MIN))
        self.optimization_mpc_horizon_max = int(config.get("optimization_mpc_horizon_max", ui_defaults.DEFAULT_OPTIMIZATION_MPC_HORIZON_MAX))
        self.optimization_ctrl_rate_min_hz = float(config.get("optimization_ctrl_rate_min_hz", ui_defaults.DEFAULT_OPTIMIZATION_CTRL_RATE_MIN_HZ))
        self.optimization_ctrl_rate_max_hz = float(config.get("optimization_ctrl_rate_max_hz", ui_defaults.DEFAULT_OPTIMIZATION_CTRL_RATE_MAX_HZ))
        self.optimization_input_alpha_min = float(config.get("optimization_input_alpha_min", ui_defaults.DEFAULT_OPTIMIZATION_INPUT_ALPHA_MIN))
        self.optimization_input_alpha_max = float(config.get("optimization_input_alpha_max", ui_defaults.DEFAULT_OPTIMIZATION_INPUT_ALPHA_MAX))

        self.optimization_result_name = str(config.get("optimization_result_name", "") or "")
        self.optimization_sensor_model_strict_mode = bool(config.get("optimization_sensor_model_strict_mode", True))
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

        print(f"[HeadlessOpt] running xml={xml_rel_path} result={session.optimization_result_name}")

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
