"""Project path constants and output-directory bootstrap."""

from pathlib import Path

# Get the absolute path to the project root (where pyproject.toml is).
# This file lives at src/robot_grasp/config/system/paths.py, so we need
# five parent traversals to reach the repository root.
ROOT_DIR = Path(__file__).resolve().parent.parent.parent.parent.parent
DATA_ROOT_DIR = ROOT_DIR / "data"

# Define absolute paths to key directories
ASSETS_DIR = DATA_ROOT_DIR / "assets"
DATA_DIR = DATA_ROOT_DIR / "sensor_models"
ARCHIVAL_DIR = DATA_ROOT_DIR / "zarchival"
CONFIG_DIR = ROOT_DIR / "src" / "robot_grasp" / "config"
CONTROLLER_CONFIG_DIR = CONFIG_DIR / "controller"
PLOTS_DIR = DATA_ROOT_DIR / "plots"

# Make sure standard output directories exist
DATA_ROOT_DIR.mkdir(parents=True, exist_ok=True)
PLOTS_DIR.mkdir(parents=True, exist_ok=True)
CONTROLLER_CONFIG_DIR.mkdir(parents=True, exist_ok=True)
