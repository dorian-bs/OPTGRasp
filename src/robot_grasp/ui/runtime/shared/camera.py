"""Camera-state helpers shared by dashboard and physics runtime."""

from collections.abc import Mapping
from typing import Any


def apply_camera_config_to_state(state, camera_cfg: Mapping[str, Any], *, allow_height_fallback: bool = False) -> None:
    """Apply a camera configuration mapping to a shared runtime state object."""

    with state.lock:
        state.camera_mode = "free"
        state.camera_azimuth = float(camera_cfg.get("azimuth", state.camera_azimuth))
        state.camera_elevation = float(camera_cfg.get("elevation", state.camera_elevation))
        state.camera_distance = float(camera_cfg.get("distance", state.camera_distance))

        lookat = camera_cfg.get("lookat", None)
        if isinstance(lookat, (list, tuple)) and len(lookat) >= 3:
            state.camera_lookat_x = float(lookat[0])
            state.camera_lookat_y = float(lookat[1])
            state.camera_lookat_z = float(lookat[2])
            return

        if allow_height_fallback:
            lookat_z = camera_cfg.get("lookat_z", camera_cfg.get("height", None))
            if lookat_z is not None:
                state.camera_lookat_z = float(lookat_z)
