"""Generate complete flame-graph profiling and LaTeX performance report.

Profiles the OPT simulator runtime pipeline using cProfile and pyinstrument,
collects per-stage timing from the built-in runtime perf infrastructure,
then produces:
  1. A flame-graph SVG from cProfile data.
  2. A call-tree HTML from pyinstrument.
  3. Per-stage bar-chart and pie-chart PNGs.
  4. A standalone LaTeX report suitable for Overleaf.
"""

from __future__ import annotations

import argparse
import cProfile
import io
import json
import math
import os
import pstats
import statistics
import sys
import textwrap
import time
from collections import defaultdict
from datetime import datetime
from pathlib import Path

# ── Ensure project root is importable ──────────────────────────────────────
_SCRIPT_DIR = Path(__file__).resolve().parent
_ROOT_DIR = _SCRIPT_DIR.parent.parent
sys.path.insert(0, str(_ROOT_DIR / "src"))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import numpy as np

from robot_grasp.config.paths import ASSETS_DIR, PLOTS_DIR
from robot_grasp.robotics.control.inference.actuator_limits import infer_lift_target_bounds
from robot_grasp.ui.runtime.physics import PhysicsThread
from robot_grasp.ui.runtime.shared import SharedState
import robot_grasp.ui.runtime.shared.defaults as ui_defaults

# ── Output directory ───────────────────────────────────────────────────────
OUTPUT_DIR = PLOTS_DIR / "performance_profile"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


# ─────────────────────────────────────────────────────────────────────────
#  1) XML discovery
# ─────────────────────────────────────────────────────────────────────────
def discover_xmls() -> list[str]:
    xmls: list[str] = []
    for xml_path in ASSETS_DIR.rglob("*.xml"):
        rel_path = xml_path.relative_to(ASSETS_DIR).as_posix()
        if rel_path.startswith("mujoco_menagerie/"):
            continue
        if rel_path.startswith("pincer/more_finger"):
            continue
        if rel_path.startswith("pincer/unused"):
            continue
        if rel_path.startswith("robotiq_2f85"):
            continue
        if rel_path.startswith("validation"):
            continue
        xmls.append(rel_path)
    return sorted(xmls)


# ─────────────────────────────────────────────────────────────────────────
#  2) SharedState / PhysicsThread helpers
# ─────────────────────────────────────────────────────────────────────────
def _safe_mean(values: list[float]) -> float:
    return float(statistics.fmean(values)) if values else 0.0


def _wait_for_runtime(state: SharedState, timeout_s: float = 15.0) -> None:
    deadline = time.perf_counter() + timeout_s
    while time.perf_counter() < deadline:
        with state.lock:
            dbg = dict(getattr(state, "debug_info", {}) or {})
            sim_time = float(dbg.get("sim_time_s", 0.0) or 0.0)
        if sim_time > 0.02:
            return
        time.sleep(0.05)
    raise RuntimeError("Physics runtime did not produce telemetry in time.")


def _request_reset_and_wait(state: SharedState, timeout_s: float = 15.0) -> None:
    with state.lock:
        state.reset_flag = True
        reset_event = getattr(state, "optimization_runtime_reset_event", None)
        if reset_event is not None:
            reset_event.clear()
    deadline = time.perf_counter() + timeout_s
    while time.perf_counter() < deadline:
        with state.lock:
            if not bool(getattr(state, "reset_flag", False)):
                return
        time.sleep(0.02)
    raise RuntimeError("Runtime reset did not complete within timeout.")


def _build_shared_state(xml_rel: str) -> SharedState:
    state = SharedState()
    with state.lock:
        state.xml_file = str(xml_rel)
        state.mode = "run"
        state.headless_no_render = True
        state.optimization_running = True
        state.optimization_speed_scale = 1.0
        state.optimization_fidelity_profile = str(
            ui_defaults.canonical_optimization_fidelity_profile(
                getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FIDELITY_PROFILE", "faithful")
            )
        )
        state.target_force = 1.0
        state.controller_type = "PID"
    return state


# ─────────────────────────────────────────────────────────────────────────
#  3) Stage-level profiling via built-in runtime_perf
# ─────────────────────────────────────────────────────────────────────────
def collect_stage_timings(
    xml_rel: str,
    warmup_s: float = 3.0,
    sample_s: float = 8.0,
    poll_s: float = 0.08,
) -> list[dict]:
    """Run physics headless, collect runtime_perf snapshots."""
    state = _build_shared_state(xml_rel)
    thread = PhysicsThread(state)
    thread.daemon = True
    thread.start()

    try:
        _wait_for_runtime(state)

        # warmup
        time.sleep(warmup_s)

        # collect snapshots
        snapshots = []
        deadline = time.perf_counter() + sample_s
        while time.perf_counter() < deadline:
            with state.lock:
                dbg = dict(getattr(state, "debug_info", {}) or {})
                perf = dict(dbg.get("runtime_perf", {}) or {})
            if perf and perf.get("window_loops", 0) > 0:
                snapshots.append(dict(perf))
            time.sleep(poll_s)

        return snapshots
    finally:
        with state.lock:
            state.mode = "quit"
        thread.join(timeout=5.0)


