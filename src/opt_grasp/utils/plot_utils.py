import os
import matplotlib
matplotlib.use('Agg') 
import matplotlib.pyplot as plt

import plotly.graph_objects as go
from plotly.subplots import make_subplots

def _save_and_open(filepath):
    """Helper function to save plots and open them natively on macOS."""
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    print(f"Graph saved to '{filepath}'. Opening image...\n")
    os.system(f"open {filepath}")

def plot_empirical_validation(real_times, real_forces, log_times, log_mujoco_forces, 
                              real_measurements, log_simulated_adc, save_path):
    """Plots the empirical validation against raw MATLAB data."""
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(10, 8))

    # Dynamic validation: Commanded vs. physical response
    ax1.plot(real_times, real_forces, label='Empirical Target Force', color='black', linewidth=2, linestyle='--')
    ax1.plot(log_times, log_mujoco_forces, label='MuJoCo Collision Force', color='blue', alpha=0.7)
    ax1.set_title("Force Tracking: Empirical Target vs. Simulation")
    ax1.set_ylabel("Force (N)")
    ax1.legend()
    ax1.grid(True, alpha=0.3)

    # Sensor model validation: Real vs. simulated ADC
    ax2.plot(real_times, real_measurements, label='Empirical Sensor Data', color='black', linewidth=2)
    ax2.scatter(log_times[::10], log_simulated_adc[::10], label='Simulated Sensor Output', color='red', s=5, alpha=0.5)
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
    """Plots the 1D Force Ramp benchmark."""
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(10, 8), sharex=True)

    for ax in [ax1, ax2]:
        ax.axvspan(0, 1.0, color='gray', alpha=0.1, label='Approach')
        ax.axvspan(1.0, 4.0, color='red', alpha=0.1, label='Ramp Up')
        ax.axvspan(4.0, 5.0, color='orange', alpha=0.1, label='Hold')
        ax.axvspan(5.0, 6.0, color='green', alpha=0.1, label='Release')

    ax1.plot(history_time, history_cmd_force, label='Commanded Force (N)', color='black', linestyle=':')
    ax1.plot(history_time, history_ideal_force, label='Measured Collision Force (N)', color='blue', linewidth=2)
    ax1.set_title("Force Tracking: Commanded vs. Actual Collision")
    ax1.set_ylabel("Force (N)")
    ax1.grid(True, alpha=0.3)
    ax1.legend(loc='upper left')

    ax2.plot(history_time, history_adc, label='Simulated Output (ADC)', color='purple', linewidth=2)
    ax2.set_title("Sensor Model Response to Dynamic Load")
    ax2.set_xlabel("Time (s)")
    ax2.set_ylabel("Reading (ADC)")
    ax2.grid(True, alpha=0.3)
    ax2.legend(loc='upper left')

    plt.tight_layout()
    plt.savefig(save_path)
    plt.close(fig)
    _save_and_open(save_path)


