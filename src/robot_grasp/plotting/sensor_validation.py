"""Sensor validation plotting utilities for empirical and simulated comparisons."""

import os
import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt

import plotly.graph_objects as go
from plotly.subplots import make_subplots


def _save_and_open(filepath):
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    print(f"Graph saved to '{filepath}'. Opening image...\n")
    os.system(f"open {filepath}")


def plot_empirical_validation(
    real_times,
    real_forces,
    log_times,
    log_mujoco_forces,
    real_measurements,
    log_simulated_adc,
    save_path,
):
    """Plot empirical-vs-simulated force and sensor-readout validation figures."""

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(10, 8))

    ax1.plot(real_times, real_forces, label="Empirical Target Force", color="black", linewidth=2, linestyle="--")
    ax1.plot(log_times, log_mujoco_forces, label="MuJoCo Collision Force", color="blue", alpha=0.7)
    ax1.set_title("Force Tracking: Empirical Target vs. Simulation")
    ax1.set_ylabel("Force (N)")
    ax1.legend()
    ax1.grid(True, alpha=0.3)

    ax2.plot(real_times, real_measurements, label="Empirical Sensor Data", color="black", linewidth=2)
    ax2.scatter(
        log_times[::10],
        log_simulated_adc[::10],
        label="Simulated Sensor Output",
        color="red",
        s=5,
        alpha=0.5,
    )
    ax2.set_title("Sensor Output Validation: Empirical vs. Simulation")
    ax2.set_xlabel("Time (s)")
    ax2.set_ylabel("Reading (ADC)")
    ax2.legend()
    ax2.grid(True, alpha=0.3)

    plt.tight_layout()
    plt.savefig(save_path)
    plt.close(fig)
    _save_and_open(save_path)


def plot_ramp_validation(history_time, history_cmd_force, history_ideal_force, history_adc, save_path):
    """Plot ramp-force profile validation results and modeled sensor response."""

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(10, 8), sharex=True)

    for ax in [ax1, ax2]:
        ax.axvspan(0, 1.0, color="gray", alpha=0.1, label="Approach")
        ax.axvspan(1.0, 4.0, color="red", alpha=0.1, label="Ramp Up")
        ax.axvspan(4.0, 5.0, color="orange", alpha=0.1, label="Hold")
        ax.axvspan(5.0, 6.0, color="green", alpha=0.1, label="Release")

    ax1.plot(history_time, history_cmd_force, label="Commanded Force (N)", color="black", linestyle=":")
    ax1.plot(history_time, history_ideal_force, label="Measured Collision Force (N)", color="blue", linewidth=2)
    ax1.set_title("Force Tracking: Commanded vs. Actual Collision")
    ax1.set_ylabel("Force (N)")
    ax1.grid(True, alpha=0.3)
    ax1.legend(loc="upper left")

    ax2.plot(history_time, history_adc, label="Simulated Output (ADC)", color="purple", linewidth=2)
    ax2.set_title("Sensor Model Response to Dynamic Load")
    ax2.set_xlabel("Time (s)")
    ax2.set_ylabel("Reading (ADC)")
    ax2.grid(True, alpha=0.3)
    ax2.legend(loc="upper left")

    plt.tight_layout()
    plt.savefig(save_path)
    plt.close(fig)
    _save_and_open(save_path)


def plot_regression_comparison(
    sensor_name,
    channel,
    real_times,
    real_forces,
    log_times,
    log_mujoco_forces,
    real_measurements,
    cleaned_measurements,
    model_outputs,
    save_path,
):
    """Create interactive regression-method comparison plots for one sensor channel."""

    fig = make_subplots(
        rows=2,
        cols=1,
        shared_xaxes=True,
        vertical_spacing=0.08,
        subplot_titles=(
            f"Physics Layer ({sensor_name})",
            f"Regression Method Comparison ({sensor_name})",
        ),
    )

    fig.add_trace(
        go.Scatter(
            x=real_times,
            y=real_forces,
            name="Empirical Target Force",
            line=dict(color="black", dash="dash", width=2),
        ),
        row=1,
        col=1,
    )
    fig.add_trace(
        go.Scatter(
            x=log_times,
            y=log_mujoco_forces,
            name="MuJoCo Collision Force",
            line=dict(color="blue", width=2),
        ),
        row=1,
        col=1,
    )

    fig.add_trace(
        go.Scatter(
            x=real_times,
            y=real_measurements,
            name="Ground Truth (Raw)",
            line=dict(color="rgba(150, 150, 150, 0.4)", width=3),
        ),
        row=2,
        col=1,
    )
    fig.add_trace(
        go.Scatter(
            x=real_times,
            y=cleaned_measurements,
            name="Ground Truth (Cleaned SG)",
            line=dict(color="black", width=3),
        ),
        row=2,
        col=1,
    )

    plotly_colors = ["#2ca02c", "#ff7f0e", "#9467bd", "#d62728", "#1f77b4", "#e377c2"]

    for idx, (label, output_data) in enumerate(model_outputs.items()):
        is_best = "Cleaned" in label
        fig.add_trace(
            go.Scatter(
                x=log_times,
                y=output_data,
                name=label,
                line=dict(
                    color=plotly_colors[idx % len(plotly_colors)],
                    width=3 if is_best else 2,
                    dash="solid" if is_best else "dashdot",
                ),
            ),
            row=2,
            col=1,
        )

    fig.update_layout(
        title=f"Sim2Real Validation: {sensor_name} (Channel {channel})",
        height=900,
        hovermode="x unified",
        template="plotly_white",
        legend=dict(orientation="v", yanchor="top", y=0.5, xanchor="left", x=1.02),
    )
    fig.update_yaxes(title_text="Force (N)", row=1, col=1)
    fig.update_yaxes(title_text="Reading (ADC)", row=2, col=1)
    fig.update_xaxes(title_text="Time (s)", row=2, col=1)

    fig.write_html(save_path)
    _save_and_open(save_path)


