"""Shared utility functions for architecture profiling scripts.

Role in runtime architecture:
    Foundation module for all profiling scripts.  Provides statistical
    helpers, SharedState construction, runtime synchronisation primitives,
    and XML scene discovery.
Key collaborators:
    - robot_grasp.ui.runtime.shared.SharedState
    - robot_grasp.ui.runtime.shared.defaults
    - robot_grasp.robotics.control.inference.actuator_limits
Invariants and safety constraints:
    - _build_shared_state produces a deterministic SharedState for fixed inputs.
    - wait_for_runtime / request_reset_and_wait are blocking but bounded.
"""
from __future__ import annotations

import statistics
import time
from pathlib import Path


def safe_mean(values, default=0.0):
    """Return the mean of values, or default if empty."""
    vals = [float(v) for v in values if v is not None]
    return statistics.fmean(vals) if vals else float(default)


def safe_float(value, default=0.0):
    """Safely convert to float with fallback."""
    try:
        return float(value)
    except (TypeError, ValueError):
        return float(default)


def safe_p95(values, default=0.0):
    """Return approximate 95th percentile, or default if empty."""
    vals = sorted(float(v) for v in values if v is not None)
    if not vals:
        return float(default)
    idx = int(round(0.95 * (len(vals) - 1)))
    idx = max(0, min(len(vals) - 1, idx))
    return vals[idx]


def safe_stdev(values, default=0.0):
    """Return the standard deviation, or default if fewer than 2 values."""
    vals = [float(v) for v in values if v is not None]
    return float(statistics.stdev(vals)) if len(vals) > 1 else float(default)


def safe_corr(xs, ys):
    """Compute Pearson correlation between two lists, or 0.0 if insufficient data."""
    if len(xs) != len(ys) or len(xs) < 2:
        return 0.0
    x_mean = safe_mean(xs)
    y_mean = safe_mean(ys)
    num = 0.0
    den_x = 0.0
    den_y = 0.0
    for x, y in zip(xs, ys):
        dx = float(x) - x_mean
        dy = float(y) - y_mean
        num += dx * dy
        den_x += dx * dx
        den_y += dy * dy
    if den_x <= 1e-12 or den_y <= 1e-12:
        return 0.0
    return float(num / ((den_x ** 0.5) * (den_y ** 0.5)))


def aggregate_dict_means(dicts, default=0.0):
    """Average corresponding numeric values across a list of dicts."""
    if not dicts:
        return {}
    all_keys = set()
    for d in dicts:
        all_keys.update(d.keys())
    result = {}
    for key in sorted(all_keys):
        vals = [float(d[key]) for d in dicts if key in d]
        result[key] = safe_mean(vals, default)
    return result


def parse_csv_floats(text, default=None):
    """Parse comma-separated floats from text."""
    if not text or not str(text).strip():
        return default if default is not None else []
    parts = str(text).split(",")
    result = []
    for p in parts:
        p = p.strip()
        if p:
            try:
                result.append(float(p))
            except ValueError:
                pass
    return result if result else (default if default is not None else [])


def parse_csv_ints(text, default=None):
    """Parse comma-separated ints from text."""
    if not text or not str(text).strip():
        return default if default is not None else []
    parts = str(text).split(",")
    result = []
    for p in parts:
        p = p.strip()
        if p:
            try:
                result.append(int(float(p)))
            except ValueError:
                pass
    return result if result else (default if default is not None else [])


def parse_mpc_combos(text):
    """Parse 'rate:horizon' comma-separated combo text."""
    combos = []
    for token in str(text or "").split(","):
        token = token.strip()
        if not token:
            continue
        if ":" in token:
            parts = token.split(":")
            combos.append((float(parts[0].strip()), int(parts[1].strip())))
        else:
            combos.append((float(token), 12))
    return combos


def wait_for_runtime(state, timeout_s=15.0, poll_interval=0.05, *, min_sim_time=0.02, raise_on_timeout=True):
    """Block until the physics runtime is ready or timeout.

    Args:
        state: SharedState instance.
        timeout_s: Maximum wait time in seconds.
        poll_interval: Sleep between polls in seconds.
        min_sim_time: Minimum sim_time_s threshold to consider runtime ready.
        raise_on_timeout: If True, raise RuntimeError on timeout; otherwise return False.
    """
    deadline = time.perf_counter() + timeout_s
    while time.perf_counter() < deadline:
        with state.lock:
            dbg = dict(getattr(state, "debug_info", {}) or {})
            sim_time = float(dbg.get("sim_time_s", 0.0) or 0.0)
        if sim_time > min_sim_time:
            return True
        time.sleep(poll_interval)
    if raise_on_timeout:
        raise RuntimeError("Physics runtime did not produce telemetry in time.")
    return False


