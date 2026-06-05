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
import tempfile
import time
from datetime import datetime
from pathlib import Path

from robot_grasp.config.runtime_logging import log_event
import robot_grasp.ui.runtime.shared.defaults as ui_defaults

logger = logging.getLogger(__name__)


class OptimizationHeadlessMixin:
    """Manage headless optimization subprocesses launched from the dashboard."""

    def _build_headless_optimization_payload(self):
        payload = dict(self._optimization_preferences_payload())
        with self.state.lock:
            payload["xml_file"] = str(getattr(self.state, "xml_file", ui_defaults.DEFAULT_XML_FILE) or ui_defaults.DEFAULT_XML_FILE)
            payload["active_profile"] = str(getattr(self.state, "active_profile", ui_defaults.DEFAULT_CONTROLLER_CONFIG_FILENAME) or ui_defaults.DEFAULT_CONTROLLER_CONFIG_FILENAME)
            payload["sensor_model_overrides"] = {
                str(k): dict(v)
                for k, v in dict(getattr(self.state, "sensor_model_overrides", {}) or {}).items()
                if isinstance(k, str) and isinstance(v, dict)
            }
            payload["scenario_id"] = str(getattr(self.state, "scenario_id", ui_defaults.DEFAULT_SCENARIO_ID) or ui_defaults.DEFAULT_SCENARIO_ID)
            payload["scenario_runtime_tuning"] = {
                str(k): dict(v)
                for k, v in dict(getattr(self.state, "scenario_runtime_tuning", {}) or {}).items()
                if isinstance(k, str) and isinstance(v, dict)
            }
            payload["scenario_end_time_s"] = float(getattr(self.state, "scenario_end_time_s", getattr(ui_defaults, "DEFAULT_SCENARIO_END_TIME_S", 8.0)))
            payload["grasped_object_material_preset"] = str(
                ui_defaults.canonical_object_material_preset(
                    getattr(self.state, "grasped_object_material_preset", getattr(ui_defaults, "DEFAULT_OBJECT_MATERIAL_PRESET", "balanced"))
                )
            )
            payload["grasped_object_material_override_params"] = dict(getattr(self.state, "grasped_object_material_override_params", {}) or {})
            payload["grasped_object_shape"] = str(
                ui_defaults.canonical_object_shape(
                    getattr(self.state, "grasped_object_shape", getattr(ui_defaults, "DEFAULT_OBJECT_SHAPE", "cube"))
                )
            )
            payload["grasped_object_size_preset"] = str(
                ui_defaults.canonical_object_size_preset(
                    getattr(self.state, "grasped_object_size_preset", getattr(ui_defaults, "DEFAULT_OBJECT_SIZE_PRESET", "medium"))
                )
            )
            payload["grasped_object_mass_kg"] = float(
                ui_defaults.canonical_object_mass_kg(
                    getattr(self.state, "grasped_object_mass_kg", getattr(ui_defaults, "DEFAULT_OBJECT_MASS_KG", 0.01))
                )
            )
            payload["grasped_object_mesh"] = str(
                ui_defaults.canonical_object_mesh(
                    getattr(self.state, "grasped_object_mesh", getattr(ui_defaults, "DEFAULT_OBJECT_MESH", ""))
                )
            )
            payload["controller_type"] = str(getattr(self.state, "controller_type", ui_defaults.DEFAULT_CONTROLLER_TYPE) or ui_defaults.DEFAULT_CONTROLLER_TYPE)
            payload["target_force"] = float(getattr(self.state, "target_force", ui_defaults.DEFAULT_TARGET_FORCE))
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
                payload[key] = float(getattr(self.state, key, getattr(ui_defaults, f"DEFAULT_{key.upper()}", 0.0)))
            payload["mpc_horizon"] = int(getattr(self.state, "mpc_horizon", ui_defaults.DEFAULT_MPC_HORIZON))
            payload["controller_input_filter_enabled"] = bool(getattr(self.state, "controller_input_filter_enabled", ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_ENABLED))
            payload["controller_input_filter_method"] = str(
                ui_defaults.canonical_input_filter_method(
                    getattr(self.state, "controller_input_filter_method", getattr(ui_defaults, "DEFAULT_CONTROLLER_INPUT_FILTER_METHOD", "lpf"))
                )
            )
            payload["pid_controller_input_filter_method"] = str(
                ui_defaults.canonical_input_filter_method(
                    getattr(self.state, "pid_controller_input_filter_method", getattr(ui_defaults, "DEFAULT_PID_CONTROLLER_INPUT_FILTER_METHOD", "lpf"))
                )
            )
            payload["mpc_controller_input_filter_method"] = str(
                ui_defaults.canonical_input_filter_method(
                    getattr(self.state, "mpc_controller_input_filter_method", getattr(ui_defaults, "DEFAULT_MPC_CONTROLLER_INPUT_FILTER_METHOD", "abg"))
                )
            )
            payload["sensor_model_strict_mode"] = bool(getattr(self.state, "sensor_model_strict_mode", getattr(ui_defaults, "DEFAULT_SENSOR_MODEL_STRICT_MODE", False)))
        return payload

    def _sync_headless_progress_into_state(self, payload):
        if not isinstance(payload, dict):
            return

        generation = int(payload.get("generation", 0) or 0)
        generations = int(payload.get("generations", 0) or 0)
        best_fitness = float(payload.get("best_fitness", float("-inf")))
        status = str(payload.get("status", "") or "")
        duration_hist_raw = payload.get("generation_duration_history", [])
        mean_hist_raw = payload.get("generation_mean_history", [])
        best_hist_raw = payload.get("generation_best_history", [])

        duration_hist = []
        duration_hist_present = isinstance(duration_hist_raw, list)
        if duration_hist_present:
            duration_hist = [float(v) for v in duration_hist_raw]
        mean_hist = []
        mean_hist_present = isinstance(mean_hist_raw, list)
        if mean_hist_present:
            mean_hist = [float(v) for v in mean_hist_raw]
        best_hist = []
        best_hist_present = isinstance(best_hist_raw, list)
        if best_hist_present:
            best_hist = [float(v) for v in best_hist_raw]

        per_family_best_raw = payload.get("per_family_best_history", None)
        per_family_best_history = None
        if isinstance(per_family_best_raw, dict):
            per_family_best_history = {}
            for family, values in per_family_best_raw.items():
                if not isinstance(values, list):
                    continue
                per_family_best_history[str(family)] = [float(v) for v in values]

        per_family_stats_raw = payload.get("per_family_stats", None)
        per_family_stats = None
        if isinstance(per_family_stats_raw, dict):
            per_family_stats = {}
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
                    "fitness_components": dict(row.get("fitness_components", {}) or {}),
                    "generation": int(row.get("generation", 0) or 0),
                })

        with self.state.lock:
            self.state.optimization_generation = int(max(0, generation))
            if generations > 0:
                self.state.optimization_total_generations = int(generations)
            self.state.optimization_best_fitness = float(best_fitness)
            if status:
                self.state.optimization_status = status
            duration_history = getattr(self.state, "optimization_generation_duration_history", None)
            if duration_hist_present and duration_history is not None:
                duration_history.clear()
                duration_history.extend(duration_hist)
            if mean_hist_present:
                self.state.optimization_generation_history.clear()
                self.state.optimization_generation_history.extend(mean_hist)
            if best_hist_present:
                self.state.optimization_best_history.clear()
                self.state.optimization_best_history.extend(best_hist)
            if best_candidates:
                self.state.optimization_best_candidates = best_candidates
            if per_family_best_history is not None:
                maxlen = int(getattr(self.state.optimization_generation_history, "maxlen", 500) or 500)
                self.state.optimization_per_family_best_history = {
                    str(family): collections.deque(values, maxlen=maxlen)
                    for family, values in per_family_best_history.items()
                }
            if per_family_stats is not None:
                self.state.optimization_per_family_stats = per_family_stats

            # Sync evolution tracking data (parameter traces for evolution plot).
            x_hist_raw = payload.get("individual_index_history")
            if isinstance(x_hist_raw, list):
                visible_maxlen = int(getattr(self.state.optimization_generation_history, "maxlen", 500) or 500)
                history_context = max(
                    0,
                    int(
                        getattr(
                            self,
                            "optimization_pop_size",
                            getattr(ui_defaults, "DEFAULT_OPTIMIZATION_POPULATION_SIZE", 8),
                        )
                    ) - 1,
                )
                evolution_maxlen = int(visible_maxlen + history_context)
                self.state.optimization_individual_index_history = collections.deque(
                    (float(v) for v in x_hist_raw),
                    maxlen=evolution_maxlen,
                )

            numeric_raw = payload.get("evolved_numeric_history")
            if isinstance(numeric_raw, dict):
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
            if isinstance(categorical_raw, dict):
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

                categorical_choices_raw = payload.get("evolved_categorical_raw_history")
                raw_hist = {}
                if isinstance(categorical_choices_raw, dict):
                    for param, values in categorical_choices_raw.items():
                        if isinstance(values, list):
                            raw_hist[str(param)] = collections.deque(
                                (str(v) for v in values), maxlen=maxlen,
                            )
                self.state.optimization_evolved_categorical_raw_history = raw_hist
                self.state.optimization_evolved_categorical_window_history = {}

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

    def _monitor_headless_optimization_process(self, process, progress_path, config_path):
        progress_path = Path(progress_path)
        config_path = Path(config_path)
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

        # Headless launcher artifacts are transient and should not clutter
        # optimization_results/ or temp directories between runs.
        for cleanup_path in (progress_path, config_path):
            try:
                cleanup_path.unlink(missing_ok=True)
            except OSError:
                log_event(
                    logger,
                    logging.DEBUG,
                    "headless_artifact_cleanup_failed",
                    "Failed to cleanup headless artifact",
                    path=str(cleanup_path),
                )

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
        result_name = str(config_payload.get("optimization_result_name", "") or "").strip()
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")

        # Keep launcher artifacts in a transient temp location so only the
        # optimization result payload remains in optimization_results/.
        runtime_dir = Path(tempfile.gettempdir()) / "opt_headless_runtime"
        runtime_dir.mkdir(parents=True, exist_ok=True)
        run_token = f"{stamp}_{int(time.time_ns())}"
        config_path = runtime_dir / f"headless_opt_config_{run_token}.json"
        progress_path = runtime_dir / f"headless_opt_progress_{run_token}.json"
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
        if result_name:
            cmd.extend(["--result-prefix", result_name])

        with self.state.lock:
            self.state.optimization_running = True
            self.state.optimization_stop_requested = False
            self.state.optimization_generation = 0
            self.state.optimization_total_generations = int(config_payload.get(
                "optimization_generations",
                getattr(ui_defaults, "DEFAULT_OPTIMIZATION_GENERATIONS", 0),
            ) or 0)
            self.state.optimization_best_fitness = float("-inf")
            duration_history = getattr(self.state, "optimization_generation_duration_history", None)
            if duration_history is not None:
                duration_history.clear()
            self.state.optimization_generation_history.clear()
            self.state.optimization_best_history.clear()
            self.state.optimization_batch_best_history.clear()
            self.state.optimization_best_candidates = []
            self.state.optimization_per_family_stats = {}
            self.state.optimization_per_family_best_history = {}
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
            args=(process, progress_path, config_path),
            daemon=True,
            name="HeadlessOptimizationMonitor",
        )
        self.optimization_headless_monitor_thread.start()
