import os
from pathlib import Path

# Get the absolute path to the root of the project (where pyproject.toml is)
# Assuming grasp_sim/config.py is exactly one level deep from the root
ROOT_DIR = Path(__file__).resolve().parent.parent

# Define absolute paths to key directories
ASSETS_DIR = ROOT_DIR / "assets"
DATA_DIR = ROOT_DIR / "data"
CONFIG_DIR = ROOT_DIR / "config"
PLOTS_DIR = ROOT_DIR / "plots"

# Make sure standard output directories exist
PLOTS_DIR.mkdir(parents=True, exist_ok=True)