def plot_fingertip_benchmark(results, traces, save_path):
    """Create interactive benchmark dashboard for cross-fingertip comparison."""

    if not results:
        return

    ranked = sorted(results, key=lambda item: float(item.quality_score), reverse=True)
    families = [str(item.family) for item in ranked]

    quality = [float(item.quality_score) for item in ranked]
    sensitivity = [float(item.force_sensitivity_adc_per_n) for item in ranked]
    rmse = [float(item.force_inference_rmse_n) for item in ranked]
    multimodal = [float(item.multimodal_index) for item in ranked]

    fig = make_subplots(
        rows=2,
        cols=2,
        subplot_titles=(
            "Overall Quality Score",
            "Sensitivity vs Inference Error",
            "Multimodal Capacity",
            "Orientation Response Curves",
        ),
        specs=[[{"type": "bar"}, {"type": "xy"}], [{"type": "bar"}, {"type": "xy"}]],
    )

    fig.add_trace(
        go.Bar(
            x=families,
            y=quality,
            name="Quality Score",
            marker=dict(color="#0b7285"),
        ),
        row=1,
        col=1,
    )

    fig.add_trace(
        go.Scatter(
            x=sensitivity,
            y=rmse,
            mode="markers+text",
            text=families,
            textposition="top center",
            name="Sensitivity vs RMSE",
            marker=dict(
                size=10,
                color=quality,
                colorscale="Viridis",
                colorbar=dict(title="Quality", x=0.96),
                showscale=True,
            ),
        ),
        row=1,
        col=2,
    )

    fig.add_trace(
        go.Bar(
            x=families,
            y=multimodal,
            name="Multimodal Index",
            marker=dict(color="#2b8a3e"),
        ),
        row=2,
        col=1,
    )

    palette = ["#b02a37", "#1c7ed6", "#e67700", "#2f9e44", "#7048e8", "#0b7285", "#5c940d"]
    for idx, fam in enumerate(families):
        family_traces = traces.get(fam, {})
        if not family_traces:
            continue

        for mode in ("normal", "bent", "straight"):
            mode_trace = family_traces.get(mode)
            if not mode_trace:
                continue
            x = mode_trace.get("force_n", [])
            y = mode_trace.get("reading_adc", [])
            if not x or not y:
                continue

            dash = "solid" if mode == "normal" else ("dash" if mode == "bent" else "dot")
            fig.add_trace(
                go.Scatter(
                    x=x,
                    y=y,
                    mode="lines",
                    name=f"{fam}-{mode}",
                    line=dict(color=palette[idx % len(palette)], width=2, dash=dash),
                    opacity=float(np.clip(0.95 - (0.03 * idx), 0.35, 0.95)),
                ),
                row=2,
                col=2,
            )

    fig.update_layout(
        title="Automated Fingertip Benchmark Dashboard",
        height=980,
        template="plotly_white",
        hovermode="closest",
        legend=dict(orientation="h", yanchor="bottom", y=-0.08, xanchor="left", x=0.0),
    )

    fig.update_yaxes(title_text="Score [0, 1]", row=1, col=1)
    fig.update_xaxes(title_text="Fingertip Family", row=1, col=1)
    fig.update_xaxes(title_text="Sensitivity (ADC/N)", row=1, col=2)
    fig.update_yaxes(title_text="RMSE (N)", row=1, col=2)
    fig.update_yaxes(title_text="Index", row=2, col=1)
    fig.update_xaxes(title_text="Fingertip Family", row=2, col=1)
    fig.update_xaxes(title_text="Applied Force (N)", row=2, col=2)
    fig.update_yaxes(title_text="Simulated Reading (ADC)", row=2, col=2)

    fig.write_html(save_path)
    _save_and_open(save_path)