def request_reset_and_wait(state, timeout_s=12.0, poll_interval=0.02, *, raise_on_timeout=True):
    """Request an env reset through SharedState and wait for acknowledgment.

    Args:
        state: SharedState instance.
        timeout_s: Maximum wait time in seconds.
        poll_interval: Sleep between polls in seconds.
        raise_on_timeout: If True, raise RuntimeError on timeout; otherwise return False.
    """
    with state.lock:
        state.reset_flag = True
        reset_event = getattr(state, "optimization_runtime_reset_event", None)
        if reset_event is not None:
            reset_event.clear()
    deadline = time.perf_counter() + timeout_s
    while time.perf_counter() < deadline:
        with state.lock:
            if not bool(getattr(state, "reset_flag", False)):
                return True
        time.sleep(poll_interval)
    if raise_on_timeout:
        raise RuntimeError("Runtime reset did not complete within timeout.")
    return False


def discover_xmls(assets_dir: Path) -> list[str]:
    """Find all optimizable XML files under assets_dir."""
    exclude_prefixes = (
        "mujoco_menagerie/",
        "pincer/more_finger",
        "pincer/unused",
        "robotiq_2f85",
        "validation",
    )
    xmls = []
    for xml_path in sorted(assets_dir.glob("**/*.xml")):
        rel = xml_path.relative_to(assets_dir).as_posix()
        if not any(rel.startswith(p) for p in exclude_prefixes):
            xmls.append(rel)
    return xmls


# ═══════════════════════════════════════════════════════════════════════════
#  SharedState builder (shared across all profilers)
# ═══════════════════════════════════════════════════════════════════════════

def build_shared_state(
    xml_rel: str,
    *,
    controller_type: str = "PID",
    headless: bool = False,
    optimization: bool = True,
    speed_scale: float = 1.0,
    fidelity_profile: str = "",
    controller_rate_hz: float = 0.0,
    sensor_model_overrides: dict | None = None,
):
    """Build a SharedState configured for profiling.

    headless defaults to False so the full telemetry path in
    ``_append_plot_and_debug`` is taken (headless+optimization skips
    ``debug_info`` publication). The renderer still initialises but
    does not render frames unless the scenario explicitly requests it.
    """
    from robot_grasp.robotics.control.inference.actuator_limits import (
        infer_lift_target_bounds,
    )
    from robot_grasp.ui.runtime.shared import SharedState
    import robot_grasp.ui.runtime.shared.defaults as ui_defaults

    state = SharedState()
    with state.lock:
        state.xml_file = str(xml_rel)
        state.mode = "run"
        state.scenario_id = "manual_hold"
        state.target_force = 1.0
        state.position_target = 0.0
        state.lift_target = 0.0
        state.headless_no_render = bool(headless)
        state.optimization_running = bool(optimization)
        state.optimization_speed_scale = float(speed_scale)
        state.optimization_fidelity_profile = str(
            ui_defaults.canonical_optimization_fidelity_profile(
                fidelity_profile
                or getattr(
                    ui_defaults,
                    "DEFAULT_OPTIMIZATION_FIDELITY_PROFILE",
                    "faithful",
                )
            )
        )
        state.controller_type = str(controller_type).upper()
        if controller_rate_hz > 0.0:
            clipped = float(
                max(
                    ui_defaults.CONTROLLER_SAMPLING_RATE_MIN_HZ,
                    min(
                        ui_defaults.CONTROLLER_SAMPLING_RATE_MAX_HZ,
                        controller_rate_hz,
                    ),
                )
            )
            state.controller_sampling_rate_hz = clipped
            if state.controller_type == "MPC":
                state.mpc_controller_sampling_rate_hz = clipped
            else:
                state.pid_controller_sampling_rate_hz = clipped
        if sensor_model_overrides:
            state.sensor_model_overrides = dict(sensor_model_overrides)
    state.lift_target_min, state.lift_target_max = infer_lift_target_bounds(
        xml_rel
    )
    return state
