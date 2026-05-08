"""Runtime module for robot_grasp.robotics.sensing.geometry.

Role in runtime architecture:
    Provides sensor tip geometry helpers -- surface projection, side detection,
    and dimensional extraction -- used by contact analysis and observation
    pipelines to map contact points onto sensor-local coordinate frames.
Key collaborators:
    - ``robot_grasp.robotics.sensing.defaults`` (default tip dimensions)
    - ``robot_grasp.simulator.contact_analysis.ContactAnalyzer``
    - ``robot_grasp.simulator.pinch_task.PinchTaskEnv``
Invariants and safety constraints:
    - Sensor sign conventions differ between model families -- callers must
      check ``docs/design/sensor-modeling.md`` before modifying inference paths.
    - Right-tip canonicalization must mirror x/y so A2 surface coordinates
      are symmetric with left tips.
"""

import re

import numpy as np

from robot_grasp.robotics.sensing import defaults as sensor_defaults


def surface_projection_xy(sensor_name, local_xyz, *, tip_radius_m, surface_half_length_m):
    """Cylindrical + hemispherical unwrap of a 3-D local contact point.

    Args:
        sensor_name: sensor name (used for right-tip canonicalization).
        local_xyz: 3-element array-like in site-local frame, or None.
        tip_radius_m: radius of the cylindrical tip section.
        surface_half_length_m: half the axial sensing length.

    Returns:
        ``[x_arc, y_surface]`` list, or None when *local_xyz* is None.
    """
    if local_xyz is None:
        return None
    try:
        xyz = np.asarray(local_xyz, dtype=np.float64).reshape(3)
    except (TypeError, ValueError):
        return None

    # Canonicalize right-side fingertip local frames to the same angular
    # convention as left tips so side-mirrored kinematics do not rotate the
    # A2 surface coordinate by half a turn.
    if is_right_tip_sensor(sensor_name):
        xyz = xyz.copy()
        xyz[0] = -float(xyz[0])
        xyz[1] = -float(xyz[1])

    theta = float(np.arctan2(float(xyz[1]), float(xyz[0])))
    radius = float(max(1e-6, tip_radius_m))
    half_len = float(max(0.0, surface_half_length_m))

    z_local = float(xyz[2])
    if abs(z_local) <= half_len:
        x_arc = float(radius * theta)
        y_surface = float(np.clip(z_local, -half_len, half_len))
    elif z_local > half_len:
        h = float(max(0.0, z_local - half_len))
        t = float(np.clip(h / radius, 0.0, 1.0))
        width_scale = float(np.sqrt(max(0.0, 1.0 - (t * t))))
        x_arc = float(radius * theta * width_scale)
        y_surface = float(half_len + (radius * t))
    else:
        h = float(max(0.0, (-half_len) - z_local))
        t = float(np.clip(h / radius, 0.0, 1.0))
        width_scale = float(np.sqrt(max(0.0, 1.0 - (t * t))))
        x_arc = float(radius * theta * width_scale)
        y_surface = float((-half_len) - (radius * t))

    return [x_arc, y_surface]


def tip_normal_at_local(local_xyz, *, tip_radius_m, surface_half_length_m):
    """Outward unit normal of the cylinder+hemisphere tip surface at *local_xyz*.

    Args:
        local_xyz: 3-element array-like point in site-local frame.
        tip_radius_m: cylindrical radius (also hemispherical cap radius).
        surface_half_length_m: half the axial sensing length of the cylinder.

    Returns:
        ``(nx, ny, nz)`` unit vector in the same site-local frame, or ``None``
        if a normal cannot be defined (degenerate radial position on cylinder).
    """
    if local_xyz is None:
        return None
    try:
        xyz = np.asarray(local_xyz, dtype=np.float64).reshape(3)
    except (TypeError, ValueError):
        return None

    half_len = float(max(0.0, surface_half_length_m))
    z = float(xyz[2])

    if z > half_len:
        cx, cy, cz = 0.0, 0.0, half_len
    elif z < -half_len:
        cx, cy, cz = 0.0, 0.0, -half_len
    else:
        cx, cy, cz = 0.0, 0.0, z

    nx = float(xyz[0]) - cx
    ny = float(xyz[1]) - cy
    nz = float(xyz[2]) - cz
    norm = float(np.sqrt(nx * nx + ny * ny + nz * nz))
    if norm <= 1e-9:
        return None
    return (nx / norm, ny / norm, nz / norm)


