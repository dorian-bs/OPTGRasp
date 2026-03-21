"""Centralized UI/runtime default values and bounds.

This module is intentionally flat and explicit so defaults are easy to audit
and update from a single location.
"""

import robot_grasp.robotics.control.defaults as control_defaults
import robot_grasp.robotics.sensing.defaults as sensor_defaults
import math

# Generic runtime
DEFAULT_MODE = "run"
DEFAULT_XML_FILE = ""
DEFAULT_SCENARIO_ID = "manual_hold"
DEFAULT_GRAVITY_SCALE = 1.0
GRAVITY_SCALE_MIN = 0.10
GRAVITY_SCALE_MAX = 2.00

# Controller/profile naming
DEFAULT_CONTROLLER_CONFIG_NAME = "default_config"
DEFAULT_CONTROLLER_CONFIG_FILENAME = f"{DEFAULT_CONTROLLER_CONFIG_NAME}.json"
DEFAULT_SETUP_RECIPE_NAME = "default_setup_recipe"
DEFAULT_SETUP_RECIPE_FILENAME = f"{DEFAULT_SETUP_RECIPE_NAME}.json"

# Controller mode/type
DEFAULT_CONTROLLER_TYPE = control_defaults.DEFAULT_CONTROLLER_TYPE
CONTROLLER_TYPE_ITEMS = control_defaults.CONTROLLER_TYPE_ITEMS
CONTROLLER_TYPES = control_defaults.CONTROLLER_TYPES
DEFAULT_CONTROL_MODE = control_defaults.DEFAULT_CONTROL_MODE
DEFAULT_FORCE_COMMAND_MODE = control_defaults.DEFAULT_FORCE_COMMAND_MODE
CONTROL_MODE_ITEMS = control_defaults.CONTROL_MODE_ITEMS
FORCE_COMMAND_MODE_ITEMS = control_defaults.FORCE_COMMAND_MODE_ITEMS
CONTROL_MODES = control_defaults.CONTROL_MODES
FORCE_COMMAND_MODES = control_defaults.FORCE_COMMAND_MODES

# Main commands and sign conventions
DEFAULT_TARGET_FORCE = control_defaults.DEFAULT_TARGET_FORCE
DEFAULT_POSITION_TARGET = control_defaults.DEFAULT_POSITION_TARGET
DEFAULT_LIFT_TARGET = control_defaults.DEFAULT_LIFT_TARGET
DEFAULT_LIFT_TARGET_MIN = control_defaults.DEFAULT_LIFT_TARGET_MIN
DEFAULT_LIFT_TARGET_MAX = control_defaults.DEFAULT_LIFT_TARGET_MAX
DEFAULT_SENSOR_SIGN_MODE = sensor_defaults.DEFAULT_SENSOR_SIGN_MODE
DEFAULT_SENSOR_SIGN_MODE_FALLBACK = sensor_defaults.DEFAULT_SENSOR_SIGN_MODE_FALLBACK
SENSOR_SIGN_MODE_ITEMS = sensor_defaults.SENSOR_SIGN_MODE_ITEMS
SENSOR_SIGN_MODES = sensor_defaults.SENSOR_SIGN_MODES

# Sensor model options
DEFAULT_SENSOR_SATURATION_LIMITS_ENABLED = sensor_defaults.DEFAULT_SENSOR_SATURATION_LIMITS_ENABLED
DEFAULT_SENSOR_SYNC_ALL_TIPS = sensor_defaults.DEFAULT_SENSOR_SYNC_ALL_TIPS
DEFAULT_CONTROLLER_INPUT_FILTER_ENABLED = True
DEFAULT_PID_CONTROLLER_INPUT_FILTER_ALPHA = 0.2
DEFAULT_MPC_CONTROLLER_INPUT_FILTER_ALPHA = 0.8
DEFAULT_CONTROLLER_INPUT_FILTER_ALPHA = DEFAULT_PID_CONTROLLER_INPUT_FILTER_ALPHA
CONTROLLER_INPUT_FILTER_ALPHA_MIN = 0.01
CONTROLLER_INPUT_FILTER_ALPHA_MAX = 1.0
DEFAULT_PID_CONTROLLER_SAMPLING_RATE_HZ = 75.0
DEFAULT_MPC_CONTROLLER_SAMPLING_RATE_HZ = 50.0
DEFAULT_CONTROLLER_SAMPLING_RATE_HZ = DEFAULT_PID_CONTROLLER_SAMPLING_RATE_HZ
CONTROLLER_SAMPLING_RATE_MIN_HZ = 2.0
CONTROLLER_SAMPLING_RATE_MAX_HZ = 150.0