def aggregate_stage_timings(snapshots: list[dict]) -> dict:
    """Merge runtime_perf snapshots into mean stage timings."""
    if not snapshots:
        return {}

    all_stage_keys = set()
    for snap in snapshots:
        stage_map = snap.get("stage_avg_ms", {})
        all_stage_keys.update(stage_map.keys())

    stage_means_ms = {}
    stage_stds_ms = {}
    for key in sorted(all_stage_keys):
        vals = [float(s.get("stage_avg_ms", {}).get(key, 0.0)) for s in snapshots]
        stage_means_ms[key] = _safe_mean(vals)
        stage_stds_ms[key] = float(statistics.stdev(vals)) if len(vals) > 1 else 0.0

    scalar_keys = [
        "loop_rate_hz", "avg_loop_ms", "sim_seconds_per_wall_second",
        "compute_utilization_pct", "sleep_share_pct",
    ]
    scalars = {}
    for sk in scalar_keys:
        vals = [float(s.get(sk, 0.0)) for s in snapshots]
        scalars[sk] = _safe_mean(vals)

    stage_share_means = {}
    for key in sorted(all_stage_keys):
        vals = [float(s.get("stage_share_pct", {}).get(key, 0.0)) for s in snapshots]
        stage_share_means[key] = _safe_mean(vals)

    return {
        "stage_means_ms": stage_means_ms,
        "stage_stds_ms": stage_stds_ms,
        "stage_share_pct": stage_share_means,
        **scalars,
    }


# ─────────────────────────────────────────────────────────────────────────
#  4) cProfile instrumented run
# ─────────────────────────────────────────────────────────────────────────
def run_cprofile(xml_rel: str, duration_s: float = 10.0) -> cProfile.Profile:
    """Profile the physics loop using cProfile for call-level data."""
    state = _build_shared_state(xml_rel)

    profiler = cProfile.Profile()
    thread = PhysicsThread(state)
    thread.daemon = True

    # We profile from the main thread's perspective: start thread, sleep, stop
    profiler.enable()
    thread.start()
    try:
        _wait_for_runtime(state)
        time.sleep(duration_s)
    finally:
        with state.lock:
            state.mode = "quit"
        thread.join(timeout=5.0)
        profiler.disable()

    return profiler


# ─────────────────────────────────────────────────────────────────────────
#  5) pyinstrument instrumented run
# ─────────────────────────────────────────────────────────────────────────
def run_pyinstrument(xml_rel: str, duration_s: float = 10.0) -> str:
    """Profile using pyinstrument and return HTML output."""
    import pyinstrument

    state = _build_shared_state(xml_rel)

    profiler = pyinstrument.Profiler()
    thread = PhysicsThread(state)
    thread.daemon = True

    profiler.start()
    thread.start()
    try:
        _wait_for_runtime(state)
        time.sleep(duration_s)
    finally:
        with state.lock:
            state.mode = "quit"
        thread.join(timeout=5.0)
        profiler.stop()

    return profiler.output_html()


# ─────────────────────────────────────────────────────────────────────────
#  6) Flame graph SVG generation from cProfile
# ─────────────────────────────────────────────────────────────────────────
def _build_flame_lines(stats: pstats.Stats) -> list[str]:
    """Convert cProfile stats into Brendan Gregg folded-stack format."""
    lines = []
    # stats.stats: {(file, line, func): (cc, nc, tt, ct, callers)}
    # callers: {(file, line, func): (cc, nc, tt, ct)}
    raw = stats.stats
    for (file, line, func_name), (cc, nc, tt, ct, callers) in raw.items():
        func_label = f"{os.path.basename(file)}:{func_name}"
        if callers:
            for (cfile, cline, cfunc), caller_data in callers.items():
                caller_label = f"{os.path.basename(cfile)}:{cfunc}"
                # Use tottime in microseconds for sample count
                weight = int(max(1, caller_data[2] * 1_000_000))
                lines.append(f"{caller_label};{func_label} {weight}")
        else:
            weight = int(max(1, tt * 1_000_000))
            lines.append(f"{func_label} {weight}")
    return lines


