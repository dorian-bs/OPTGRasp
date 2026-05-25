"""Headless optimization runner with dependency-injected runtime.

Role in runtime architecture:
    Orchestrates headless optimization batch runs.  Accepts runtime
    factories (state, physics, session) as required keyword arguments
    so the optimization package carries no direct UI dependency.
Key collaborators:
    - ``robot_grasp.config.paths.ASSETS_DIR``
    - ``robot_grasp.config.runtime_logging.log_event``
    - ``robot_grasp.robotics.robots.profiles.default_scenario_for_xml``
    - ``robot_grasp.robotics.control.inference.actuator_limits.infer_lift_target_bounds``
    - ``robot_grasp.optimization.core.defaults``
Invariants and safety constraints:
    - No imports from ``robot_grasp.ui`` are allowed in this module.
    - Keep behavior deterministic for fixed inputs and fixed scenario state.
"""

from __future__ import annotations

import inspect
import json
import logging
import time
from pathlib import Path
from typing import Any

from robot_grasp.config.paths import ASSETS_DIR
from robot_grasp.config.runtime_logging import log_event
from robot_grasp.optimization.core import defaults as opt_defaults
from robot_grasp.optimization.fitness_grid import (
    build_fitness_grid,
    fitness_grid_result_name,
    fitness_grid_status_label,
)
from robot_grasp.robotics.control.inference.actuator_limits import infer_lift_target_bounds
from robot_grasp.robotics.robots.profiles import default_scenario_for_xml


logger = logging.getLogger(__name__)


def discover_optimizable_xmls() -> list[str]:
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


def _sanitize_result_suffix(xml_rel_path: str) -> str:
    safe = str(xml_rel_path).replace("/", "_").replace(".xml", "")
    return safe.replace(" ", "_")


def _config_float(config: dict[str, Any], key: str, fallback: float) -> float:
    """Read one finite float-like value from headless config."""

    try:
        return float(config.get(key, fallback))
    except (TypeError, ValueError):
        return float(fallback)


def _config_int(config: dict[str, Any], key: str, fallback: int) -> int:
    """Read one integer-like value from headless config."""

    try:
        return int(config.get(key, fallback))
    except (TypeError, ValueError):
        return int(fallback)


def _config_bool(config: dict[str, Any], key: str, fallback: bool) -> bool:
    """Read one boolean-like value from headless config."""

    raw_value = config.get(key, fallback)
    if isinstance(raw_value, str):
        return raw_value.strip().lower() not in {"0", "false", "no", "off", ""}
    return bool(raw_value)


def _dict_of_dicts(raw_value: Any) -> dict[str, dict[str, Any]]:
    """Return a sanitized string-keyed dict of dict values."""

    return {
        str(k): dict(v)
        for k, v in dict(raw_value or {}).items()
        if isinstance(k, str) and isinstance(v, dict)
    }


def _headless_result_base_name(config: dict[str, Any], result_prefix: str) -> str:
    """Return the UI-compatible result base name for a headless run."""

    explicit_prefix = str(result_prefix or "").strip()
    if explicit_prefix:
        return explicit_prefix
    return str(config.get("optimization_result_name", "") or "").strip()


