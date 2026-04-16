"""Chart generation for profiling reports.

Role in runtime architecture:
    Pure visualisation module — takes typed data dicts and output Paths,
    generates PNG charts via matplotlib.  No business logic.
Key collaborators:
    - profile_unified.py (calls chart functions after measurement)
    - _report_generator.py (references generated chart files)
Invariants and safety constraints:
    - All functions are side-effect-free beyond writing to the output path.
    - matplotlib Agg backend used for headless rendering.
"""
from __future__ import annotations

import os
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import numpy as np


# ── Stage colour palette ──────────────────────────────────────────────────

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


# ── Stage breakdown charts ────────────────────────────────────────────────

def generate_bar_chart(agg: dict, out_path: Path) -> None:
    """Horizontal bar chart of per-stage execution time."""
    stages = agg.get("stage_means_ms", {})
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
    ax.set_title("OPT Runtime — Per-Stage Execution Time", fontsize=12, fontweight="bold")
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
    ax.set_title("OPT Runtime — Stage Share", fontsize=12, fontweight="bold")
    fig.tight_layout()
    fig.savefig(str(out_path), dpi=200, bbox_inches="tight")
    plt.close(fig)


def generate_stacked_bar(agg: dict, out_path: Path) -> None:
    """Single stacked horizontal bar of all stages."""
    stages = agg.get("stage_means_ms", {})
    items = [(k, v) for k, v in sorted(stages.items(), key=lambda x: -x[1]) if v > 0.001]
    if not items:
        return

    fig, ax = plt.subplots(figsize=(12, 2.5))
    left = 0.0
    for name, val in items:
        ax.barh(
            0, val, left=left, color=_stage_color(name), edgecolor="white",
            height=0.6, label=name.replace("_", " "),
        )
        if val > 0.1:
            ax.text(
                left + val / 2, 0, f"{val:.2f}", ha="center", va="center",
                fontsize=7, color="white", fontweight="bold",
            )
        left += val
    ax.set_xlim(0, left * 1.05)
    ax.set_xlabel("Execution Time (ms)", fontsize=10)
    ax.set_yticks([])
    ax.set_title("Single Loop — Stacked Stage Breakdown", fontsize=11, fontweight="bold")
    ax.legend(loc="upper right", fontsize=7, ncol=3)
    fig.tight_layout()
    fig.savefig(str(out_path), dpi=200, bbox_inches="tight")
    plt.close(fig)


# ── cProfile chart ────────────────────────────────────────────────────────

def generate_cprofile_chart(stats, out_path: Path, top_n: int = 25) -> list[dict]:
    """Bar chart of top cProfile functions by cumulative time."""
    import pstats

    func_list = []
    for (file, line, func), (cc, nc, tt, ct, callers) in sorted(
        stats.stats.items(), key=lambda x: -x[1][3]
    )[:top_n]:
        func_list.append({
            "function": f"{os.path.basename(file)}:{func}",
            "ncalls": nc, "tottime_s": tt, "cumtime_s": ct,
        })
    if not func_list:
        return func_list

    names = [f["function"] for f in func_list]
    cum = [f["cumtime_s"] for f in func_list]
    own = [f["tottime_s"] for f in func_list]

    fig, ax = plt.subplots(figsize=(11, max(4, len(names) * 0.35)))
    y_pos = np.arange(len(names))
    ax.barh(y_pos, cum, color="#e74c3c", alpha=0.7, height=0.7, label="Cumulative")
    ax.barh(y_pos, own, color="#3498db", alpha=0.8, height=0.5, label="Own time")
    ax.set_yticks(y_pos)
    ax.set_yticklabels(names, fontsize=7)
    ax.set_xlabel("Time (s)", fontsize=10)
    ax.set_title(f"Top {top_n} Functions (cProfile)", fontsize=12, fontweight="bold")
    ax.invert_yaxis()
    ax.legend(fontsize=9)
    ax.grid(axis="x", alpha=0.3)
    fig.tight_layout()
    fig.savefig(str(out_path), dpi=200, bbox_inches="tight")
    plt.close(fig)
    return func_list


# ── Comparison chart ──────────────────────────────────────────────────────