def axis_bounds_from_tip(tip_radius_m, tip_length_m, *, padding=1.05):
    """Return ``(x_lim, y_lim)`` plot bounds for the unwrapped tip surface.

    The arc coordinate spans ``[-pi*r, +pi*r]`` (full cylinder unwrap); the
    axial coordinate spans the cylinder length plus the hemispherical caps,
    i.e. ``[-(L/2 + r), +(L/2 + r)]``. ``padding`` >= 1 leaves a margin so
    extreme samples are not clipped to the plot border.
    """
    radius = float(max(1e-6, tip_radius_m))
    length = float(max(0.0, tip_length_m))
    half_len = 0.5 * length
    pad = float(max(1.0, padding))
    x_max = pad * np.pi * radius
    y_max = pad * (half_len + radius)
    return ((-x_max, x_max), (-y_max, y_max))


def is_right_tip_sensor(sensor_name):
    """Return True when *sensor_name* designates a right-side fingertip."""
    tokens = [
        tok
        for tok in re.split(r"[^a-z0-9]+", str(sensor_name or "").strip().lower())
        if tok
    ]
    if not tokens:
        return False
    return "right" in tokens or "r" in tokens


def sensor_tip_radius_m(config):
    """Extract tip radius in metres from a sensor config dict.

    Falls back to ``DEFAULT_TIP_DIAMETER_M / 2``.
    """
    if not isinstance(config, dict):
        return 0.5 * float(sensor_defaults.DEFAULT_TIP_DIAMETER_M)

    tip_xml = config.get("tip_xml", {})
    params = tip_xml.get("params", {})
    if isinstance(params, dict):
        for key in ("tip_radius_m", "tip_radius"):
            if key in params:
                try:
                    r = float(params.get(key))
                    if r > 0.0:
                        return r
                except (TypeError, ValueError):
                    pass
        for key in ("tip_diameter_m", "tip_diameter"):
            if key in params:
                try:
                    d = float(params.get(key))
                    if d > 0.0:
                        return 0.5 * d
                except (TypeError, ValueError):
                    pass

    return 0.5 * float(sensor_defaults.DEFAULT_TIP_DIAMETER_M)


def sensor_tip_length_m(config):
    """Extract tip length in metres from a sensor config dict.

    Falls back to ``DEFAULT_TIP_LENGTH_M``.
    """
    if not isinstance(config, dict):
        return float(sensor_defaults.DEFAULT_TIP_LENGTH_M)

    tip_xml = config.get("tip_xml", {})
    params = tip_xml.get("params", {})
    if isinstance(params, dict):
        for key in ("tip_length_m", "tip_length"):
            if key in params:
                try:
                    length = float(params.get(key))
                    if length > 0.0:
                        return length
                except (TypeError, ValueError):
                    pass

    return float(sensor_defaults.DEFAULT_TIP_LENGTH_M)


def sensor_surface_half_length_m(config, *, _tip_length_fallback=None):
    """Compute the surface half-length for a sensor tip.

    Prefers explicit ``tip_center_z`` / ``touch_site_z`` from the config's
    ``tip_xml.params``; otherwise falls back to half the tip length.

    Args:
        config: sensor config dict.
        _tip_length_fallback: if provided, used as the fallback tip length
            instead of re-extracting from *config*.
    """
    if isinstance(config, dict):
        tip_xml = config.get("tip_xml", {})
        params = tip_xml.get("params", {})
        if isinstance(params, dict):
            try:
                tip_center_z = float(params.get("tip_center_z"))
                touch_site_z = float(params.get("touch_site_z"))
                return max(0.0, abs(tip_center_z - touch_site_z))
            except (TypeError, ValueError):
                pass

    if _tip_length_fallback is not None:
        return 0.5 * float(_tip_length_fallback)
    return 0.5 * float(sensor_tip_length_m(config))