def _apply_runtime_config_to_state(
    state: Any,
    config: dict[str, Any],
    xml_rel_path: str,
    *,
    request_reset: bool,
) -> None:
    """Apply UI-exported runtime baseline fields to the headless state."""

    scenario_fallback = default_scenario_for_xml(xml_rel_path)
    state.xml_file = str(xml_rel_path)
    state.set_last_used_xml(state.xml_file)
    state.lift_target_min, state.lift_target_max = infer_lift_target_bounds(state.xml_file)

    with state.lock:
        state.sensor_model_overrides = _dict_of_dicts(config.get("sensor_model_overrides", getattr(state, "sensor_model_overrides", {})))
        state.scenario_id = str(config.get("scenario_id", scenario_fallback) or scenario_fallback)
        state.scenario_runtime_tuning = _dict_of_dicts(config.get("scenario_runtime_tuning", getattr(state, "scenario_runtime_tuning", {})))
        state.scenario_end_time_s = _config_float(
            config,
            "scenario_end_time_s",
            float(getattr(state, "scenario_end_time_s", getattr(opt_defaults, "DEFAULT_SCENARIO_END_TIME_S", 8.0))),
        )
        state.grasped_object_material_preset = str(
            opt_defaults.canonical_object_material_preset(
                config.get(
                    "grasped_object_material_preset",
                    getattr(state, "grasped_object_material_preset", opt_defaults.DEFAULT_OBJECT_MATERIAL_PRESET),
                )
            )
        )
        state.grasped_object_material_override_params = dict(
            config.get(
                "grasped_object_material_override_params",
                getattr(state, "grasped_object_material_override_params", {}) or {},
            )
            or {}
        )
        for key in (
            "grasped_object_shape",
            "grasped_object_size_preset",
            "grasped_object_mesh",
        ):
            if key in config:
                setattr(state, key, str(config.get(key, getattr(state, key, "")) or ""))
        if "grasped_object_mass_kg" in config:
            state.grasped_object_mass_kg = _config_float(
                config,
                "grasped_object_mass_kg",
                float(getattr(state, "grasped_object_mass_kg", 0.01)),
            )

        state.target_force = _config_float(config, "target_force", float(getattr(state, "target_force", 0.0)))
        state.position_target = _config_float(config, "position_target", 0.0)
        state.lift_target = _config_float(config, "lift_target", 0.0)
        state.controller_type = str(config.get("controller_type", getattr(state, "controller_type", opt_defaults.DEFAULT_CONTROLLER_TYPE)) or opt_defaults.DEFAULT_CONTROLLER_TYPE)

        float_fields = {
            "pid_kp": opt_defaults.DEFAULT_PID_KP,
            "pid_ki": opt_defaults.DEFAULT_PID_KI,
            "pid_kd": opt_defaults.DEFAULT_PID_KD,
            "mpc_q": opt_defaults.DEFAULT_MPC_Q,
            "mpc_r": opt_defaults.DEFAULT_MPC_R,
            "mpc_lf": opt_defaults.DEFAULT_MPC_LF,
            "mpc_ld": opt_defaults.DEFAULT_MPC_LD,
            "out_limit": opt_defaults.DEFAULT_OUT_LIMIT,
            "max_vel": opt_defaults.DEFAULT_MAX_VEL,
            "pre_contact_velocity_scale": opt_defaults.DEFAULT_PRE_CONTACT_VELOCITY_SCALE,
            "controller_sampling_rate_hz": opt_defaults.DEFAULT_CONTROLLER_SAMPLING_RATE_HZ,
            "controller_input_filter_alpha": opt_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_ALPHA,
            "controller_input_filter_beta": opt_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_BETA,
            "controller_input_filter_gamma": opt_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_GAMMA,
            "pid_controller_input_filter_alpha": opt_defaults.DEFAULT_PID_CONTROLLER_INPUT_FILTER_ALPHA,
            "mpc_controller_input_filter_alpha": opt_defaults.DEFAULT_MPC_CONTROLLER_INPUT_FILTER_ALPHA,
            "pid_controller_input_filter_beta": opt_defaults.DEFAULT_PID_CONTROLLER_INPUT_FILTER_BETA,
            "mpc_controller_input_filter_beta": opt_defaults.DEFAULT_MPC_CONTROLLER_INPUT_FILTER_BETA,
            "pid_controller_input_filter_gamma": opt_defaults.DEFAULT_PID_CONTROLLER_INPUT_FILTER_GAMMA,
            "mpc_controller_input_filter_gamma": opt_defaults.DEFAULT_MPC_CONTROLLER_INPUT_FILTER_GAMMA,
            "pid_controller_sampling_rate_hz": opt_defaults.DEFAULT_PID_CONTROLLER_SAMPLING_RATE_HZ,
            "mpc_controller_sampling_rate_hz": opt_defaults.DEFAULT_MPC_CONTROLLER_SAMPLING_RATE_HZ,
            "topology_prox_weight": opt_defaults.DEFAULT_TOPOLOGY_PROX_WEIGHT,
            "topology_dist_weight": opt_defaults.DEFAULT_TOPOLOGY_DIST_WEIGHT,
            "topology_balance_gain": opt_defaults.DEFAULT_TOPOLOGY_BALANCE_GAIN,
            "topology_cross_coupling": opt_defaults.DEFAULT_TOPOLOGY_CROSS_COUPLING,
        }
        for key, fallback in float_fields.items():
            setattr(state, key, _config_float(config, key, float(getattr(state, key, fallback))))

        state.mpc_horizon = _config_int(config, "mpc_horizon", int(getattr(state, "mpc_horizon", opt_defaults.DEFAULT_MPC_HORIZON)))
        state.controller_input_filter_enabled = _config_bool(
            config,
            "controller_input_filter_enabled",
            bool(getattr(state, "controller_input_filter_enabled", opt_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_ENABLED)),
        )
        state.controller_input_filter_method = opt_defaults.canonical_input_filter_method(
            config.get("controller_input_filter_method", getattr(state, "controller_input_filter_method", opt_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_METHOD))
        )
        state.pid_controller_input_filter_method = opt_defaults.canonical_input_filter_method(
            config.get("pid_controller_input_filter_method", getattr(state, "pid_controller_input_filter_method", opt_defaults.DEFAULT_PID_CONTROLLER_INPUT_FILTER_METHOD))
        )
        state.mpc_controller_input_filter_method = opt_defaults.canonical_input_filter_method(
            config.get("mpc_controller_input_filter_method", getattr(state, "mpc_controller_input_filter_method", opt_defaults.DEFAULT_MPC_CONTROLLER_INPUT_FILTER_METHOD))
        )
        state.sensor_model_strict_mode = _config_bool(config, "sensor_model_strict_mode", True)
        state.optimization_saved_result_name = ""
        if request_reset:
            state.reset_flag = True


