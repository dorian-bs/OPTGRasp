"""Shared utility functions for architecture profiling scripts.

Extracted from duplicated code across profile_unified.py,
profile_mpc_rate_horizon_speed.py, profile_max_timescale.py,
and profile_parallel_optimization.py.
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
    idx = int(0.95 * (len(vals) - 1))
    return vals[idx]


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
                result.append(int(p))
            except ValueError:
                pass
    return result if result else (default if default is not None else [])


def wait_for_runtime(state, timeout_s=10.0, poll_interval=0.1):
    """Block until the physics runtime is ready or timeout."""
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        with state.lock:
            if state.debug_info.get("sim_time_s", 0.0) > 0.0:
                return True
        time.sleep(poll_interval)
    return False


def request_reset_and_wait(state, timeout_s=5.0, poll_interval=0.05):
    """Request an env reset through SharedState and wait for acknowledgment."""
    with state.lock:
        state.reset_flag = True
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        with state.lock:
            if not state.reset_flag:
                return True
        time.sleep(poll_interval)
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
        rel = str(xml_path.relative_to(assets_dir))
        if not any(rel.startswith(p) for p in exclude_prefixes):
            xmls.append(rel)
    return xmls