def plot_benchmark_lift(history_time, history_tactile_left, history_tactile_right, 
                        history_torque_left, history_torque_right, 
                        history_ideal_f, history_meas_f, history_target_f, save_path):
    """Plots the 2-finger pick-and-place benchmark."""
    fig, (ax1, ax2, ax3) = plt.subplots(3, 1, figsize=(10, 10), sharex=True)

    for ax in [ax1, ax2, ax3]:
        ax.axvspan(0, 1.0, color='gray', alpha=0.1, label='Lower' if ax==ax1 else "")
        ax.axvspan(1.0, 2.5, color='green', alpha=0.1, label='Pinch' if ax==ax1 else "")
        ax.axvspan(2.5, 4.5, color='blue', alpha=0.1, label='Lift' if ax==ax1 else "")
        ax.axvspan(4.5, 6.0, color='gray', alpha=0.1)
        ax.axvspan(6.0, 7.0, color='red', alpha=0.1, label='Release' if ax==ax1 else "")

    ax1.plot(history_time, history_target_f, label='Commanded Target (N)', color='black', linestyle='--')
    ax1.plot(history_time, history_ideal_f, label='Ideal Raw Force (N)', color='purple', alpha=0.7)
    ax1.plot(history_time, history_meas_f, label='Measured Conv Force (N)', color='magenta', linestyle='-.')
    ax1.set_title("Force Tracking: Commanded vs Ideal vs Measured")
    ax1.set_ylabel("Force (N)")
    ax1.grid(True, alpha=0.3)
    ax1.legend(loc='upper right', prop={'size': 8})
    
    ax2.plot(history_time, history_tactile_left, label='Left Tip ADC', color='blue')
    ax2.plot(history_time, history_tactile_right, label='Right Tip ADC', color='orange')
    ax2.set_title("Tactile Sensor Response (ADC) During Pick & Place")
    ax2.set_ylabel("Reading (ADC)")
    ax2.grid(True, alpha=0.3)
    ax2.legend(loc='upper right', prop={'size': 8})

    ax3.plot(history_time, history_torque_left, label='Left Torque', color='green', linestyle='--')
    ax3.plot(history_time, history_torque_right, label='Right Torque', color='red', linestyle='--')
    ax3.set_title("Joint Torques (Nm) Over Time")
    ax3.set_xlabel("Time (s)")
    ax3.set_ylabel("Torque (Nm)")
    ax3.grid(True, alpha=0.3)
    ax3.legend(loc='upper right', prop={'size': 8})
    plt.tight_layout()
    plt.savefig(save_path)
    plt.close(fig)
    _save_and_open(save_path)


def plot_pid_components(history_time, history_p, history_i, history_d, history_total, history_error, save_path):
    """Plots the PID controller components alongside the system state error."""
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(10, 8), sharex=True)

    # Note: Phase regions can be manually updated based on trajectories, matching benchmark lift
    for ax in [ax1, ax2]:
        ax.axvspan(0, 1.0, color='gray', alpha=0.1, label='Lower' if ax == ax1 else "")
        ax.axvspan(1.0, 2.5, color='green', alpha=0.1, label='Pinch' if ax == ax1 else "")
        ax.axvspan(2.5, 4.5, color='blue', alpha=0.1, label='Lift' if ax == ax1 else "")
        ax.axvspan(4.5, 6.0, color='gray', alpha=0.1)
        ax.axvspan(6.0, 7.0, color='red', alpha=0.1, label='Release' if ax == ax1 else "")

    # Top Plot: System State / Error Variation
    ax1.plot(history_time, history_error, label='Tracking Error (Target - Current ADC)', color='purple', linewidth=2)
    ax1.axhline(0, color='black', linewidth=1, linestyle='--')
    ax1.set_title("System State Variation (Controller Error)")
    ax1.set_ylabel("Error (ADC)")
    ax1.grid(True, alpha=0.3)
    ax1.legend(loc='upper right')

    # Bottom Plot: PID Components
    ax2.plot(history_time, history_p, label='Proportional (P)', color='orange', alpha=0.8)
    ax2.plot(history_time, history_i, label='Integral (I)', color='green', alpha=0.8)
    ax2.plot(history_time, history_d, label='Derivative (D)', color='red', alpha=0.5)
    ax2.plot(history_time, history_total, label='Total Command', color='blue', linewidth=2)
    ax2.set_title("PID Controller Output Individual Components")
    ax2.set_xlabel("Time (s)")
    ax2.set_ylabel("Control Command Value")
    ax2.grid(True, alpha=0.3)
    ax2.legend(loc='upper right')

    plt.tight_layout()
    plt.savefig(save_path)
    plt.close(fig)
    _save_and_open(save_path)