# PID defaults and bounds
DEFAULT_PID_KP = control_defaults.DEFAULT_PID_KP
DEFAULT_PID_KI = control_defaults.DEFAULT_PID_KI
DEFAULT_PID_KD = control_defaults.DEFAULT_PID_KD
DEFAULT_PID_KP_MIN = control_defaults.DEFAULT_PID_KP_MIN
DEFAULT_PID_KP_MAX = control_defaults.DEFAULT_PID_KP_MAX
DEFAULT_PID_KI_MIN = control_defaults.DEFAULT_PID_KI_MIN
DEFAULT_PID_KI_MAX = control_defaults.DEFAULT_PID_KI_MAX
DEFAULT_PID_KD_MIN = control_defaults.DEFAULT_PID_KD_MIN
DEFAULT_PID_KD_MAX = control_defaults.DEFAULT_PID_KD_MAX

# MPC defaults and bounds
DEFAULT_MPC_Q = control_defaults.DEFAULT_MPC_Q
DEFAULT_MPC_R = control_defaults.DEFAULT_MPC_R
MPC_Q_MIN = control_defaults.MPC_Q_MIN
MPC_Q_MAX = control_defaults.MPC_Q_MAX
MPC_Q_LOG10_MIN = math.log10(MPC_Q_MIN)
MPC_Q_LOG10_MAX = math.log10(MPC_Q_MAX)
MPC_R_MIN = control_defaults.MPC_R_MIN
MPC_R_MAX = control_defaults.MPC_R_MAX
MPC_R_LOG10_MIN = math.log10(MPC_R_MIN)
MPC_R_LOG10_MAX = math.log10(MPC_R_MAX)
DEFAULT_MPC_LF = control_defaults.DEFAULT_MPC_LF
DEFAULT_MPC_LD = control_defaults.DEFAULT_MPC_LD
DEFAULT_MPC_HORIZON = control_defaults.DEFAULT_MPC_HORIZON
MPC_LF_MIN = control_defaults.MPC_LF_MIN
MPC_LF_MAX = control_defaults.MPC_LF_MAX
MPC_LD_MIN = control_defaults.MPC_LD_MIN
MPC_LD_MAX = control_defaults.MPC_LD_MAX
MPC_HORIZON_MIN = control_defaults.MPC_HORIZON_MIN
MPC_HORIZON_MAX = control_defaults.MPC_HORIZON_MAX

# Generic controller bounds
DEFAULT_OUT_LIMIT = control_defaults.DEFAULT_OUT_LIMIT
DEFAULT_MAX_VEL = control_defaults.DEFAULT_MAX_VEL

# Topology defaults
DEFAULT_TOPOLOGY_PROX_WEIGHT = 0.4
DEFAULT_TOPOLOGY_DIST_WEIGHT = 0.6
DEFAULT_TOPOLOGY_BALANCE_GAIN = 0.12
DEFAULT_TOPOLOGY_CROSS_COUPLING = 0.05

# Render defaults
DEFAULT_RENDER_W = 400
DEFAULT_RENDER_H = 400

# Camera defaults (runtime)
DEFAULT_CAMERA_MODE = "auto"
DEFAULT_CAMERA_ID = 0
DEFAULT_CAMERA_AZIMUTH = -90.0
DEFAULT_CAMERA_ELEVATION = -15.0
DEFAULT_CAMERA_DISTANCE = 0.5
DEFAULT_CAMERA_LOOKAT_X = 0.0
DEFAULT_CAMERA_LOOKAT_Y = 0.0
DEFAULT_CAMERA_LOOKAT_Z = 0.05