def _generate_flame_svg(folded_lines: list[str], title: str = "OPT Runtime Flame Graph") -> str:
    """Generate a flame graph SVG from folded stack lines.

    Implements a simplified Brendan Gregg-style flame graph renderer
    entirely in Python (no Perl dependency).
    """
    # Parse folded stacks into a tree
    root: dict = {"name": "all", "value": 0, "children": {}}

    for line in folded_lines:
        parts = line.rsplit(" ", 1)
        if len(parts) != 2:
            continue
        stack_str, count_str = parts
        try:
            count = int(count_str)
        except ValueError:
            continue
        frames = stack_str.split(";")
        node = root
        node["value"] += count
        for frame in frames:
            if frame not in node["children"]:
                node["children"][frame] = {"name": frame, "value": 0, "children": {}}
            node = node["children"][frame]
            node["value"] += count

    # Flatten tree into rectangles
    rects: list[dict] = []
    total = max(1, root["value"])

    def _flatten(node, depth, x_offset, total_w):
        w = (node["value"] / total) * total_w
        if w < 0.5:
            return
        rects.append({
            "x": x_offset, "y": depth, "w": w, "name": node["name"],
            "value": node["value"], "pct": 100.0 * node["value"] / total,
        })
        child_x = x_offset
        for child in sorted(node["children"].values(), key=lambda c: -c["value"]):
            _flatten(child, depth + 1, child_x, total_w)
            child_x += (child["value"] / total) * total_w

    canvas_w = 1200
    _flatten(root, 0, 0, canvas_w)

    max_depth = max((r["y"] for r in rects), default=0) + 1
    row_h = 18
    canvas_h = max_depth * row_h + 80

    # Color palette (warm tones)
    def _color(name: str) -> str:
        h = hash(name) & 0xFFFFFF
        r = 200 + (h % 55)
        g = 80 + ((h >> 8) % 80)
        b = 30 + ((h >> 16) % 40)
        return f"rgb({r},{g},{b})"

    svg_lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{canvas_w}" height="{canvas_h}" '
        f'viewBox="0 0 {canvas_w} {canvas_h}" font-family="monospace" font-size="11">',
        f'<rect width="100%" height="100%" fill="#f8f8f8"/>',
        f'<text x="{canvas_w//2}" y="16" text-anchor="middle" font-size="14" '
        f'font-weight="bold" fill="#333">{title}</text>',
    ]

    y_base = canvas_h - 40
    for r in rects:
        rx = r["x"]
        ry = y_base - (r["y"] + 1) * row_h
        rw = max(0.5, r["w"] - 0.5)
        label = r["name"]
        if len(label) * 7 > rw:
            label = label[: max(1, int(rw / 7))] + ".."
        tooltip = f'{r["name"]} ({r["pct"]:.1f}%, {r["value"]/1e6:.3f}s)'
        color = _color(r["name"])
        svg_lines.append(
            f'<g><title>{tooltip}</title>'
            f'<rect x="{rx:.1f}" y="{ry:.1f}" width="{rw:.1f}" height="{row_h - 1}" '
            f'fill="{color}" rx="1"/>'
        )
        if rw > 20:
            svg_lines.append(
                f'<text x="{rx + 2:.1f}" y="{ry + 13:.1f}" fill="#000" '
                f'clip-path="url(#clip)">{label}</text>'
            )
        svg_lines.append("</g>")

    svg_lines.append("</svg>")
    return "\n".join(svg_lines)


# ─────────────────────────────────────────────────────────────────────────
#  7) Matplotlib charts
# ─────────────────────────────────────────────────────────────────────────
_STAGE_COLORS = {
    "env_step": "#e74c3c",
    "observe": "#3498db",
    "controller_advance": "#2ecc71",
    "action_build": "#f39c12",
    "telemetry_publish": "#9b59b6",
    "render": "#1abc9c",
    "sleep": "#95a5a6",
    "optimization_pace": "#bdc3c7",
    "state_snapshot": "#e67e22",
    "reset_apply": "#d35400",
    "controller_refresh": "#16a085",
    "scenario_sync": "#2980b9",
    "speed_scale": "#8e44ad",
    "scenario_target_sync": "#c0392b",
    "controller_measurement_publish": "#27ae60",
    "controller_snapshot": "#f1c40f",
    "scenario_pause_check": "#7f8c8d",
    "pause_refresh": "#34495e",
}


def _stage_color(name: str) -> str:
    return _STAGE_COLORS.get(name, f"#{hash(name) % 0xFFFFFF:06x}")


def generate_bar_chart(agg: dict, out_path: Path) -> None:
    """Horizontal bar chart of mean stage durations."""
    stages = agg.get("stage_means_ms", {})
    if not stages:
        return

    # Sort by duration descending, exclude near-zero
    items = [(k, v) for k, v in sorted(stages.items(), key=lambda x: -x[1]) if v > 0.001]
    if not items:
        return

    names = [k.replace("_", " ") for k, _ in items]
    values = [v for _, v in items]
    stds = [agg.get("stage_stds_ms", {}).get(k, 0.0) for k, _ in items]
    colors = [_stage_color(k) for k, _ in items]

    fig, ax = plt.subplots(figsize=(10, max(3, len(items) * 0.5)))
    y_pos = np.arange(len(items))
    ax.barh(y_pos, values, xerr=stds, color=colors, edgecolor="white", height=0.7, capsize=3)
    ax.set_yticks(y_pos)
    ax.set_yticklabels(names, fontsize=9)
    ax.set_xlabel("Mean Duration (ms)", fontsize=10)
    ax.set_title("OPT Runtime Pipeline — Per-Stage Execution Time", fontsize=12, fontweight="bold")
    ax.invert_yaxis()
    ax.grid(axis="x", alpha=0.3)

    for i, (v, s) in enumerate(zip(values, stds)):
        ax.text(v + s + 0.02, i, f"{v:.3f} ms", va="center", fontsize=8)

    fig.tight_layout()
    fig.savefig(str(out_path), dpi=200, bbox_inches="tight")
    plt.close(fig)


def generate_pie_chart(agg: dict, out_path: Path) -> None:
    """Pie chart of stage share percentages."""
    shares = agg.get("stage_share_pct", {})
    if not shares:
        return

    items = [(k, v) for k, v in sorted(shares.items(), key=lambda x: -x[1]) if v > 0.1]
    if not items:
        return

    labels = [k.replace("_", " ") for k, _ in items]
    values = [v for _, v in items]
    colors = [_stage_color(k) for k, _ in items]

    fig, ax = plt.subplots(figsize=(8, 8))
    wedges, texts, autotexts = ax.pie(
        values, labels=None, colors=colors, autopct="%1.1f%%",
        startangle=140, pctdistance=0.8,
        wedgeprops={"edgecolor": "white", "linewidth": 1.5},
    )
    for at in autotexts:
        at.set_fontsize(8)

    ax.legend(
        wedges, labels, title="Pipeline Stages", loc="center left",
        bbox_to_anchor=(1.0, 0.5), fontsize=8,
    )
    ax.set_title("OPT Runtime — Stage Share Distribution", fontsize=12, fontweight="bold")
    fig.tight_layout()
    fig.savefig(str(out_path), dpi=200, bbox_inches="tight")
    plt.close(fig)


