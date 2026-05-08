"""Canonical repository filesystem paths used across OPT runtime flows.

Role in runtime architecture:
  Defines deterministic absolute paths for assets, sensor data, output plots,
  and runtime persistence artifacts (profiles and optimization results).
Key collaborators:
    - `robot_grasp.config.runtime_logging._resolve_log_file_path` resolves
      relative log destinations against `ROOT_DIR`.
    - `robot_grasp.config.xml.parser.asset_xml_path` and
      `robot_grasp.ui.runtime.physics.mixins.bootstrap.PhysicsThreadBootstrapMixin.init_env`
      rely on `ASSETS_DIR` when loading MuJoCo XML assets.
    - `run.model_validation.train_a2_surrogate._default_report_out` writes
      validation reports under `PLOTS_DIR`.
Invariants and safety constraints:
    - Exported path constants stay absolute and rooted at `ROOT_DIR`.
    - Directory bootstrap is idempotent and limited to deterministic
      output locations.
"""

import os
from pathlib import Path

# This file lives at src/robot_grasp/config/paths.py.
# Four parent traversals reach the repository root.
ROOT_DIR = Path(__file__).resolve().parent.parent.parent.parent
DATA_ROOT_DIR = Path(os.environ.get("OPT_DATA_ROOT", str(ROOT_DIR / "data")))

# Define absolute paths to key directories
ASSETS_DIR = Path(os.environ.get("OPT_ASSETS_DIR", str(DATA_ROOT_DIR / "assets")))
DATA_DIR = DATA_ROOT_DIR / "sensor_models"
RUNTIME_PERSISTENCE_DIR = Path(
    os.environ.get("OPT_PERSISTENCE_DIR", str(DATA_ROOT_DIR / "control_profiles"))
)
OPTIMIZATION_RESULTS_DIR = Path(
    os.environ.get("OPT_RESULTS_DIR", str(DATA_ROOT_DIR / "optimization_results"))
)
PLOTS_DIR = DATA_ROOT_DIR / "plots"
SCENARIO_DATA_DIR = DATA_ROOT_DIR / "scenarios"

# Make sure standard output directories exist
def ensure_dirs() -> None:
    """Create standard output directories if they do not exist.

    Call this once from each runtime entrypoint before any file I/O.
    """
    DATA_ROOT_DIR.mkdir(parents=True, exist_ok=True)
    PLOTS_DIR.mkdir(parents=True, exist_ok=True)
    RUNTIME_PERSISTENCE_DIR.mkdir(parents=True, exist_ok=True)
    OPTIMIZATION_RESULTS_DIR.mkdir(parents=True, exist_ok=True)
