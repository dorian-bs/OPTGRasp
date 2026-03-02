import os
from pathlib import Path

# Get the absolute path to the root of the project (where pyproject.toml is)
# Since src/opt_grasp/config/settings.py is three levels deep from the root (src/opt_grasp/config)
ROOT_DIR = Path(__file__).resolve().parent.parent.parent.parent
WORKSPACE_DIR = ROOT_DIR / "workspace"

# Define absolute paths to key directories
ASSETS_DIR = WORKSPACE_DIR / "assets"
DATA_DIR = WORKSPACE_DIR / "data"
ARCHIVAL_DIR = WORKSPACE_DIR / "archival"
CONFIG_DIR = ROOT_DIR / "src" / "opt_grasp" / "config"
CONTROLLER_CONFIG_DIR = CONFIG_DIR / "controller"
PLOTS_DIR = WORKSPACE_DIR / "plots"

# Make sure standard output directories exist
WORKSPACE_DIR.mkdir(parents=True, exist_ok=True)
PLOTS_DIR.mkdir(parents=True, exist_ok=True)
CONTROLLER_CONFIG_DIR.mkdir(parents=True, exist_ok=True)