# Camera defaults used for setup-recipe payloads (preserve current behavior)
DEFAULT_RECIPE_CAMERA_AZIMUTH = -90.0
DEFAULT_RECIPE_CAMERA_ELEVATION = -18.0
DEFAULT_RECIPE_CAMERA_DISTANCE = 0.6
DEFAULT_RECIPE_CAMERA_LOOKAT_X = 0.0
DEFAULT_RECIPE_CAMERA_LOOKAT_Y = 0.0
DEFAULT_RECIPE_CAMERA_LOOKAT_Z = 0.10

# Plot defaults and bounds
DEFAULT_PLOT_TIME_WINDOW = 6.0
DEFAULT_PLOT_FULL_HISTORY = False
DEFAULT_PLOT_SHOW_LEGENDS = True
DEFAULT_PLOT_AUTO_PAD_RATIO = 0.10
PLOT_AUTO_PAD_RATIO_MIN = 0.0
PLOT_AUTO_PAD_RATIO_MAX = 0.6
DEFAULT_PLOT_LAYOUT_PRESET = "all"
PLOT_LAYOUT_PRESET_ITEMS = ("all", "control", "sensors", "force", "position", "validation")
PLOT_LAYOUT_PRESETS = {"all", "control", "sensors", "force", "position", "validation"}

# Axis defaults
DEFAULT_FORCE_AUTO_YLIM = True
DEFAULT_FORCE_Y_MIN = -1.0
DEFAULT_FORCE_Y_MAX = 6.0
DEFAULT_ADC_AUTO_YLIM = True
DEFAULT_ADC_Y_MIN = 0.0
DEFAULT_ADC_Y_MAX = 4500.0
DEFAULT_TORQUE_AUTO_YLIM = True
DEFAULT_TORQUE_Y_MIN = -1.0
DEFAULT_TORQUE_Y_MAX = 1.0
DEFAULT_DIAG_AUTO_YLIM = True
DEFAULT_DIAG_Y_MIN = -0.7
DEFAULT_DIAG_Y_MAX = 0.7


def mpc_r_to_log10(value):
    """Convert a linear R value to clamped log10 slider space."""

    try:
        linear = float(value)
    except (TypeError, ValueError):
        linear = float(DEFAULT_MPC_R)
    linear = max(float(MPC_R_MIN), min(float(MPC_R_MAX), linear))
    return float(math.log10(linear))


def mpc_r_from_log10(log10_value):
    """Convert a log10 slider value to clamped linear R."""

    try:
        slider = float(log10_value)
    except (TypeError, ValueError):
        slider = float(mpc_r_to_log10(DEFAULT_MPC_R))
    slider = max(float(MPC_R_LOG10_MIN), min(float(MPC_R_LOG10_MAX), slider))
    linear = 10.0 ** slider
    return float(max(float(MPC_R_MIN), min(float(MPC_R_MAX), linear)))


def mpc_q_to_log10(value):
    """Convert a linear Q value to clamped log10 slider space."""

    try:
        linear = float(value)
    except (TypeError, ValueError):
        linear = float(DEFAULT_MPC_Q)
    linear = max(float(MPC_Q_MIN), min(float(MPC_Q_MAX), linear))
    return float(math.log10(linear))


def mpc_q_from_log10(log10_value):
    """Convert a log10 slider value to clamped linear Q."""

    try:
        slider = float(log10_value)
    except (TypeError, ValueError):
        slider = float(mpc_q_to_log10(DEFAULT_MPC_Q))
    slider = max(float(MPC_Q_LOG10_MIN), min(float(MPC_Q_LOG10_MAX), slider))
    linear = 10.0 ** slider
    return float(max(float(MPC_Q_MIN), min(float(MPC_Q_MAX), linear)))

# Plot visibility defaults
DEFAULT_SHOW_FORCE_PLOT = True
DEFAULT_SHOW_ADC_PLOT = True
DEFAULT_SHOW_TORQUE_PLOT = True
DEFAULT_SHOW_DIAG_PLOT = True
DEFAULT_SHOW_FORCE_LOCATION_PLOT = True

# 2x2 dashboard slot assignments. Each slot selects a plot key.
PLOT_SLOT_KEYS = ("slot_1", "slot_2", "slot_3", "slot_4")
DEFAULT_PLOT_SLOT_ASSIGNMENTS = {
    "slot_1": "force",
    "slot_2": "adc",
    "slot_3": "torque",
    "slot_4": "diag",
}
