"""Controller diagnostic plotting utilities for benchmark analysis."""

import os
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt


def _save_and_open(filepath):
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    print(f"Graph saved to '{filepath}'. Opening image...\n")
    os.system(f"open {filepath}")


def plot_benchmark_lift(
    history_time,
    history_tactile_left,
    history_tactile_right,
    history_torque_left,
    history_torque_right,
    history_ideal_f,
    history_meas_f,
    history_target_f,
    save_path,
):
    """Plot lift benchmark force/tactile/torque diagnostics and save artifact."""

    fig, (ax1, ax2, ax3) = plt.subplots(3, 1, figsize=(10, 10), sharex=True)

    for ax in [ax1, ax2, ax3]:
        ax.axvspan(0, 1.0, color="gray", alpha=0.1, label="Lower" if ax == ax1 else "")
        ax.axvspan(1.0, 2.5, color="green", alpha=0.1, label="Pinch" if ax == ax1 else "")
        ax.axvspan(2.5, 4.5, color="blue", alpha=0.1, label="Lift" if ax == ax1 else "")
        ax.axvspan(4.5, 6.0, color="gray", alpha=0.1)
        ax.axvspan(6.0, 7.0, color="red", alpha=0.1, label="Release" if ax == ax1 else "")

    ax1.plot(history_time, history_target_f, label="Commanded Target (N)", color="black", linestyle="--")
    ax1.plot(history_time, history_ideal_f, label="Ideal Raw Force (N)", color="purple", alpha=0.7)
    ax1.plot(history_time, history_meas_f, label="Measured Conv Force (N)", color="magenta", linestyle="-.")
    ax1.set_title("Force Tracking: Commanded vs Ideal vs Measured")
    ax1.set_ylabel("Force (N)")
    ax1.grid(True, alpha=0.3)
    ax1.legend(loc="upper right", prop={"size": 8})

    ax2.plot(history_time, history_tactile_left, label="Left Tip ADC", color="blue")
    ax2.plot(history_time, history_tactile_right, label="Right Tip ADC", color="orange")
    ax2.set_title("Tactile Sensor Response (ADC) During Pick & Place")
    ax2.set_ylabel("Reading (ADC)")
    ax2.grid(True, alpha=0.3)
    ax2.legend(loc="upper right", prop={"size": 8})

    ax3.plot(history_time, history_torque_left, label="Left Torque", color="green", linestyle="--")
    ax3.plot(history_time, history_torque_right, label="Right Torque", color="red", linestyle="--")
    ax3.set_title("Joint Torques (Nm) Over Time")
    ax3.set_xlabel("Time (s)")
    ax3.set_ylabel("Torque (Nm)")
    ax3.grid(True, alpha=0.3)
    ax3.legend(loc="upper right", prop={"size": 8})

    plt.tight_layout()
    plt.savefig(save_path)
    plt.close(fig)
    _save_and_open(save_path)


def plot_pid_components(history_time, history_p, history_i, history_d, history_total, history_error, save_path):
    """Plot PID error and component contribution timelines."""

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(10, 8), sharex=True)

    for ax in [ax1, ax2]:
        ax.axvspan(0, 1.0, color="gray", alpha=0.1, label="Lower" if ax == ax1 else "")
        ax.axvspan(1.0, 2.5, color="green", alpha=0.1, label="Pinch" if ax == ax1 else "")
        ax.axvspan(2.5, 4.5, color="blue", alpha=0.1, label="Lift" if ax == ax1 else "")
        ax.axvspan(4.5, 6.0, color="gray", alpha=0.1)
        ax.axvspan(6.0, 7.0, color="red", alpha=0.1, label="Release" if ax == ax1 else "")

    ax1.plot(history_time, history_error, label="Tracking Error (Target - Current ADC)", color="purple", linewidth=2)
    ax1.axhline(0, color="black", linewidth=1, linestyle="--")
    ax1.set_title("System State Variation (Controller Error)")
    ax1.set_ylabel("Error (ADC)")
    ax1.grid(True, alpha=0.3)
    ax1.legend(loc="upper right")

    ax2.plot(history_time, history_p, label="Proportional (P)", color="orange", alpha=0.8)
    ax2.plot(history_time, history_i, label="Integral (I)", color="green", alpha=0.8)
    ax2.plot(history_time, history_d, label="Derivative (D)", color="red", alpha=0.5)
    ax2.plot(history_time, history_total, label="Total Command", color="blue", linewidth=2)
    ax2.set_title("PID Controller Output Individual Components")
    ax2.set_xlabel("Time (s)")
    ax2.set_ylabel("Control Command Value")
    ax2.grid(True, alpha=0.3)
    ax2.legend(loc="upper right")

    plt.tight_layout()
    plt.savefig(save_path)
    plt.close(fig)
    _save_and_open(save_path)


def plot_mpc_components(history_time, history_du, history_total, history_error, save_path):
    """Plot MPC error and command component timelines."""

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(10, 8), sharex=True)

    for ax in [ax1, ax2]:
        ax.axvspan(0, 1.0, color="gray", alpha=0.1, label="Lower" if ax == ax1 else "")
        ax.axvspan(1.0, 2.5, color="green", alpha=0.1, label="Pinch" if ax == ax1 else "")
        ax.axvspan(2.5, 4.5, color="blue", alpha=0.1, label="Lift" if ax == ax1 else "")
        ax.axvspan(4.5, 6.0, color="gray", alpha=0.1)
        ax.axvspan(6.0, 7.0, color="red", alpha=0.1, label="Release" if ax == ax1 else "")

    ax1.plot(history_time, history_error, label="Tracking Error (Target - Current N)", color="purple", linewidth=2)
    ax1.axhline(0, color="black", linewidth=1, linestyle="--")
    ax1.set_title("System State Variation (MPC Force Error)")
    ax1.set_ylabel("Error (N)")
    ax1.grid(True, alpha=0.3)
    ax1.legend(loc="upper right")

    ax2.plot(history_time, history_du, label="Optimal Velocity Request (dU)", color="orange", alpha=0.8)
    ax2.plot(history_time, history_total, label="Total Output Command", color="blue", linewidth=2)
    ax2.set_title("MPC Controller Control Efforts")
    ax2.set_xlabel("Time (s)")
    ax2.set_ylabel("Control Value (Rad / Rad/s)")
    ax2.grid(True, alpha=0.3)
    ax2.legend(loc="upper right")

    plt.tight_layout()
    plt.savefig(save_path)
    plt.close(fig)
    _save_and_open(save_path)