def generate_stacked_bar(agg: dict, out_path: Path) -> None:
    """Stacked bar showing one loop iteration breakdown."""
    stages = agg.get("stage_means_ms", {})
    if not stages:
        return

    items = [(k, v) for k, v in sorted(stages.items(), key=lambda x: -x[1]) if v > 0.001]
    if not items:
        return

    fig, ax = plt.subplots(figsize=(12, 2.5))
    left = 0.0
    for name, val in items:
        ax.barh(0, val, left=left, color=_stage_color(name), edgecolor="white", height=0.6,
                label=name.replace("_", " "))
        if val > 0.1:
            ax.text(left + val / 2, 0, f"{val:.2f}", ha="center", va="center", fontsize=7, color="white", fontweight="bold")
        left += val

    ax.set_xlim(0, left * 1.05)
    ax.set_xlabel("Execution Time (ms)", fontsize=10)
    ax.set_yticks([])
    ax.set_title("Single Loop Iteration — Stacked Stage Breakdown", fontsize=11, fontweight="bold")
    ax.legend(loc="upper right", fontsize=7, ncol=3)
    fig.tight_layout()
    fig.savefig(str(out_path), dpi=200, bbox_inches="tight")
    plt.close(fig)


def generate_cprofile_top_functions_chart(stats: pstats.Stats, out_path: Path, top_n: int = 25) -> list[dict]:
    """Bar chart of top functions by cumulative time from cProfile."""
    # Extract top functions directly from the stats dict
    func_list = []
    for (file, line, func), (cc, nc, tt, ct, callers) in sorted(
        stats.stats.items(), key=lambda x: -x[1][3]
    )[:top_n]:
        short_file = os.path.basename(file)
        func_list.append({
            "function": f"{short_file}:{func}",
            "ncalls": nc,
            "tottime_s": tt,
            "cumtime_s": ct,
        })

    if not func_list:
        return func_list

    names = [f["function"] for f in func_list]
    cum_times = [f["cumtime_s"] for f in func_list]
    tot_times = [f["tottime_s"] for f in func_list]

    fig, ax = plt.subplots(figsize=(11, max(4, len(names) * 0.35)))
    y_pos = np.arange(len(names))
    ax.barh(y_pos, cum_times, color="#e74c3c", alpha=0.7, height=0.7, label="Cumulative")
    ax.barh(y_pos, tot_times, color="#3498db", alpha=0.8, height=0.5, label="Own time")
    ax.set_yticks(y_pos)
    ax.set_yticklabels(names, fontsize=7)
    ax.set_xlabel("Time (s)", fontsize=10)
    ax.set_title(f"Top {top_n} Functions by Cumulative Time (cProfile)", fontsize=12, fontweight="bold")
    ax.invert_yaxis()
    ax.legend(fontsize=9)
    ax.grid(axis="x", alpha=0.3)
    fig.tight_layout()
    fig.savefig(str(out_path), dpi=200, bbox_inches="tight")
    plt.close(fig)
    return func_list


# ─────────────────────────────────────────────────────────────────────────
#  8) LaTeX report generation
# ─────────────────────────────────────────────────────────────────────────
def _escape_latex(text: str) -> str:
    replacements = {
        "&": r"\&", "%": r"\%", "$": r"\$", "#": r"\#",
        "_": r"\_", "{": r"\{", "}": r"\}", "~": r"\textasciitilde{}",
        "^": r"\textasciicircum{}",
    }
    for old, new in replacements.items():
        text = text.replace(old, new)
    return text