def _wait_for_reset_cycle(state: Any, timeout_s: float = 12.0) -> bool:
    deadline = time.time() + float(timeout_s)
    while time.time() < deadline:
        with state.lock:
            if not bool(getattr(state, "reset_flag", False)):
                return True
        time.sleep(0.05)
    return False


def _write_progress_file(progress_path: Path | None, payload: dict[str, Any]) -> None:
    if progress_path is None:
        return
    try:
        tmp_path = progress_path.with_suffix(progress_path.suffix + ".tmp")
        with tmp_path.open("w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2)
        tmp_path.replace(progress_path)
    except (OSError, TypeError, ValueError):
        log_event(logger, logging.WARNING, "progress_file_write_failed",
                  "Failed to write optimization progress file", path=str(progress_path))


def _require_headless_strict_sensor_mode(config: dict[str, Any]) -> None:
    """Reject headless optimization configs that permit sensor-model fallbacks."""

    raw_mode = config.get("optimization_sensor_model_strict_mode", True)
    if isinstance(raw_mode, str):
        strict_mode = raw_mode.strip().lower() not in {"0", "false", "no", "off", ""}
    else:
        strict_mode = bool(raw_mode)
    if strict_mode:
        return
    log_event(
        logger,
        logging.ERROR,
        "headless_strict_sensor_mode_required",
        "Headless optimization requires strict sensor model checks",
    )
    raise ValueError(
        "Headless optimization requires optimization_sensor_model_strict_mode=true "
        "so missing calibration artifacts cannot silently fall back."
    )


def _snapshot_evolution_data(state: Any) -> dict[str, Any]:
    """Read evolution tracking data from state under lock and return serializable dicts."""
    with state.lock:
        x_hist_raw = getattr(state, "optimization_individual_index_history", None)
        x_hist = [float(v) for v in list(x_hist_raw)] if x_hist_raw is not None else []

        numeric_raw = dict(getattr(state, "optimization_evolved_numeric_history", {}) or {})
        numeric = {
            str(k): [float(v) for v in list(vals or [])]
            for k, vals in numeric_raw.items()
        }

        categorical_raw = dict(getattr(state, "optimization_evolved_categorical_fraction_history", {}) or {})
        categorical: dict[str, dict[str, list[float]]] = {}
        for param, cat_map in categorical_raw.items():
            categorical[str(param)] = {
                str(cat): [float(v) for v in list(fracs or [])]
                for cat, fracs in dict(cat_map or {}).items()
            }

        categorical_choices_raw = dict(getattr(state, "optimization_evolved_categorical_raw_history", {}) or {})
        categorical_choices = {
            str(param): [str(v) for v in list(values or [])]
            for param, values in categorical_choices_raw.items()
        }

        per_family_raw = dict(getattr(state, "optimization_per_family_best_history", {}) or {})
        per_family_best_history = {
            str(family): [float(v) for v in list(values or [])]
            for family, values in per_family_raw.items()
        }

        per_family_stats_raw = dict(getattr(state, "optimization_per_family_stats", {}) or {})
        per_family_stats: dict[str, dict[str, Any]] = {}
        for family, stats in per_family_stats_raw.items():
            if not isinstance(stats, dict):
                continue
            per_family_stats[str(family)] = {
                "best_fitness": float(stats.get("best_fitness", float("-inf"))),
                "generation": int(stats.get("generation", 0) or 0),
                "evaluated": int(stats.get("evaluated", 0) or 0),
                "solution_cost_usd": float(stats.get("solution_cost_usd", float("nan"))),
                "sigma": float(stats.get("sigma", float("nan"))),
            }

    return {
        "individual_index_history": x_hist,
        "evolved_numeric_history": numeric,
        "evolved_categorical_fraction_history": categorical,
        "evolved_categorical_raw_history": categorical_choices,
        "per_family_best_history": per_family_best_history,
        "per_family_stats": per_family_stats,
    }


def build_headless_session(state: Any, config: dict[str, Any], *, session_class: type | None = None) -> Any:
    """Construct a headless optimization session using the given *session_class*.

    If *session_class* is ``None`` a late import is used to resolve the
    UI-based session class.  Callers outside the optimization package
    should always pass *session_class* explicitly.
    """

    if session_class is None:
        # Late import — only triggered when callers omit session_class.
        # ``UIControlsMixin`` is required because the optimization mixin calls
        # pure helpers (sensor name normalisation, tip-material defaults, etc.)
        # that currently live on ``UIControlsMixin``. A future refactor should
        # extract those into a shared utility module so this harness can drop
        # the dashboard dependency.
        import robot_grasp.ui.dashboard.interaction.controls as _ui_controls
        import robot_grasp.ui.dashboard.analysis.optimization as _ui_optimization
        UIControlsMixin = _ui_controls.UIControlsMixin
        UIOptimizationMixin = _ui_optimization.UIOptimizationMixin

        class _LazyHeadlessSession(UIOptimizationMixin, UIControlsMixin):
            """Minimal non-DPG harness created via late import."""

            def __init__(self, _state, _config):
                self.state = _state
                self.available_xmls = []
                self.optimization_sensor_group_checkbox_tags = {}
                self.optimization_sensor_family_checkbox_tags = {}
                self.optimization_scenario_checkbox_tags = {}
                _apply_config(self, _config)

        session_class = _LazyHeadlessSession

    return session_class(state, config)


def _apply_config(session: Any, config: dict[str, Any]) -> None:
    """Apply optimization config dict to a session object."""

    defaults = dict(opt_defaults.optimization_preferences_defaults())
    defaults["optimization_controller_genes_text"] = ""

    def _cast_like(default_value: Any, raw_value: Any) -> Any:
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

    for field_name, default_value in defaults.items():
        raw_value = config.get(field_name, default_value)
        setattr(session, field_name, _cast_like(default_value, raw_value))

    session.optimization_selected_saved_result = ""
    session.optimization_selected_best_candidate = ""
    session.optimization_best_candidate_map = {}
    session.optimization_worker_thread = None


def _run_headless_session_worker(
    session: Any,
    *,
    progress_callback: Any,
    raise_on_failure: bool,
    result_name: str,
    apply_best_on_finish: bool,
    grid_metadata: dict[str, Any],
) -> None:
    """Run a headless session with optional newer worker keyword arguments."""

    worker = getattr(session, "_run_optimization_worker")
    kwargs: dict[str, Any] = {
        "progress_callback": progress_callback,
        "raise_on_failure": bool(raise_on_failure),
    }
    try:
        parameters = inspect.signature(worker).parameters
    except (TypeError, ValueError):
        parameters = {}
    if "result_name_override" in parameters:
        kwargs["result_name_override"] = str(result_name)
    if "apply_best_on_finish" in parameters:
        kwargs["apply_best_on_finish"] = bool(apply_best_on_finish)
    if "grid_metadata" in parameters:
        kwargs["grid_metadata"] = dict(grid_metadata)
    worker(**kwargs)


def _write_grid_progress(
    state: Any,
    session: Any,
    progress_path: Path | None,
    xml_rel_path: str,
    xml_index: int,
    xml_total: int,
    grid_index: int,
    grid_total: int,
    grid_enabled: bool,
    grid_entry: dict[str, float],
    status_prefix: str,
    grid_label: str,
    done: bool,
) -> None:
    """Write one headless progress snapshot for a grid or single run."""

    with state.lock:
        duration_hist = [float(v) for v in list(getattr(state, "optimization_generation_duration_history", []))]
        mean_hist = [float(v) for v in list(getattr(state, "optimization_generation_history", []))]
        best_hist = [float(v) for v in list(getattr(state, "optimization_best_history", []))]
        best_fit = float(getattr(state, "optimization_best_fitness", float("-inf")))
        status = str(getattr(state, "optimization_status", "") or "")
        generation = int(getattr(state, "optimization_generation", 0) or 0)
        generations = int(
            getattr(state, "optimization_total_generations", session.optimization_generations)
            or session.optimization_generations
        )

    status_text = str(status or "")
    if grid_enabled:
        status_text = f"{status_prefix}{status_text} | {grid_label}".strip()

    _write_progress_file(
        progress_path,
        {
            "xml": str(xml_rel_path),
            "xml_index": int(xml_index),
            "xml_total": int(xml_total),
            "grid_index": int(grid_index),
            "grid_total": int(grid_total),
            "fitness_grid_enabled": bool(grid_enabled),
            "fitness_grid_weights": dict(grid_entry),
            "generation": int(generation),
            "generations": int(generations),
            "best_fitness": float(best_fit),
            "generation_duration_history": duration_hist,
            "generation_mean_history": mean_hist,
            "generation_best_history": best_hist,
            "status": status_text,
            "done": bool(done),
            **_snapshot_evolution_data(state),
        },
    )


def run_headless_optimization_batch(
    config: dict[str, Any],
    xml_list: list[str] | None,
    *,
    result_prefix: str = "",
    progress_file: str = "",
    state_factory: Any = None,
    physics_factory: Any = None,
    session_factory: Any = None,
) -> list[dict[str, Any]]:
    """Run optimization batch with one physics thread and no renderer.

    *state_factory*, *physics_factory*, and *session_factory* are
    optional callables for dependency injection.  When omitted, the
    function falls back to late imports from ``robot_grasp.ui.runtime``.
    Callers inside the optimization package should always provide all
    three factories; run/ entrypoints may rely on the late-import
    fallback.
    """

    xmls = [str(x) for x in list(xml_list or []) if str(x).strip()]
    if not xmls:
        raise ValueError("No XML files selected for headless optimization.")

    progress_path = None
    if str(progress_file or "").strip():
        progress_path = Path(str(progress_file)).resolve()

    _require_headless_strict_sensor_mode(config)

    # ── Resolve factories ─────────────────────────────────────────────────
    if state_factory is None:
        import robot_grasp.ui.runtime.shared as _ui_shared
        state_factory = _ui_shared.SharedState
    if physics_factory is None:
        import robot_grasp.ui.runtime.physics as _ui_physics
        physics_factory = _ui_physics.PhysicsThread

    state = state_factory()
    try:
        startup_profile = str(config.get("active_profile", "") or "")
        if startup_profile:
            state.load_controller(startup_profile)
    except (OSError, ValueError, KeyError):
        log_event(logger, logging.WARNING, "headless_startup_profile_load_failed",
                  "Failed to load startup profile for headless optimization, using defaults")

    state.load_sensor_preferences()
    state.headless_no_render = True
    state.sensor_model_strict_mode = True
    _apply_runtime_config_to_state(state, config, xmls[0], request_reset=False)

    physics = physics_factory(state)
    physics.start()

    if session_factory is not None:
        session = session_factory(state, config)
    else:
        session = build_headless_session(state, config)

    grid_enabled = bool(config.get("optimization_fitness_grid_enabled", False))
    grid_entries = build_fitness_grid(config) if grid_enabled else [{}]
    if not grid_entries:
        grid_entries = [{}]

    results = []
    grid_best_candidates: list[dict[str, Any]] = []

    for xml_index, xml_rel_path in enumerate(xmls):
        _apply_runtime_config_to_state(state, config, xml_rel_path, request_reset=True)
        if not _wait_for_reset_cycle(state):
            raise RuntimeError(
                f"Runtime reset timed out for xml '{xml_rel_path}'. Strict sensor model checks may have rejected the active sensor configuration."
            )

        for grid_index, grid_entry in enumerate(grid_entries, start=1):
            for field_name, value in dict(grid_entry).items():
                setattr(session, str(field_name), float(value))

            base_result_name = _headless_result_base_name(config, result_prefix)
            if grid_enabled:
                session.optimization_result_name = fitness_grid_result_name(base_result_name, grid_entry)
                grid_label = fitness_grid_status_label(grid_entry)
            else:
                session.optimization_result_name = base_result_name
                grid_label = ""

            status_prefix = f"grid {grid_index}/{len(grid_entries)} | " if grid_enabled else ""

            _write_progress_file(
                progress_path,
                {
                    "xml": str(xml_rel_path),
                    "xml_index": int(xml_index),
                    "xml_total": int(len(xmls)),
                    "grid_index": int(grid_index),
                    "grid_total": int(len(grid_entries)),
                    "fitness_grid_enabled": bool(grid_enabled),
                    "fitness_grid_weights": dict(grid_entry),
                    "generation": 0,
                    "generations": int(session.optimization_generations),
                    "best_fitness": float("-inf"),
                    "generation_duration_history": [],
                    "generation_mean_history": [],
                    "generation_best_history": [],
                    "individual_index_history": [],
                    "evolved_numeric_history": {},
                    "evolved_categorical_fraction_history": {},
                    "evolved_categorical_raw_history": {},
                    "per_family_best_history": {},
                    "per_family_stats": {},
                    "status": f"{status_prefix}running {xml_rel_path} generation 0/{int(session.optimization_generations)} {grid_label}".strip(),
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
                grid_index=int(grid_index),
                grid_total=int(len(grid_entries)),
            )

            def _on_generation_progress(_payload: dict[str, Any]) -> None:
                _write_grid_progress(
                    state,
                    session,
                    progress_path,
                    xml_rel_path,
                    xml_index,
                    len(xmls),
                    grid_index,
                    len(grid_entries),
                    grid_enabled,
                    grid_entry,
                    status_prefix,
                    grid_label,
                    bool(_payload.get("done", False)),
                )

            _run_headless_session_worker(
                session,
                progress_callback=_on_generation_progress,
                raise_on_failure=True,
                result_name=str(session.optimization_result_name),
                apply_best_on_finish=False,
                grid_metadata={
                    "enabled": bool(grid_enabled),
                    "run_index": int(grid_index),
                    "run_total": int(len(grid_entries)),
                    "result_folder": str(base_result_name or "fitness_grid"),
                    "fitness_weights": dict(grid_entry),
                    "status_label": str(grid_label),
                },
            )

            with state.lock:
                result_entry = {
                    "xml": str(xml_rel_path),
                    "result_file": str(getattr(state, "optimization_saved_result_name", "") or ""),
                    "best_fitness": float(getattr(state, "optimization_best_fitness", float("-inf"))),
                    "status": str(getattr(state, "optimization_status", "") or ""),
                    "grid_index": int(grid_index),
                    "grid_total": int(len(grid_entries)),
                    "fitness_grid_weights": dict(grid_entry),
                }
                best_candidates_raw = list(getattr(state, "optimization_best_candidates", []))
                results.append(dict(result_entry))

            best_candidates_serialized = []
            for row in best_candidates_raw:
                if not isinstance(row, dict):
                    continue
                best_candidates_serialized.append({
                    "candidate": dict(row.get("candidate", {}) or {}),
                    "fitness": float(row.get("fitness", float("-inf"))),
                    "metrics": dict(row.get("metrics", {}) or {}),
                    "generation": int(row.get("generation", 0) or 0),
                })
            if grid_enabled:
                for row in best_candidates_serialized:
                    copied = dict(row)
                    copied["xml"] = str(result_entry["xml"])
                    copied["result_file"] = str(result_entry["result_file"])
                    copied["fitness_grid_weights"] = dict(grid_entry)
                    copied["grid_index"] = int(grid_index)
                    copied["grid_total"] = int(len(grid_entries))
                    grid_best_candidates.append(copied)

            with state.lock:
                final_generation_duration_history = [
                    float(v) for v in list(getattr(state, "optimization_generation_duration_history", []))
                ]
                final_generation_mean_history = [float(v) for v in list(getattr(state, "optimization_generation_history", []))]
                final_generation_best_history = [float(v) for v in list(getattr(state, "optimization_best_history", []))]

            _write_progress_file(
                progress_path,
                {
                    "xml": str(xml_rel_path),
                    "xml_index": int(xml_index),
                    "xml_total": int(len(xmls)),
                    "grid_index": int(grid_index),
                    "grid_total": int(len(grid_entries)),
                    "fitness_grid_enabled": bool(grid_enabled),
                    "fitness_grid_weights": dict(grid_entry),
                    "generation": int(session.optimization_generations),
                    "generations": int(session.optimization_generations),
                    "best_fitness": float(result_entry["best_fitness"]),
                    "generation_duration_history": final_generation_duration_history,
                    "generation_mean_history": final_generation_mean_history,
                    "generation_best_history": final_generation_best_history,
                    "status": str(result_entry["status"]),
                    "done": True,
                    "result_file": str(result_entry["result_file"]),
                    "best_candidates": best_candidates_serialized,
                    **_snapshot_evolution_data(state),
                },
            )

    if grid_enabled and grid_best_candidates:
        grid_best_candidates.sort(key=lambda row: float(row.get("fitness", float("-inf"))), reverse=True)
        top_candidates = grid_best_candidates[: int(getattr(opt_defaults, "OPTIMIZATION_RESULT_TOP_K", 10))]
        top = dict(top_candidates[0])
        _write_progress_file(
            progress_path,
            {
                "xml": str(top.get("xml", "")),
                "xml_index": 0,
                "xml_total": int(len(xmls)),
                "grid_index": int(top.get("grid_index", 0) or 0),
                "grid_total": int(len(grid_entries)),
                "fitness_grid_enabled": True,
                "fitness_grid_weights": dict(top.get("fitness_grid_weights", {}) or {}),
                "generation": int(session.optimization_generations),
                "generations": int(session.optimization_generations),
                "best_fitness": float(top.get("fitness", float("-inf"))),
                "generation_duration_history": [],
                "generation_mean_history": [],
                "generation_best_history": [],
                "status": f"grid finished {int(len(results))}/{int(len(xmls) * len(grid_entries))} | best={float(top.get('fitness', float('-inf'))):.4f}",
                "done": True,
                "result_file": str(top.get("result_file", "")),
                "best_candidates": top_candidates,
                "per_family_best_history": {},
                "per_family_stats": {},
            },
        )

    return results
