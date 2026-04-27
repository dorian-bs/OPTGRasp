"""Headless optimization subprocess management for the dashboard.

Role in runtime architecture:
    Launch, monitor, and terminate headless optimization subprocesses.
    Synchronize progress from headless JSON files into SharedState for
    dashboard display.
Key collaborators:
    - ``robot_grasp.ui.dashboard.analysis.optimization.UIOptimizationMixin``
    - ``robot_grasp.optimization.headless_runner``
    - ``robot_grasp.ui.runtime.shared.SharedState``
Invariants and safety constraints:
    - No DearPyGui imports or calls in this module.
    - Subprocess termination uses multi-stage SIGTERM/wait/SIGKILL.
    - Process group cleanup prevents orphan child processes on POSIX.
"""

from __future__ import annotations

import collections
import json
import logging
import os
import signal
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

from robot_grasp.config.runtime_logging import log_event
from robot_grasp.robotics.sensing import defaults as sensor_defaults
import robot_grasp.ui.runtime.shared.defaults as ui_defaults

logger = logging.getLogger(__name__)


class OptimizationHeadlessMixin:
    """Manage headless optimization subprocesses launched from the dashboard."""

    def _build_headless_optimization_payload(self):
        payload = {
            "optimization_sensor_groups_text": str(getattr(self, "optimization_sensor_groups_text", "") or ""),
            "optimization_link_selected_tips": bool(getattr(self, "optimization_link_selected_tips", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_LINK_SELECTED_TIPS", True))),
            "optimization_sensor_families_text": str(getattr(self, "optimization_sensor_families_text", "") or ""),
            "optimization_scenarios_text": str(getattr(self, "optimization_scenarios_text", "") or ""),
            "optimization_pop_size": int(getattr(self, "optimization_pop_size", ui_defaults.DEFAULT_OPTIMIZATION_POPULATION_SIZE)),
            "optimization_parallel_workers": int(getattr(self, "optimization_parallel_workers", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_PARALLEL_WORKERS", 1))),
            "optimization_generations": int(getattr(self, "optimization_generations", ui_defaults.DEFAULT_OPTIMIZATION_GENERATIONS)),
            "optimization_eval_duration_s": float(getattr(self, "optimization_eval_duration_s", ui_defaults.DEFAULT_OPTIMIZATION_EVAL_DURATION_S)),
            "optimization_mutation_std_ratio": float(getattr(self, "optimization_mutation_std_ratio", ui_defaults.DEFAULT_OPTIMIZATION_MUTATION_STD_RATIO)),
            "optimization_elite_count": int(getattr(self, "optimization_elite_count", ui_defaults.DEFAULT_OPTIMIZATION_ELITE_COUNT)),
            "optimization_young_min": float(getattr(self, "optimization_young_min", ui_defaults.OPT_YOUNG_MIN)),
            "optimization_young_max": float(getattr(self, "optimization_young_max", ui_defaults.OPT_YOUNG_MAX)),
            "optimization_damping_min": float(getattr(self, "optimization_damping_min", ui_defaults.OPT_DAMPING_MIN)),
            "optimization_damping_max": float(getattr(self, "optimization_damping_max", ui_defaults.OPT_DAMPING_MAX)),
            "optimization_poisson_min": float(getattr(self, "optimization_poisson_min", ui_defaults.OPT_POISSON_MIN)),
            "optimization_poisson_max": float(getattr(self, "optimization_poisson_max", ui_defaults.OPT_POISSON_MAX)),
            "optimization_coevolve_material": bool(getattr(self, "optimization_coevolve_material", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_COEVOLVE_MATERIAL", True))),
            "optimization_material_mode": str(getattr(self, "optimization_material_mode", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_MATERIAL_MODE", "continuous")) or "continuous"),
            "optimization_material_backend_body_type": str(self._selected_optimization_material_body_type()),
            "optimization_material_presets_text": str(getattr(self, "optimization_material_presets_text", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_MATERIAL_PRESETS", "balanced, force_tracking, human_touch")) or ""),
            "optimization_noise_quality_presets_text": str(getattr(self, "optimization_noise_quality_presets_text", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_NOISE_QUALITY_PRESETS_TEXT", "low, medium, high")) or ""),
            "optimization_object_material_presets_text": str(
                getattr(
                    self,
                    "optimization_object_material_presets_text",
                    ", ".join([str(v) for v in list(getattr(ui_defaults, "OBJECT_MATERIAL_PRESET_OPTIONS", ("balanced",)))]),
                )
                or ""
            ),
            "optimization_material_fixed_family": str(getattr(self, "optimization_material_fixed_family", sensor_defaults.DEFAULT_TIP_MATERIAL_PROFILE) or sensor_defaults.DEFAULT_TIP_MATERIAL_PROFILE),
            "optimization_material_fixed_young": float(getattr(self, "optimization_material_fixed_young", ui_defaults.OPT_YOUNG_MIN)),
            "optimization_material_fixed_damping": float(getattr(self, "optimization_material_fixed_damping", ui_defaults.OPT_DAMPING_MIN)),
            "optimization_material_fixed_poisson": float(getattr(self, "optimization_material_fixed_poisson", ui_defaults.OPT_POISSON_MIN)),
            "optimization_coevolve_controller": bool(getattr(self, "optimization_coevolve_controller", ui_defaults.DEFAULT_OPTIMIZATION_COEVOLVE_CONTROLLER)),
            "optimization_controller_genes_text": str(getattr(self, "optimization_controller_genes_text", "") or ""),
            "optimization_use_current_values_for_fixed": bool(getattr(self, "optimization_use_current_values_for_fixed", True)),
            "optimization_controller_types_text": str(getattr(self, "optimization_controller_types_text", ui_defaults.DEFAULT_OPTIMIZATION_CONTROLLER_TYPES)),
            "optimization_pid_kp_min": float(getattr(self, "optimization_pid_kp_min", ui_defaults.DEFAULT_OPTIMIZATION_PID_KP_MIN)),
            "optimization_pid_kp_max": float(getattr(self, "optimization_pid_kp_max", ui_defaults.DEFAULT_OPTIMIZATION_PID_KP_MAX)),
            "optimization_pid_ki_min": float(getattr(self, "optimization_pid_ki_min", ui_defaults.DEFAULT_OPTIMIZATION_PID_KI_MIN)),
            "optimization_pid_ki_max": float(getattr(self, "optimization_pid_ki_max", ui_defaults.DEFAULT_OPTIMIZATION_PID_KI_MAX)),
            "optimization_pid_kd_min": float(getattr(self, "optimization_pid_kd_min", ui_defaults.DEFAULT_OPTIMIZATION_PID_KD_MIN)),
            "optimization_pid_kd_max": float(getattr(self, "optimization_pid_kd_max", ui_defaults.DEFAULT_OPTIMIZATION_PID_KD_MAX)),
            "optimization_mpc_q_min": float(getattr(self, "optimization_mpc_q_min", ui_defaults.DEFAULT_OPTIMIZATION_MPC_Q_MIN)),
            "optimization_mpc_q_max": float(getattr(self, "optimization_mpc_q_max", ui_defaults.DEFAULT_OPTIMIZATION_MPC_Q_MAX)),
            "optimization_mpc_r_min": float(getattr(self, "optimization_mpc_r_min", ui_defaults.DEFAULT_OPTIMIZATION_MPC_R_MIN)),
            "optimization_mpc_r_max": float(getattr(self, "optimization_mpc_r_max", ui_defaults.DEFAULT_OPTIMIZATION_MPC_R_MAX)),
            "optimization_mpc_lf_min": float(getattr(self, "optimization_mpc_lf_min", ui_defaults.DEFAULT_OPTIMIZATION_MPC_LF_MIN)),
            "optimization_mpc_lf_max": float(getattr(self, "optimization_mpc_lf_max", ui_defaults.DEFAULT_OPTIMIZATION_MPC_LF_MAX)),
            "optimization_mpc_ld_min": float(getattr(self, "optimization_mpc_ld_min", ui_defaults.DEFAULT_OPTIMIZATION_MPC_LD_MIN)),
            "optimization_mpc_ld_max": float(getattr(self, "optimization_mpc_ld_max", ui_defaults.DEFAULT_OPTIMIZATION_MPC_LD_MAX)),
            "optimization_mpc_horizon_min": int(getattr(self, "optimization_mpc_horizon_min", ui_defaults.DEFAULT_OPTIMIZATION_MPC_HORIZON_MIN)),
            "optimization_mpc_horizon_max": int(getattr(self, "optimization_mpc_horizon_max", ui_defaults.DEFAULT_OPTIMIZATION_MPC_HORIZON_MAX)),
            "optimization_ctrl_rate_min_hz": float(getattr(self, "optimization_ctrl_rate_min_hz", ui_defaults.DEFAULT_OPTIMIZATION_CTRL_RATE_MIN_HZ)),
            "optimization_ctrl_rate_max_hz": float(getattr(self, "optimization_ctrl_rate_max_hz", ui_defaults.DEFAULT_OPTIMIZATION_CTRL_RATE_MAX_HZ)),
            "optimization_pre_contact_velocity_scale_min": float(getattr(self, "optimization_pre_contact_velocity_scale_min", ui_defaults.DEFAULT_OPTIMIZATION_PRE_CONTACT_VELOCITY_SCALE_MIN)),
            "optimization_pre_contact_velocity_scale_max": float(getattr(self, "optimization_pre_contact_velocity_scale_max", ui_defaults.DEFAULT_OPTIMIZATION_PRE_CONTACT_VELOCITY_SCALE_MAX)),
            "optimization_input_alpha_min": float(getattr(self, "optimization_input_alpha_min", ui_defaults.DEFAULT_OPTIMIZATION_INPUT_ALPHA_MIN)),
            "optimization_input_alpha_max": float(getattr(self, "optimization_input_alpha_max", ui_defaults.DEFAULT_OPTIMIZATION_INPUT_ALPHA_MAX)),
            "optimization_input_beta_min": float(getattr(self, "optimization_input_beta_min", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_INPUT_BETA_MIN", 0.0))),
            "optimization_input_beta_max": float(getattr(self, "optimization_input_beta_max", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_INPUT_BETA_MAX", 1.0))),
            "optimization_input_gamma_min": float(getattr(self, "optimization_input_gamma_min", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_INPUT_GAMMA_MIN", 0.0))),
            "optimization_input_gamma_max": float(getattr(self, "optimization_input_gamma_max", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_INPUT_GAMMA_MAX", 1.0))),
            "optimization_result_name": str(getattr(self, "optimization_result_name", "") or ""),
            "optimization_run_headless": bool(getattr(self, "optimization_run_headless", False)),
            "optimization_star_history_count": int(
                getattr(
                    self,
                    "optimization_star_history_count",
                    getattr(ui_defaults, "DEFAULT_OPTIMIZATION_STAR_HISTORY_COUNT", 5),
                )
            ),
            "optimization_sensor_model_strict_mode": bool(getattr(self, "optimization_sensor_model_strict_mode", True)),
            "optimization_runtime_speed_scale": float(getattr(self, "optimization_runtime_speed_scale", ui_defaults.DEFAULT_OPTIMIZATION_RUNTIME_SPEED_SCALE)),
            "optimization_use_noisy_measurement": bool(getattr(self, "optimization_use_noisy_measurement", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_USE_NOISY_MEASUREMENT", True))),
            "optimization_algorithm": str(getattr(self, "optimization_algorithm", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_ALGORITHM", "ga")) or getattr(ui_defaults, "DEFAULT_OPTIMIZATION_ALGORITHM", "ga")),
            "optimization_cma_step_scale": float(getattr(self, "optimization_cma_step_scale", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_CMA_STEP_SCALE", 0.35))),
            "optimization_cma_mean_lr": float(getattr(self, "optimization_cma_mean_lr", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_CMA_MEAN_LR", 0.60))),
            "optimization_cma_cov_lr": float(getattr(self, "optimization_cma_cov_lr", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_CMA_COV_LR", 0.30))),
            "optimization_cma_elite_frac": float(getattr(self, "optimization_cma_elite_frac", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_CMA_ELITE_FRAC", 0.35))),
            "optimization_cma_cov_reg": float(getattr(self, "optimization_cma_cov_reg", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_CMA_COV_REG", 1e-5))),
            "optimization_cma_category_mutation_prob": float(getattr(self, "optimization_cma_category_mutation_prob", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_CMA_CATEGORY_MUTATION_PROB", 0.20))),
            "optimization_fitness_error_weight": float(getattr(self, "optimization_fitness_error_weight", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_ERROR_WEIGHT", 1.0))),
            "optimization_fitness_ideal_input_similarity_weight": float(getattr(self, "optimization_fitness_ideal_input_similarity_weight", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_IDEAL_INPUT_SIMILARITY_WEIGHT", 0.35))),
            "optimization_fitness_overshoot_weight": float(getattr(self, "optimization_fitness_overshoot_weight", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_OVERSHOOT_WEIGHT", 0.60))),
            "optimization_fitness_stability_weight": float(getattr(self, "optimization_fitness_stability_weight", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_STABILITY_WEIGHT", 0.20))),
            "optimization_fitness_command_effort_weight": float(getattr(self, "optimization_fitness_command_effort_weight", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_COMMAND_EFFORT_WEIGHT", 0.05))),
            "optimization_fitness_controller_compute_weight": float(getattr(self, "optimization_fitness_controller_compute_weight", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_CONTROLLER_COMPUTE_WEIGHT", 0.0))),
            "optimization_fitness_noise_quality_weight": float(getattr(self, "optimization_fitness_noise_quality_weight", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_NOISE_QUALITY_WEIGHT", 0.15))),
            "optimization_fitness_warmup_skip_s": float(getattr(self, "optimization_fitness_warmup_skip_s", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_WARMUP_SKIP_S", 0.05))),
        }
        with self.state.lock:
            payload["active_profile"] = str(getattr(self.state, "active_profile", ui_defaults.DEFAULT_CONTROLLER_CONFIG_FILENAME) or ui_defaults.DEFAULT_CONTROLLER_CONFIG_FILENAME)
            payload["controller_type"] = str(getattr(self.state, "controller_type", ui_defaults.DEFAULT_CONTROLLER_TYPE) or ui_defaults.DEFAULT_CONTROLLER_TYPE)
            payload["target_force"] = float(getattr(self.state, "target_force", ui_defaults.DEFAULT_TARGET_FORCE))
        return payload

    def _sync_headless_progress_into_state(self, payload):
        if not isinstance(payload, dict):
            return

        generation = int(payload.get("generation", 0) or 0)
        best_fitness = float(payload.get("best_fitness", float("-inf")))
        status = str(payload.get("status", "") or "")
        mean_hist_raw = payload.get("generation_mean_history", [])
        best_hist_raw = payload.get("generation_best_history", [])

        mean_hist = []
        if isinstance(mean_hist_raw, list):
            mean_hist = [float(v) for v in mean_hist_raw]
        best_hist = []
        if isinstance(best_hist_raw, list):
            best_hist = [float(v) for v in best_hist_raw]

        best_candidates_raw = payload.get("best_candidates", [])
        best_candidates = []
        if isinstance(best_candidates_raw, list):
            for row in best_candidates_raw:
                if not isinstance(row, dict):
                    continue
                best_candidates.append({
                    "candidate": dict(row.get("candidate", {}) or {}),
                    "fitness": float(row.get("fitness", float("-inf"))),
                    "metrics": dict(row.get("metrics", {}) or {}),
                    "generation": int(row.get("generation", 0) or 0),
                })

        with self.state.lock:
            self.state.optimization_generation = int(max(0, generation))
            self.state.optimization_best_fitness = float(best_fitness)
            if status:
                self.state.optimization_status = status
            if mean_hist:
                self.state.optimization_generation_history.clear()
                self.state.optimization_generation_history.extend(mean_hist)
            if best_hist:
                self.state.optimization_best_history.clear()
                self.state.optimization_best_history.extend(best_hist)
            if best_candidates:
                self.state.optimization_best_candidates = best_candidates

            # Sync evolution tracking data (parameter traces for evolution plot).
            x_hist_raw = payload.get("individual_index_history")
            if isinstance(x_hist_raw, list) and x_hist_raw:
                idx_deque = getattr(self.state, "optimization_individual_index_history", None)
                if idx_deque is not None:
                    idx_deque.clear()
                    idx_deque.extend(float(v) for v in x_hist_raw)

            numeric_raw = payload.get("evolved_numeric_history")
            if isinstance(numeric_raw, dict) and numeric_raw:
                maxlen = int(getattr(
                    getattr(self.state, "optimization_individual_index_history", None),
                    "maxlen", 500,
                ) or 500)
                numeric_hist = {}
                for key, vals in numeric_raw.items():
                    if isinstance(vals, list):
                        numeric_hist[str(key)] = collections.deque(
                            (float(v) for v in vals), maxlen=maxlen,
                        )
                self.state.optimization_evolved_numeric_history = numeric_hist

            categorical_raw = payload.get("evolved_categorical_fraction_history")
            if isinstance(categorical_raw, dict) and categorical_raw:
                maxlen = int(getattr(
                    getattr(self.state, "optimization_individual_index_history", None),
                    "maxlen", 500,
                ) or 500)
                categorical_hist = {}
                for param, cat_map in categorical_raw.items():
                    if not isinstance(cat_map, dict):
                        continue
                    param_hist = {}
                    for cat, fracs in cat_map.items():
                        if isinstance(fracs, list):
                            param_hist[str(cat)] = collections.deque(
                                (float(v) for v in fracs), maxlen=maxlen,
                            )
                    categorical_hist[str(param)] = param_hist
                self.state.optimization_evolved_categorical_fraction_history = categorical_hist

    def _register_headless_process(self, process):
        processes = list(getattr(self, "optimization_headless_processes", []) or [])
        alive = [p for p in processes if (p is not None and p.poll() is None)]
        alive.append(process)
        self.optimization_headless_processes = alive

    def _unregister_headless_process(self, process):
        processes = list(getattr(self, "optimization_headless_processes", []) or [])
        filtered = []
        for p in processes:
            if p is None:
                continue
            if p is process:
                continue
            if p.poll() is None:
                filtered.append(p)
        self.optimization_headless_processes = filtered

    def _terminate_headless_optimizations(self, wait_s=1.0, status_text="headless terminated on exit"):
        active = []
        seen = set()

        primary = getattr(self, "optimization_headless_process", None)
        if primary is not None and primary.poll() is None:
            pid = int(getattr(primary, "pid", -1) or -1)
            if pid > 0 and pid not in seen:
                seen.add(pid)
                active.append(primary)

        for p in list(getattr(self, "optimization_headless_processes", []) or []):
            if p is None or p.poll() is not None:
                continue
            pid = int(getattr(p, "pid", -1) or -1)
            if pid > 0 and pid not in seen:
                seen.add(pid)
                active.append(p)

        if not active:
            self.optimization_headless_process = None
            self.optimization_headless_processes = []
            self.optimization_headless_monitor_thread = None
            return

        group_ids = []
        group_seen = set()
        if os.name != "nt":
            for p in active:
                try:
                    pgid = int(os.getpgid(int(getattr(p, "pid", -1) or -1)))
                except (OSError, ProcessLookupError):
                    pgid = -1
                if pgid > 0 and pgid not in group_seen:
                    group_seen.add(pgid)
                    group_ids.append(pgid)

        # On POSIX, terminate whole process groups first to avoid orphan child processes.
        if os.name != "nt" and group_ids:
            for pgid in group_ids:
                try:
                    os.killpg(pgid, signal.SIGTERM)
                except (OSError, ProcessLookupError):
                    log_event(logger, logging.DEBUG, "killpg_sigterm_failed", "Failed to send SIGTERM to process group", pgid=pgid)

        # On Windows, use taskkill /T to terminate the entire process tree.
        if os.name == "nt":
            for p in active:
                pid = int(getattr(p, "pid", -1) or -1)
                if pid > 0:
                    try:
                        subprocess.run(
                            ["taskkill", "/F", "/T", "/PID", str(pid)],
                            capture_output=True,
                            timeout=5.0,
                        )
                    except (OSError, subprocess.TimeoutExpired):
                        log_event(logger, logging.DEBUG, "taskkill_failed", "taskkill /T failed for headless process", pid=pid)

        for p in active:
            try:
                p.terminate()
            except (OSError, ProcessLookupError):
                log_event(logger, logging.DEBUG, "process_terminate_failed", "Failed to terminate headless process")

        deadline = time.time() + float(max(0.0, wait_s))
        for p in active:
            remaining = deadline - time.time()
            if remaining <= 0.0:
                break
            try:
                p.wait(timeout=remaining)
            except (OSError, subprocess.TimeoutExpired):
                log_event(logger, logging.DEBUG, "process_wait_timeout", "Headless process did not exit within timeout")

        for p in active:
            if p.poll() is None:
                try:
                    p.kill()
                except (OSError, ProcessLookupError):
                    log_event(logger, logging.DEBUG, "process_kill_failed", "Failed to kill headless process")

        if os.name != "nt" and group_ids:
            for pgid in group_ids:
                try:
                    os.killpg(pgid, signal.SIGKILL)
                except (OSError, ProcessLookupError):
                    log_event(logger, logging.DEBUG, "killpg_sigkill_failed", "Failed to send SIGKILL to process group", pgid=pgid)

        self.optimization_headless_process = None
        self.optimization_headless_processes = []
        self.optimization_headless_monitor_thread = None

        with self.state.lock:
            self.state.optimization_running = False
            self.state.optimization_stop_requested = False
            self.state.optimization_status = str(status_text)

    def _monitor_headless_optimization_process(self, process, progress_path):
        progress_path = Path(progress_path)
        last_progress_mtime_ns = -1

        while True:
            if progress_path.exists():
                try:
                    mtime_ns = int(progress_path.stat().st_mtime_ns)
                except (OSError, ValueError):
                    mtime_ns = -1
                if mtime_ns > last_progress_mtime_ns:
                    last_progress_mtime_ns = mtime_ns
                    try:
                        with progress_path.open("r", encoding="utf-8") as f:
                            payload = json.load(f)
                        self._sync_headless_progress_into_state(payload)
                    except (OSError, json.JSONDecodeError, ValueError, KeyError):
                        log_event(logger, logging.DEBUG, "progress_read_failed", "Failed to read headless progress file")

            if process.poll() is not None:
                break
            time.sleep(0.2)

        if progress_path.exists():
            try:
                with progress_path.open("r", encoding="utf-8") as f:
                    payload = json.load(f)
                self._sync_headless_progress_into_state(payload)
            except (OSError, json.JSONDecodeError, ValueError, KeyError):
                log_event(logger, logging.DEBUG, "progress_final_read_failed", "Failed to read final headless progress file")

        exit_code = int(process.returncode if process.returncode is not None else 0)

        # Auto-apply the best candidate to the live simulation on success.
        applied = False
        if exit_code == 0:
            try:
                applied = self._apply_headless_best_candidate()
            except (RuntimeError, ValueError, TypeError, OSError, KeyError):
                log_event(logger, logging.WARNING, "headless_apply_best_failed",
                          "Failed to auto-apply best candidate after headless optimization")

        with self.state.lock:
            status = str(getattr(self.state, "optimization_status", "") or "")
            if exit_code != 0:
                self.state.optimization_status = f"headless failed (exit {exit_code})"
            elif applied:
                best_fit = float(getattr(self.state, "optimization_best_fitness", float("-inf")))
                self.state.optimization_status = f"headless finished | best={best_fit:.4f} applied"
            elif not status or status.startswith("headless started"):
                self.state.optimization_status = "headless finished"
            self.state.optimization_running = False
            self.state.optimization_stop_requested = False
            self.state.optimization_speed_scale = float(
                ui_defaults.DEFAULT_OPTIMIZATION_RUNTIME_SPEED_SCALE
            )

        self._unregister_headless_process(process)
        self.optimization_headless_process = None
        self.optimization_headless_monitor_thread = None

    def _apply_headless_best_candidate(self) -> bool:
        """Apply the best candidate from a headless run to the live simulation.

        Returns True if a candidate was applied, False otherwise.
        """
        with self.state.lock:
            best_candidates = list(getattr(self.state, "optimization_best_candidates", []))
            baseline_overrides = {
                str(k): dict(v)
                for k, v in dict(
                    getattr(self, "_headless_baseline_sensor_overrides", None)
                    or getattr(self.state, "sensor_model_overrides", {})
                    or {}
                ).items()
                if isinstance(k, str) and isinstance(v, dict)
            }

        if not best_candidates:
            return False

        top = max(best_candidates, key=lambda r: float(r.get("fitness", float("-inf"))))
        candidate = dict(top.get("candidate", {}) or {})
        if not candidate:
            return False

        self._apply_candidate_to_runtime(candidate, baseline_overrides, use_ui_reset=True)
        log_event(logger, logging.INFO, "headless_best_applied",
                  "Auto-applied best headless candidate to live simulation",
                  fitness=float(top.get("fitness", float("-inf"))))
        return True

    def _launch_headless_optimization_all_robots(self, sender=None, app_data=None, user_data=None):
        # Terminate any previously running headless optimization to prevent
        # orphan worker processes from accumulating and exhausting memory.
        primary = getattr(self, "optimization_headless_process", None)
        has_prior = primary is not None and primary.poll() is None
        if not has_prior:
            for p in list(getattr(self, "optimization_headless_processes", []) or []):
                if p is not None and p.poll() is None:
                    has_prior = True
                    break
        if has_prior:
            self._terminate_headless_optimizations(
                wait_s=3.0, status_text="headless replaced by new run",
            )

        config_payload = self._build_headless_optimization_payload()
        out_dir = self.state._optimization_results_dir()
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        config_path = out_dir / f"headless_opt_config_{stamp}.json"
        progress_path = out_dir / f"headless_opt_progress_{stamp}.json"
        with config_path.open("w", encoding="utf-8") as f:
            json.dump(config_payload, f, indent=2)

        repo_root = Path(__file__).resolve().parents[5]
        script_path = repo_root / "run" / "optimization" / "run_headless_optimization.py"

        with self.state.lock:
            current_xml = str(getattr(self.state, "xml_file", "") or "")

        cmd = [
            sys.executable,
            str(script_path),
            "--config",
            str(config_path),
            "--xml",
            str(current_xml),
            "--progress-file",
            str(progress_path),
        ]

        with self.state.lock:
            self.state.optimization_running = True
            self.state.optimization_stop_requested = False
            self.state.optimization_generation = 0
            self.state.optimization_best_fitness = float("-inf")
            self.state.optimization_generation_history.clear()
            self.state.optimization_best_history.clear()
            self.state.optimization_batch_best_history.clear()
            self.state.optimization_status = f"headless started: {script_path.name}"
            self.state.mode = "pause"
            self._headless_baseline_sensor_overrides = {
                str(k): dict(v)
                for k, v in dict(getattr(self.state, "sensor_model_overrides", {}) or {}).items()
                if isinstance(k, str) and isinstance(v, dict)
            }

        popen_kwargs = {"cwd": str(repo_root)}
        if os.name != "nt":
            popen_kwargs["start_new_session"] = True
        else:
            popen_kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP

        try:
            process = subprocess.Popen(cmd, **popen_kwargs)
        except (OSError, ValueError) as exc:
            with self.state.lock:
                self.state.optimization_status = f"headless launch failed: {exc}"
                self.state.optimization_running = False
            return

        self._register_headless_process(process)
        self.optimization_headless_process = process
        self.optimization_headless_monitor_thread = threading.Thread(
            target=self._monitor_headless_optimization_process,
            args=(process, progress_path),
            daemon=True,
            name="HeadlessOptimizationMonitor",
        )
        self.optimization_headless_monitor_thread.start()