def generate_latex_report(
    agg: dict,
    top_functions: list[dict],
    xml_rel: str,
    duration_s: float,
    bar_chart_path: str,
    pie_chart_path: str,
    stacked_bar_path: str,
    cprofile_chart_path: str,
    flame_svg_path: str,
    pyinstrument_html_path: str,
) -> str:
    """Generate a complete LaTeX document for the performance report."""

    now = datetime.now().strftime("%B %d, %Y")
    stages = agg.get("stage_means_ms", {})
    stage_stds = agg.get("stage_stds_ms", {})
    shares = agg.get("stage_share_pct", {})
    loop_rate = agg.get("loop_rate_hz", 0.0)
    avg_loop = agg.get("avg_loop_ms", 0.0)
    sim_per_wall = agg.get("sim_seconds_per_wall_second", 0.0)
    compute_util = agg.get("compute_utilization_pct", 0.0)
    sleep_share = agg.get("sleep_share_pct", 0.0)

    # Build stage table rows
    stage_rows = []
    for name in sorted(stages.keys(), key=lambda k: -stages[k]):
        mean_ms = stages[name]
        std_ms = stage_stds.get(name, 0.0)
        share = shares.get(name, 0.0)
        stage_rows.append(
            f"        {_escape_latex(name)} & {mean_ms:.4f} & {std_ms:.4f} & {share:.1f}\\% \\\\"
        )
    stage_table = "\n".join(stage_rows)

    # Build top functions table rows
    func_rows = []
    for f in top_functions[:20]:
        func_rows.append(
            f"        {_escape_latex(f['function'][:55])} & {f['ncalls']} & "
            f"{f['tottime_s']:.4f} & {f['cumtime_s']:.4f} \\\\"
        )
    func_table = "\n".join(func_rows)

    # Identify bottleneck
    top_stage = max(stages, key=stages.get) if stages else "N/A"
    top_stage_ms = stages.get(top_stage, 0.0)
    top_stage_pct = shares.get(top_stage, 0.0)

    # Compute derived metrics
    total_compute_ms = sum(v for k, v in stages.items() if k not in ("sleep", "optimization_pace"))
    total_idle_ms = sum(v for k, v in stages.items() if k in ("sleep", "optimization_pace"))
    physics_ms = stages.get("env_step", 0.0)
    sensing_ms = stages.get("observe", 0.0)
    control_ms = stages.get("controller_advance", 0.0) + stages.get("controller_snapshot", 0.0)
    overhead_ms = total_compute_ms - physics_ms - sensing_ms - control_ms

    latex = textwrap.dedent(r"""
    \documentclass[11pt, a4paper]{article}

    %% ── Packages ──────────────────────────────────────────────────────────
    \usepackage[utf8]{inputenc}
    \usepackage[T1]{fontenc}
    \usepackage{lmodern}
    \usepackage[margin=2.2cm]{geometry}
    \usepackage{graphicx}
    \usepackage{booktabs}
    \usepackage{xcolor}
    \usepackage{hyperref}
    \usepackage{float}
    \usepackage{caption}
    \usepackage{subcaption}
    \usepackage{amsmath}
    \usepackage{siunitx}
    \usepackage{tikz}
    \usepackage{pgfplots}
    \usepackage{fancyhdr}
    \usepackage{tcolorbox}
    \usepackage{enumitem}
    \usepackage{multicol}

    \pgfplotsset{compat=1.18}
    \hypersetup{colorlinks=true, linkcolor=blue!60!black, urlcolor=blue!50!black}

    %% ── Header / Footer ──────────────────────────────────────────────────
    \pagestyle{fancy}
    \fancyhf{}
    \fancyhead[L]{\small OPT Performance Report}
    \fancyhead[R]{\small\thepage}
    \fancyfoot[C]{\small Generated """ + now + r"""}

    %% ── Title ─────────────────────────────────────────────────────────────
    \title{%
        \vspace{-1cm}
        {\LARGE\bfseries OPT Simulator — Performance Profile Report}\\[0.3cm]
        {\large Runtime Pipeline Flame Graph \& Stage-Level Analysis}
    }
    \author{Automated Profiling System}
    \date{""" + now + r"""}

    \begin{document}
    \maketitle
    \tableofcontents
    \newpage

    %% ══════════════════════════════════════════════════════════════════════
    \section{Executive Summary}
    %% ══════════════════════════════════════════════════════════════════════

    \begin{tcolorbox}[colback=blue!3, colframe=blue!40!black, title=Key Findings]
    \begin{itemize}[nosep]
        \item \textbf{Scenario profiled:} \texttt{""" + _escape_latex(xml_rel) + r"""}
        \item \textbf{Profiling duration:} """ + f"{duration_s:.0f}" + r"""\,s wall-clock
        \item \textbf{Loop rate:} """ + f"{loop_rate:.1f}" + r"""\,Hz (mean """ + f"{avg_loop:.2f}" + r"""\,ms per loop)
        \item \textbf{Real-time factor:} """ + f"{sim_per_wall:.2f}" + r"""$\times$ (sim-seconds per wall-second)
        \item \textbf{Compute utilization:} """ + f"{compute_util:.1f}" + r"""\%
        \item \textbf{Primary bottleneck:} \texttt{""" + _escape_latex(top_stage) + r"""} (""" + f"{top_stage_ms:.3f}" + r"""\,ms, """ + f"{top_stage_pct:.1f}" + r"""\% of loop)
    \end{itemize}
    \end{tcolorbox}

    \subsection{Runtime Architecture Overview}

    The OPT simulator executes a tight physics--control--sensing loop on a dedicated
    \texttt{PhysicsThread}. Each iteration follows this pipeline:

    \begin{enumerate}[nosep]
        \item \textbf{State snapshot} — Atomic read of UI/shared state under lock.
        \item \textbf{Reset / controller refresh} — Handle pending resets and controller-type swaps.
        \item \textbf{Scenario sync \& fidelity config} — Load scenario targets, speed scale, and fidelity profile.
        \item \textbf{Batched control loop} (1--$N$ sub-steps per frame):
            \begin{enumerate}[nosep]
                \item Observation collection (sensor read $+$ contact metrics $+$ filtering).
                \item Controller measurement publish (thread-safe force buffer).
                \item Controller advance (PID or MPC \texttt{step()}).
                \item Action build (scenario $+$ controller $+$ topology distribution).
                \item Environment step (\texttt{mujoco.mj\_step()} $\times$ \texttt{nstep}).
                \item Telemetry recording (stride-gated).
            \end{enumerate}
        \item \textbf{Rendering} — Conditional frame capture.
        \item \textbf{Idle \& pacing} — Wall-clock sleep and optimization throttling.
        \item \textbf{Performance recording} — Rolling window perf snapshot.
    \end{enumerate}

    %% ══════════════════════════════════════════════════════════════════════
    \section{Stage-Level Timing Analysis}
    %% ══════════════════════════════════════════════════════════════════════

    \subsection{Per-Stage Mean Duration}

    Table~\ref{tab:stages} reports the mean and standard deviation of each pipeline
    stage measured over multiple runtime performance windows during the profiling session.

    \begin{table}[H]
    \centering
    \caption{Per-stage execution time statistics.}
    \label{tab:stages}
    \begin{tabular}{lrrr}
        \toprule
        \textbf{Stage} & \textbf{Mean (ms)} & \textbf{Std (ms)} & \textbf{Share} \\
        \midrule
""" + stage_table + r"""
        \midrule
        \textbf{Total compute} & \textbf{""" + f"{total_compute_ms:.3f}" + r"""} & --- & --- \\
        \textbf{Total idle} & \textbf{""" + f"{total_idle_ms:.3f}" + r"""} & --- & --- \\
        \bottomrule
    \end{tabular}
    \end{table}

    \subsection{Time Budget Decomposition}

    For a clearer engineering view, we decompose the per-loop compute budget into
    four functional categories:

    \begin{table}[H]
    \centering
    \caption{Functional time budget per loop iteration.}
    \label{tab:budget}
    \begin{tabular}{lrr}
        \toprule
        \textbf{Category} & \textbf{Time (ms)} & \textbf{Share (\%)} \\
        \midrule
        Physics (\texttt{env\_step}) & """ + f"{physics_ms:.3f}" + r""" & """ + f"{100*physics_ms/max(0.001,total_compute_ms):.1f}" + r""" \\
        Sensing (\texttt{observe}) & """ + f"{sensing_ms:.3f}" + r""" & """ + f"{100*sensing_ms/max(0.001,total_compute_ms):.1f}" + r""" \\
        Control (\texttt{controller\_advance + snapshot}) & """ + f"{control_ms:.3f}" + r""" & """ + f"{100*control_ms/max(0.001,total_compute_ms):.1f}" + r""" \\
        Overhead (remaining stages) & """ + f"{overhead_ms:.3f}" + r""" & """ + f"{100*overhead_ms/max(0.001,total_compute_ms):.1f}" + r""" \\
        \midrule
        \textbf{Total compute} & \textbf{""" + f"{total_compute_ms:.3f}" + r"""} & \textbf{100.0} \\
        \bottomrule
    \end{tabular}
    \end{table}

    \subsection{Visual: Stage Duration Bar Chart}

    \begin{figure}[H]
        \centering
        \includegraphics[width=0.92\textwidth]{""" + bar_chart_path + r"""}
        \caption{Horizontal bar chart of mean per-stage execution time with standard deviation error bars.}
        \label{fig:bar}
    \end{figure}

    \subsection{Visual: Stage Share Pie Chart}

    \begin{figure}[H]
        \centering
        \includegraphics[width=0.75\textwidth]{""" + pie_chart_path + r"""}
        \caption{Pie chart showing the percentage share of each pipeline stage within a single loop iteration.}
        \label{fig:pie}
    \end{figure}

    \subsection{Visual: Stacked Loop Breakdown}

    \begin{figure}[H]
        \centering
        \includegraphics[width=0.95\textwidth]{""" + stacked_bar_path + r"""}
        \caption{Stacked horizontal bar showing one representative loop iteration decomposed into stages.}
        \label{fig:stacked}
    \end{figure}

    %% ══════════════════════════════════════════════════════════════════════
    \section{Flame Graph}
    %% ══════════════════════════════════════════════════════════════════════

    The flame graph below visualizes the hierarchical call tree weighted by execution time.
    Each horizontal bar represents a function; wider bars indicate more time spent.
    The $y$-axis represents call depth (callers at the bottom, callees stacked above).

    \begin{figure}[H]
        \centering
        \fbox{\includegraphics[width=0.95\textwidth]{""" + flame_svg_path + r"""}}
        \caption{Flame graph of the OPT runtime pipeline generated from cProfile data.
        Hover over bars in the SVG version for exact timing and percentages.}
        \label{fig:flame}
    \end{figure}

    \noindent The interactive pyinstrument call-tree is available as a separate HTML artifact:\\
    \texttt{""" + _escape_latex(pyinstrument_html_path) + r"""}

    %% ══════════════════════════════════════════════════════════════════════
    \section{cProfile — Top Functions}
    %% ══════════════════════════════════════════════════════════════════════

    Table~\ref{tab:cprofile} lists the top~20 functions by cumulative time from
    \texttt{cProfile}. ``Own time'' is the time spent in the function body excluding
    callees; ``cumulative'' includes all downstream calls.

    \begin{table}[H]
    \centering
    \caption{Top 20 functions by cumulative execution time (cProfile).}
    \label{tab:cprofile}
    \small
    \begin{tabular}{lrrr}
        \toprule
        \textbf{Function} & \textbf{Calls} & \textbf{Own (s)} & \textbf{Cumulative (s)} \\
        \midrule
""" + func_table + r"""
        \bottomrule
    \end{tabular}
    \end{table}

    \begin{figure}[H]
        \centering
        \includegraphics[width=0.92\textwidth]{""" + cprofile_chart_path + r"""}
        \caption{Top functions by cumulative time (red) overlaid with own time (blue).}
        \label{fig:cprofile}
    \end{figure}

    %% ══════════════════════════════════════════════════════════════════════
    \section{Performance Metrics Summary}
    %% ══════════════════════════════════════════════════════════════════════

    \begin{table}[H]
    \centering
    \caption{Aggregate runtime performance metrics.}
    \label{tab:metrics}
    \begin{tabular}{lr}
        \toprule
        \textbf{Metric} & \textbf{Value} \\
        \midrule
        Loop rate & """ + f"{loop_rate:.1f}" + r"""\,Hz \\
        Mean loop duration & """ + f"{avg_loop:.3f}" + r"""\,ms \\
        Sim-seconds per wall-second & """ + f"{sim_per_wall:.3f}" + r""" \\
        Compute utilization & """ + f"{compute_util:.1f}" + r"""\% \\
        Idle share (sleep + pacing) & """ + f"{sleep_share:.1f}" + r"""\% \\
        Physics time share & """ + f"{100*physics_ms/max(0.001,avg_loop):.1f}" + r"""\% of loop \\
        Sensing time share & """ + f"{100*sensing_ms/max(0.001,avg_loop):.1f}" + r"""\% of loop \\
        Control time share & """ + f"{100*control_ms/max(0.001,avg_loop):.1f}" + r"""\% of loop \\
        \bottomrule
    \end{tabular}
    \end{table}

    %% ══════════════════════════════════════════════════════════════════════
    \section{Interpretation \& Recommendations}
    %% ══════════════════════════════════════════════════════════════════════

    \subsection{Bottleneck Analysis}

    \begin{tcolorbox}[colback=red!3, colframe=red!50!black, title=Primary Bottleneck]
    The \texttt{""" + _escape_latex(top_stage) + r"""} stage consumes """ + f"{top_stage_pct:.1f}" + r"""\% of each
    loop iteration (""" + f"{top_stage_ms:.3f}" + r"""\,ms mean).
    """ + (r"This is expected for a physics-first simulator: MuJoCo's \texttt{mj\_step} dominates." if top_stage == "env_step" else
    r"This stage may benefit from optimization or reduced call frequency.") + r"""
    \end{tcolorbox}

    \subsection{Optimization Opportunities}

    \begin{enumerate}
        \item \textbf{Physics batching:} Increasing \texttt{nstep} per \texttt{mj\_step} call
              reduces per-step overhead at the cost of control bandwidth.
        \item \textbf{Sensor pipeline:} Contact metric computation can be expensive with many
              geom pairs. Pre-filtering via descendant body masks reduces scan cost.
        \item \textbf{Telemetry gating:} During optimization, increasing the publish stride
              reduces telemetry overhead proportionally.
        \item \textbf{Controller stride:} For MPC, the QP solve can be amortized across multiple
              physics steps via the controller update stride mechanism.
    \end{enumerate}

    \subsection{Methodology}

    \begin{itemize}[nosep]
        \item \textbf{Stage timing:} Collected from OPT's built-in \texttt{\_record\_runtime\_perf()}
              infrastructure, which accumulates per-stage wall-clock deltas over rolling
              120-loop windows.
        \item \textbf{cProfile:} Python's deterministic profiler, capturing every function
              call/return for exact call counts and cumulative time.
        \item \textbf{pyinstrument:} Statistical sampling profiler capturing the call tree
              at \SI{1}{\milli\second} intervals for a representative view of hot paths.
        \item \textbf{Flame graph:} Generated from cProfile caller/callee data converted
              to Brendan Gregg's folded-stack format.
    \end{itemize}

    %% ══════════════════════════════════════════════════════════════════════
    \section{Appendix: Environment}
    %% ══════════════════════════════════════════════════════════════════════

    \begin{table}[H]
    \centering
    \begin{tabular}{ll}
        \toprule
        \textbf{Item} & \textbf{Value} \\
        \midrule
        Python & """ + _escape_latex(sys.version.split()[0]) + r""" \\
        Platform & """ + _escape_latex(sys.platform) + r""" \\
        Date & """ + now + r""" \\
        Scenario XML & \texttt{""" + _escape_latex(xml_rel) + r"""} \\
        Profiling wall-time & """ + f"{duration_s:.0f}" + r"""\,s \\
        Controller & PID \\
        Fidelity profile & faithful \\
        \bottomrule
    \end{tabular}
    \end{table}

    \end{document}
    """).strip()

    return latex