def generate_comparison_chart(results: dict, out_path: Path) -> None:
    """Bar chart comparing headless vs UI-coupled vs DearPyGUI loop rates."""
    labels = []
    loop_rates = []
    sim_per_wall = []

    for key in ("headless", "ui_coupling_materialize", "dearpygui_live"):
        entry = results.get(key)
        if entry is None:
            continue
        agg = entry.get("aggregate", entry)
        labels.append(key.replace("_", " ").title())
        loop_rates.append(float(agg.get("loop_rate_hz", 0.0)))
        sim_per_wall.append(float(agg.get("sim_seconds_per_wall_second", 0.0)))

    if not labels:
        return

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4))
    palette = ["#2ecc71", "#3498db", "#e74c3c"]
    x = np.arange(len(labels))

    ax1.bar(x, loop_rates, color=palette[:len(labels)], edgecolor="white")
    ax1.set_xticks(x)
    ax1.set_xticklabels(labels, fontsize=9)
    ax1.set_ylabel("Loop Rate (Hz)")
    ax1.set_title("Physics Loop Rate by Mode", fontweight="bold")
    for i, v in enumerate(loop_rates):
        ax1.text(i, v + max(loop_rates) * 0.02, f"{v:.0f}", ha="center", fontsize=9)

    ax2.bar(x, sim_per_wall, color=palette[:len(labels)], edgecolor="white")
    ax2.set_xticks(x)
    ax2.set_xticklabels(labels, fontsize=9)
    ax2.set_ylabel("Sim/Wall Ratio")
    ax2.set_title("Simulation Throughput by Mode", fontweight="bold")
    for i, v in enumerate(sim_per_wall):
        ax2.text(i, v + max(sim_per_wall) * 0.02, f"{v:.2f}", ha="center", fontsize=9)

    fig.tight_layout()
    fig.savefig(str(out_path), dpi=200, bbox_inches="tight")
    plt.close(fig)


# ── New charts ────────────────────────────────────────────────────────────

def generate_scaling_curve(scale_results: list[dict], out_path: Path) -> None:
    """Line plot of sim/wall ratio vs speed scale with saturation annotation."""
    if not scale_results:
        return

    scales = [float(r.get("speed_scale", 0.0)) for r in scale_results]
    sim_wall = [float(r.get("avg_sim_seconds_per_wall_second", r.get("avg_sim_per_wall", 0.0))) for r in scale_results]
    compute = [float(r.get("avg_compute_utilization_pct", r.get("avg_compute_util_pct", 0.0))) for r in scale_results]

    fig, ax1 = plt.subplots(figsize=(10, 5))
    ax1.plot(scales, sim_wall, "o-", color="#2ecc71", linewidth=2, markersize=6, label="Sim/Wall ratio")
    ax1.set_xlabel("Speed Scale", fontsize=11)
    ax1.set_ylabel("Sim Seconds / Wall Second", fontsize=11, color="#2ecc71")
    ax1.tick_params(axis="y", labelcolor="#2ecc71")
    ax1.grid(alpha=0.3)

    # Find saturation point (where gain drops below 4%)
    sat_idx = 0
    for i in range(1, len(sim_wall)):
        if sim_wall[i - 1] > 0:
            gain = (sim_wall[i] - sim_wall[i - 1]) / sim_wall[i - 1] * 100
            if gain < 4.0:
                sat_idx = i - 1
                break
        sat_idx = i

    if sat_idx < len(scales):
        ax1.axvline(x=scales[sat_idx], color="#e74c3c", linestyle="--", alpha=0.7)
        ax1.annotate(
            f"Saturation ~{scales[sat_idx]:.0f}x",
            xy=(scales[sat_idx], sim_wall[sat_idx]),
            xytext=(scales[sat_idx] + 1, sim_wall[sat_idx] * 0.9),
            fontsize=9, color="#e74c3c",
            arrowprops=dict(arrowstyle="->", color="#e74c3c"),
        )

    ax2 = ax1.twinx()
    ax2.plot(scales, compute, "s--", color="#3498db", alpha=0.7, markersize=5, label="CPU Util %")
    ax2.set_ylabel("Compute Utilisation %", fontsize=11, color="#3498db")
    ax2.tick_params(axis="y", labelcolor="#3498db")

    ax1.set_title("Speed-Scale Throughput Curve", fontsize=13, fontweight="bold")
    lines1, labels1 = ax1.get_legend_handles_labels()
    lines2, labels2 = ax2.get_legend_handles_labels()
    ax1.legend(lines1 + lines2, labels1 + labels2, loc="upper left", fontsize=9)

    fig.tight_layout()
    fig.savefig(str(out_path), dpi=200, bbox_inches="tight")
    plt.close(fig)