def plot_mpc_components(history_time, history_du, history_total, history_error, save_path):
    """Plots the MPC controller components alongside the system state error."""
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(10, 8), sharex=True)

    for ax in [ax1, ax2]:
        ax.axvspan(0, 1.0, color='gray', alpha=0.1, label='Lower' if ax == ax1 else "")
        ax.axvspan(1.0, 2.5, color='green', alpha=0.1, label='Pinch' if ax == ax1 else "")
        ax.axvspan(2.5, 4.5, color='blue', alpha=0.1, label='Lift' if ax == ax1 else "")
        ax.axvspan(4.5, 6.0, color='gray', alpha=0.1)
        ax.axvspan(6.0, 7.0, color='red', alpha=0.1, label='Release' if ax == ax1 else "")

    # Top Plot: System State / Error Variation
    ax1.plot(history_time, history_error, label='Tracking Error (Target - Current N)', color='purple', linewidth=2)
    ax1.axhline(0, color='black', linewidth=1, linestyle='--')
    ax1.set_title("System State Variation (MPC Force Error)")
    ax1.set_ylabel("Error (N)")
    ax1.grid(True, alpha=0.3)
    ax1.legend(loc='upper right')

    # Bottom Plot: MPC Tracking
    ax2.plot(history_time, history_du, label='Optimal Velocity Request (dU)', color='orange', alpha=0.8)
    ax2.plot(history_time, history_total, label='Total Output Command', color='blue', linewidth=2)
    ax2.set_title("MPC Controller Control Efforts")
    ax2.set_xlabel("Time (s)")
    ax2.set_ylabel("Control Value (Rad / Rad/s)")
    ax2.grid(True, alpha=0.3)
    ax2.legend(loc='upper right')

    plt.tight_layout()
    plt.savefig(save_path)
    plt.close(fig)
    _save_and_open(save_path)

def plot_regression_comparison(sensor_name, channel, real_times, real_forces, log_times, log_mujoco_forces, 
                               real_measurements, cleaned_measurements, model_outputs, save_path):
    """Generates the interactive Plotly HTML for comparing regression models."""
    fig = make_subplots(
        rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.08,
        subplot_titles=(f"Physics Layer ({sensor_name})", f"Regression Method Comparison ({sensor_name})")
    )

    # Row 1: Physics
    fig.add_trace(go.Scatter(x=real_times, y=real_forces, name='Empirical Target Force', line=dict(color='black', dash='dash', width=2)), row=1, col=1)
    fig.add_trace(go.Scatter(x=log_times, y=log_mujoco_forces, name='MuJoCo Collision Force', line=dict(color='blue', width=2)), row=1, col=1)

    # Row 2: Regression
    fig.add_trace(go.Scatter(x=real_times, y=real_measurements, name='Ground Truth (Raw)', line=dict(color='rgba(150, 150, 150, 0.4)', width=3)), row=2, col=1)
    fig.add_trace(go.Scatter(x=real_times, y=cleaned_measurements, name='Ground Truth (Cleaned SG)', line=dict(color='black', width=3)), row=2, col=1)

    plotly_colors = ['#2ca02c', '#ff7f0e', '#9467bd', '#d62728', '#1f77b4', '#e377c2']
    
    for idx, (label, output_data) in enumerate(model_outputs.items()):
        is_best = 'Cleaned' in label
        fig.add_trace(go.Scatter(
            x=log_times, y=output_data, name=label, 
            line=dict(color=plotly_colors[idx % len(plotly_colors)], width=3 if is_best else 2, dash='solid' if is_best else 'dashdot')
        ), row=2, col=1)

    fig.update_layout(
        title=f"Sim2Real Validation: {sensor_name} (Channel {channel})",
        height=900, hovermode="x unified", template="plotly_white",
        legend=dict(orientation="v", yanchor="top", y=0.5, xanchor="left", x=1.02)
    )
    fig.update_yaxes(title_text="Force (N)", row=1, col=1)
    fig.update_yaxes(title_text="Reading (ADC)", row=2, col=1)
    fig.update_xaxes(title_text="Time (s)", row=2, col=1)

    fig.write_html(save_path) 
    _save_and_open(save_path)