# ─────────────────────────────────────────────────────────────────────────
#  9) Main orchestrator
# ─────────────────────────────────────────────────────────────────────────
def main():
    parser = argparse.ArgumentParser(description="OPT Performance Profiler & Report Generator")
    parser.add_argument("--xml", type=str, default=None, help="Relative XML path under data/assets/")
    parser.add_argument("--warmup", type=float, default=3.0, help="Warmup duration (s)")
    parser.add_argument("--duration", type=float, default=10.0, help="Profiling duration (s)")
    parser.add_argument("--skip-cprofile", action="store_true", help="Skip cProfile run")
    parser.add_argument("--skip-pyinstrument", action="store_true", help="Skip pyinstrument run")
    args = parser.parse_args()

    # Discover XML
    xmls = discover_xmls()
    if not xmls:
        print("ERROR: No XML scenarios found.", file=sys.stderr)
        sys.exit(1)

    xml_rel = args.xml or xmls[0]
    print(f"=== OPT Performance Profiler ===")
    print(f"Scenario: {xml_rel}")
    print(f"Duration: {args.duration}s (warmup: {args.warmup}s)")
    print(f"Output:   {OUTPUT_DIR}")
    print()

    # ── Stage 1: Built-in stage timings ──────────────────────────────────
    print("[1/5] Collecting stage-level timings...")
    snapshots = collect_stage_timings(xml_rel, warmup_s=args.warmup, sample_s=args.duration)
    agg = aggregate_stage_timings(snapshots)
    print(f"      Collected {len(snapshots)} perf snapshots.")

    # Save raw JSON
    json_path = OUTPUT_DIR / "stage_timings.json"
    with open(json_path, "w") as f:
        json.dump({"xml": xml_rel, "snapshots": snapshots, "aggregate": agg}, f, indent=2)
    print(f"      Saved: {json_path}")

    # ── Stage 2: Charts ──────────────────────────────────────────────────
    print("[2/5] Generating charts...")
    bar_path = OUTPUT_DIR / "stage_bar_chart.png"
    pie_path = OUTPUT_DIR / "stage_pie_chart.png"
    stacked_path = OUTPUT_DIR / "stage_stacked_bar.png"
    generate_bar_chart(agg, bar_path)
    generate_pie_chart(agg, pie_path)
    generate_stacked_bar(agg, stacked_path)
    print(f"      Saved: bar, pie, stacked charts.")

    # ── Stage 3: cProfile ────────────────────────────────────────────────
    top_functions = []
    cprofile_chart_path_str = "cprofile_top_functions.png"
    if not args.skip_cprofile:
        print("[3/5] Running cProfile instrumented session...")
        profiler = run_cprofile(xml_rel, duration_s=args.duration)

        # Create Stats with stream redirected to avoid stdout pollution
        sio = io.StringIO()
        stats = pstats.Stats(profiler, stream=sio)
        stats.sort_stats("cumulative")
        stats.print_stats(50)
        cprofile_text_path = OUTPUT_DIR / "cprofile_stats.txt"
        with open(cprofile_text_path, "w") as f:
            f.write(sio.getvalue())
        print(f"      Saved: {cprofile_text_path}")

        # Chart
        cprofile_chart_path = OUTPUT_DIR / cprofile_chart_path_str
        top_functions = generate_cprofile_top_functions_chart(stats, cprofile_chart_path)

        # Flame graph
        print("[4/5] Generating flame graph SVG...")
        folded = _build_flame_lines(stats)
        flame_svg = _generate_flame_svg(folded)
        flame_svg_path = OUTPUT_DIR / "flamegraph.svg"
        with open(flame_svg_path, "w") as f:
            f.write(flame_svg)
        print(f"      Saved: {flame_svg_path}")

        # Also save folded stacks for external tools
        folded_path = OUTPUT_DIR / "flamegraph_folded.txt"
        with open(folded_path, "w") as f:
            f.write("\n".join(folded))
        print(f"      Saved: {folded_path}")
    else:
        print("[3/5] Skipping cProfile (--skip-cprofile)")
        print("[4/5] Skipping flame graph (depends on cProfile)")
        flame_svg_path = OUTPUT_DIR / "flamegraph.svg"

    # ── Stage 4: pyinstrument ────────────────────────────────────────────
    pyinstrument_html_path = OUTPUT_DIR / "pyinstrument_calltree.html"
    if not args.skip_pyinstrument:
        print("[5/5] Running pyinstrument session...")
        html = run_pyinstrument(xml_rel, duration_s=args.duration)
        with open(pyinstrument_html_path, "w") as f:
            f.write(html)
        print(f"      Saved: {pyinstrument_html_path}")
    else:
        print("[5/5] Skipping pyinstrument (--skip-pyinstrument)")

    # ── Stage 5: LaTeX report ────────────────────────────────────────────
    print("\nGenerating LaTeX report...")
    latex = generate_latex_report(
        agg=agg,
        top_functions=top_functions,
        xml_rel=xml_rel,
        duration_s=args.duration,
        bar_chart_path="stage_bar_chart.png",
        pie_chart_path="stage_pie_chart.png",
        stacked_bar_path="stage_stacked_bar.png",
        cprofile_chart_path=cprofile_chart_path_str,
        flame_svg_path="flamegraph.svg",
        pyinstrument_html_path=str(pyinstrument_html_path.name),
    )
    tex_path = OUTPUT_DIR / "opt_performance_report.tex"
    with open(tex_path, "w") as f:
        f.write(latex)
    print(f"Saved: {tex_path}")

    print(f"\n=== Done ===")
    print(f"All artifacts in: {OUTPUT_DIR}")
    print(f"  - opt_performance_report.tex  (upload to Overleaf)")
    print(f"  - stage_bar_chart.png")
    print(f"  - stage_pie_chart.png")
    print(f"  - stage_stacked_bar.png")
    print(f"  - flamegraph.svg")
    print(f"  - cprofile_top_functions.png")
    print(f"  - pyinstrument_calltree.html")
    print(f"  - stage_timings.json")
    print(f"  - flamegraph_folded.txt")
    print(f"\nTo compile LaTeX locally: cd {OUTPUT_DIR} && pdflatex opt_performance_report.tex")
    print(f"Or upload all files in {OUTPUT_DIR} to Overleaf.")


if __name__ == "__main__":
    main()