def generate_memory_chart(mem_data: dict, out_path: Path) -> None:
    """RSS over time with GC collection summary."""
    samples = mem_data.get("rss_samples_mb", [])
    if not samples:
        return

    fig, ax = plt.subplots(figsize=(10, 4))
    x = np.linspace(0, float(mem_data.get("sample_s", len(samples) * 0.1)), len(samples))
    ax.plot(x, samples, color="#9b59b6", linewidth=1.5)
    ax.axhline(y=mem_data.get("rss_baseline_mb", 0), color="#95a5a6", linestyle="--", label="Baseline")
    ax.fill_between(x, mem_data.get("rss_baseline_mb", 0), samples, alpha=0.15, color="#9b59b6")
    ax.set_xlabel("Time (s)", fontsize=10)
    ax.set_ylabel("RSS (MB)", fontsize=10)
    ax.set_title(
        f"Memory Profile — Peak {mem_data.get('rss_peak_mb', 0):.1f} MB "
        f"(+{mem_data.get('rss_delta_mb', 0):.1f} MB), "
        f"GC {mem_data.get('gc_frequency_per_s', 0):.1f}/s",
        fontsize=11, fontweight="bold",
    )
    ax.legend(fontsize=9)
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(str(out_path), dpi=200, bbox_inches="tight")
    plt.close(fig)


def generate_sensor_comparison_chart(sensor_data: dict, out_path: Path) -> None:
    """Grouped bar chart comparing sensor families."""
    per_family = sensor_data.get("per_family", {})
    if not per_family:
        return

    families = list(per_family.keys())
    observe_ms = [per_family[f]["observe_ms"] for f in families]
    loop_hz = [per_family[f]["loop_rate_hz"] for f in families]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4))
    palette = ["#2ecc71", "#3498db", "#e74c3c", "#f39c12"]
    x = np.arange(len(families))

    ax1.bar(x, observe_ms, color=palette[:len(families)], edgecolor="white")
    ax1.set_xticks(x)
    ax1.set_xticklabels(families, fontsize=10)
    ax1.set_ylabel("Observe Stage (ms)")
    ax1.set_title("Sensor Observe Cost by Family", fontweight="bold")
    for i, v in enumerate(observe_ms):
        ax1.text(i, v + max(observe_ms) * 0.02, f"{v:.3f}", ha="center", fontsize=9)

    ax2.bar(x, loop_hz, color=palette[:len(families)], edgecolor="white")
    ax2.set_xticks(x)
    ax2.set_xticklabels(families, fontsize=10)
    ax2.set_ylabel("Loop Rate (Hz)")
    ax2.set_title("Loop Rate by Sensor Family", fontweight="bold")
    for i, v in enumerate(loop_hz):
        ax2.text(i, v + max(loop_hz) * 0.02, f"{v:.0f}", ha="center", fontsize=9)

    fig.tight_layout()
    fig.savefig(str(out_path), dpi=200, bbox_inches="tight")
    plt.close(fig)


def generate_controller_comparison_chart(ctrl_data: dict, out_path: Path) -> None:
    """Grouped bar chart comparing PID vs MPC controllers."""
    pid = ctrl_data.get("pid", {})
    mpc = ctrl_data.get("mpc", {})
    if not pid or not mpc:
        return

    labels = ["PID", "MPC"]
    advance_ms = [pid["controller_advance_ms"], mpc["controller_advance_ms"]]
    loop_hz = [pid["loop_rate_hz"], mpc["loop_rate_hz"]]
    overhead = ctrl_data.get("overhead_factor", 0.0)

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4))

    ax1.bar(labels, advance_ms, color=["#2ecc71", "#e74c3c"], edgecolor="white")
    ax1.set_ylabel("Controller Advance (ms)")
    ax1.set_title(
        f"Controller Advance Cost (MPC {overhead:.1f}x PID)",
        fontweight="bold",
    )
    for i, v in enumerate(advance_ms):
        ax1.text(i, v + max(advance_ms) * 0.02, f"{v:.3f}", ha="center", fontsize=10)

    ax2.bar(labels, loop_hz, color=["#2ecc71", "#e74c3c"], edgecolor="white")
    ax2.set_ylabel("Loop Rate (Hz)")
    ax2.set_title("Loop Rate by Controller", fontweight="bold")
    for i, v in enumerate(loop_hz):
        ax2.text(i, v + max(loop_hz) * 0.02, f"{v:.0f}", ha="center", fontsize=10)

    fig.tight_layout()
    fig.savefig(str(out_path), dpi=200, bbox_inches="tight")
    plt.close(fig)
