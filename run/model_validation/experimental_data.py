"""Load and normalize experimental .mat sensor data for validation comparisons.

Role in runtime architecture:
    Provides a unified interface to load force-response datasets from the
    Hardman et al. benchmarking platform across all sensor types and test
    orientations (normal, straight, bent, temp, human).
Key collaborators:
    - ``compare_force_response`` (main entry point)
Invariants and safety constraints:
    - Never mutate the source .mat files.
    - Return copies so callers cannot corrupt cached data.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import scipy.io as sio

from robot_grasp.config.runtime_logging import log_event

logger = logging.getLogger(__name__)

# Canonical test orientation names matching file suffixes.
TEST_ORIENTATIONS = ("normal", "straight", "bent", "temp", "human")


@dataclass(frozen=True)
class ExperimentalRun:
    """One experimental indentation run from a .mat file.

    All arrays are 1-D with length ``n_samples``.
    """

    sensor_id: str
    orientation: str
    positions_mm: np.ndarray
    forces_n: np.ndarray
    measurements_raw: np.ndarray
    times_s: np.ndarray
    temps_c: np.ndarray | None
    source_path: Path
    n_samples: int = field(init=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "n_samples", self.positions_mm.shape[0])

    @property
    def positions_m(self) -> np.ndarray:
        """Position in meters."""
        return self.positions_mm / 1000.0

    @property
    def has_temperature(self) -> bool:
        """True when temperature data is available (not all NaN)."""
        return self.temps_c is not None and not np.all(np.isnan(self.temps_c))

    @property
    def loading_mask(self) -> np.ndarray:
        """Boolean mask for the loading phase (position increasing)."""
        return np.concatenate([[True], np.diff(self.positions_mm) > 0])

    @property
    def unloading_mask(self) -> np.ndarray:
        """Boolean mask for the unloading phase (position decreasing)."""
        return np.concatenate([[False], np.diff(self.positions_mm) < 0])


def load_mat_run(mat_path: Path) -> ExperimentalRun:
    """Load a single experimental .mat file into an ExperimentalRun.

    Args:
        mat_path: Absolute path to a sensor_XX_orientation.mat file.

    Returns:
        Populated ExperimentalRun dataclass.

    Raises:
        FileNotFoundError: If mat_path does not exist.
        KeyError: If expected keys are missing from the .mat file.
    """
    if not mat_path.exists():
        raise FileNotFoundError(f"Experimental data not found: {mat_path}")

    payload = sio.loadmat(str(mat_path))

    for key in ("forces", "measurements", "positions", "times"):
        if key not in payload:
            raise KeyError(f"Expected key '{key}' in MAT file: {mat_path}")

    forces = np.asarray(payload["forces"], dtype=np.float64).ravel()
    measurements = np.asarray(payload["measurements"]).ravel()
    positions = np.asarray(payload["positions"], dtype=np.float64).ravel()
    times = np.asarray(payload["times"], dtype=np.float64).ravel()

    temps: np.ndarray | None = None
    if "temps" in payload:
        raw_temps = np.asarray(payload["temps"], dtype=np.float64).ravel()
        if not np.all(np.isnan(raw_temps)):
            temps = raw_temps

    # Parse sensor ID and orientation from filename.
    stem = mat_path.stem  # e.g. "sensor_N1_normal"
    parts = stem.split("_")
    if len(parts) >= 3:
        sensor_id = parts[1]
        orientation = "_".join(parts[2:])
    elif len(parts) == 2:
        sensor_id = parts[1]
        orientation = "unknown"
    else:
        sensor_id = stem
        orientation = "unknown"

    return ExperimentalRun(
        sensor_id=sensor_id,
        orientation=orientation,
        positions_mm=positions,
        forces_n=forces,
        measurements_raw=measurements,
        times_s=times,
        temps_c=temps,
        source_path=mat_path,
    )


def discover_runs(
    data_dir: Path,
    sensor_id: str | None = None,
    orientation: str | None = None,
) -> list[ExperimentalRun]:
    """Discover and load all matching .mat runs from a directory.

    Args:
        data_dir: Directory containing sensor_XX_YY.mat files.
        sensor_id: If set, only load runs for this sensor (e.g. "N1").
        orientation: If set, only load this orientation (e.g. "normal").

    Returns:
        List of ExperimentalRun instances, sorted by (sensor_id, orientation).
    """
    if not data_dir.is_dir():
        raise NotADirectoryError(f"Sensor data directory not found: {data_dir}")

    runs: list[ExperimentalRun] = []
    for mat_file in sorted(data_dir.glob("sensor_*.mat")):
        stem = mat_file.stem
        parts = stem.split("_")
        if len(parts) < 3:
            continue

        file_sensor = parts[1]
        file_orient = "_".join(parts[2:])

        if sensor_id is not None and file_sensor.upper() != sensor_id.upper():
            continue
        if orientation is not None and file_orient.lower() != orientation.lower():
            continue

        try:
            run = load_mat_run(mat_file)
            runs.append(run)
        except (KeyError, ValueError) as exc:
            log_event(
                logger,
                logging.WARNING,
                "experimental_data_skip",
                f"Skipping {mat_file.name}: {exc}",
            )

    runs.sort(key=lambda r: (r.sensor_id, r.orientation))
    return runs
