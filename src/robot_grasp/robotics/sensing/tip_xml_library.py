"""Editable XML library for modular fingertip tip-block injection.

This module intentionally keeps explicit per-family XML snippets so users can
modify tip block geometry/material/contact directly without going through a
complex builder.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping

from robot_grasp.config.paths import ASSETS_DIR
from robot_grasp.robotics.sensing import defaults as sensor_defaults


_MODELED_FAMILIES = set(sensor_defaults.INJECTABLE_TIP_SENSOR_FAMILIES)
_DEFAULT_TIP_MESH_FILE = str((Path(ASSETS_DIR) / "mesh" / "fingeritp.obj").resolve())
_TIP_BODY_FLEXCOMP = sensor_defaults.TIP_BODY_TYPE_FLEXCOMP
_TIP_BODY_BASIC_SOFT = sensor_defaults.TIP_BODY_TYPE_BASIC_SOFT
_DEFAULT_FLEX_TOUCH_OFFSET_M = float(getattr(sensor_defaults, "DEFAULT_FLEX_TOUCH_OFFSET_M", 0.0))


_IDEAL_FLEXCOMP_TEMPLATE = """\
<geom name="{side}_distal_link_geom" type="cylinder" fromto="0 0 0 0 0 {distal_link_end_z_flex}" size="{shaft_radius}" rgba="{shaft_rgba}"
    solref="{solref}" solimp="{solimp}" friction="{friction}" mass="{distal_link_mass}" contype="0" conaffinity="0"/>
<flexcomp
    name="{side}_ideal_tip_soft"
    type="{tip_shape}"
    dim="{tip_dim}"
    dof="{tip_dof}"
    count="{tip_count}"
    spacing="{tip_spacing}"
    file="{tip_mesh_file}"
    scale="{tip_mesh_scale}"
    euler="{tip_euler}"
    origin="{tip_origin}"
    pos="0 0 {tip_center_z}"
    mass="{tip_soft_mass}"
    radius="{tip_radius}"
    rgba="{tip_rgba}">
    <contact selfcollide="none" contype="{tip_contype}" conaffinity="{conaffinity}"/>
    <elasticity young="{young}" poisson="{poisson}" damping="{damping}"/>
    <pin id="{shaft_pin_id}"/>
</flexcomp>
<site name="site_touch_{side}_tip" pos="0 0 {touch_site_z_flex}" size="{tip_site_size}" type="sphere" rgba="{touch_site_rgba}"/>
"""


_IDEAL_BASIC_SOFT_TEMPLATE = """\
<geom name="{side}_distal_link_geom" type="cylinder" fromto="0 0 0 0 0 {distal_link_end_z}" size="{shaft_radius}" rgba="{shaft_rgba}"
    solref="{solref}" solimp="{solimp}" friction="{friction}" mass="{distal_link_mass}" contype="0" conaffinity="0"/>
<geom name="{side}_ideal_tip_soft_geom" type="sphere" pos="0 0 {tip_center_z}" size="{cap_radius}" rgba="{tip_rgba}"
    solref="{solref}" solimp="{solimp}" friction="{friction}" mass="{tip_soft_mass}" contype="{tip_contype}" conaffinity="{conaffinity}"/>
<site name="site_touch_{side}_tip" pos="0 0 {touch_site_z}" size="{tip_site_size}" type="sphere" rgba="{touch_site_rgba}"/>
"""


_P1_FLEXCOMP_TEMPLATE = """\
<geom name="{side}_distal_link_geom" type="cylinder" fromto="0 0 0 0 0 {distal_link_end_z_flex}" size="{shaft_radius}" rgba="{shaft_rgba}"
    solref="{solref}" solimp="{solimp}" friction="{friction}" mass="{distal_link_mass}" contype="0" conaffinity="0"/>
<flexcomp
    name="{side}_p1_tip_soft"
    type="{tip_shape}"
    dim="{tip_dim}"
    dof="{tip_dof}"
    count="{tip_count}"
    spacing="{tip_spacing}"
    file="{tip_mesh_file}"
    scale="{tip_mesh_scale}"
    euler="{tip_euler}"
    origin="{tip_origin}"
    pos="0 0 {tip_center_z}"
    mass="{tip_soft_mass}"
    radius="{tip_radius}"
    rgba="{tip_rgba}">
    <contact selfcollide="none" contype="{tip_contype}" conaffinity="{conaffinity}"/>
    <elasticity young="{young}" poisson="{poisson}" damping="{damping}"/>
    <pin id="{shaft_pin_id}"/>
</flexcomp>
<site name="site_touch_{side}_tip" pos="0 0 {touch_site_z_flex}" size="{tip_site_size}" type="sphere" rgba="{touch_site_rgba}"/>
"""


_N1_FLEXCOMP_TEMPLATE = """\
<geom name="{side}_distal_link_geom" type="cylinder" fromto="0 0 0 0 0 {distal_link_end_z_flex}" size="{shaft_radius}" rgba="{shaft_rgba}"
    solref="{solref}" solimp="{solimp}" friction="{friction}" mass="{distal_link_mass}" contype="0" conaffinity="0"/>
<flexcomp
    name="{side}_n1_tip_soft"
    type="{tip_shape}"
    dim="{tip_dim}"
    dof="{tip_dof}"
    count="{tip_count}"
    spacing="{tip_spacing}"
    file="{tip_mesh_file}"
    scale="{tip_mesh_scale}"
    euler="{tip_euler}"
    origin="{tip_origin}"
    pos="0 0 {tip_center_z}"
    mass="{tip_soft_mass}"
    radius="{tip_radius}"
    rgba="{tip_rgba}">
    <contact selfcollide="none" contype="{tip_contype}" conaffinity="{conaffinity}"/>
    <elasticity young="{young}" poisson="{poisson}" damping="{damping}"/>
    <pin id="{shaft_pin_id}"/>
</flexcomp>
<site name="site_touch_{side}_tip" pos="0 0 {touch_site_z_flex}" size="{tip_site_size}" type="sphere" rgba="{touch_site_rgba}"/>
<site name="{side}_n1_cavity_site" pos="0 0 {cavity_pos_z}" size="{n1_cavity_site_size}" rgba="{n1_cavity_site_rgba}"/>
"""


_A2_FLEXCOMP_TEMPLATE = """\
<geom name="{side}_distal_link_geom" type="cylinder" fromto="0 0 0 0 0 {distal_link_end_z_flex}" size="{shaft_radius}" rgba="{shaft_rgba}"
    solref="{solref}" solimp="{solimp}" friction="{friction}" mass="{distal_link_mass}" contype="0" conaffinity="0"/>
<flexcomp
    name="{side}_a2_tip_soft"
    type="{tip_shape}"
    dim="{tip_dim}"
    dof="{tip_dof}"
    count="{tip_count}"
    spacing="{tip_spacing}"
    file="{tip_mesh_file}"
    scale="{tip_mesh_scale}"
    euler="{tip_euler}"
    origin="{tip_origin}"
    pos="0 0 {tip_center_z}"
    mass="{tip_soft_mass}"
    radius="{tip_radius}"
    rgba="{tip_rgba}">
    <contact selfcollide="none" contype="{tip_contype}" conaffinity="{conaffinity}"/>
    <elasticity young="{young}" poisson="{poisson}" damping="{damping}"/>
    <pin id="{shaft_pin_id}"/>
</flexcomp>
<site name="site_touch_{side}_tip" pos="0 0 {touch_site_z_flex}" size="{tip_site_size}" type="sphere" rgba="{touch_site_rgba}"/>
<site name="{side}_a2_surface_0" pos="{a2_surface_x} 0 {ring_z}" size="{a2_surface_site_size}" rgba="{a2_surface_0_rgba}"/>
<site name="{side}_a2_surface_1" pos="0 {a2_surface_x} {ring_z}" size="{a2_surface_site_size}" rgba="{a2_surface_1_rgba}"/>
<site name="{side}_a2_surface_2" pos="-{a2_surface_x} 0 {ring_z}" size="{a2_surface_site_size}" rgba="{a2_surface_2_rgba}"/>
<site name="{side}_a2_surface_3" pos="0 -{a2_surface_x} {ring_z}" size="{a2_surface_site_size}" rgba="{a2_surface_3_rgba}"/>
"""


_P1_BASIC_SOFT_TEMPLATE = """\
<geom name="{side}_distal_link_geom" type="cylinder" fromto="0 0 0 0 0 {distal_link_end_z}" size="{shaft_radius}" rgba="{shaft_rgba}"
    solref="{solref}" solimp="{solimp}" friction="{friction}" mass="{distal_link_mass}" contype="0" conaffinity="0"/>
<geom name="{side}_p1_tip_soft_geom" type="sphere" pos="0 0 {tip_center_z}" size="{cap_radius}" rgba="{tip_rgba}"
    solref="{solref}" solimp="{solimp}" friction="{friction}" mass="{tip_soft_mass}" contype="{tip_contype}" conaffinity="{conaffinity}"/>
<site name="site_touch_{side}_tip" pos="0 0 {touch_site_z}" size="{tip_site_size}" type="sphere" rgba="{touch_site_rgba}"/>
"""


_N1_BASIC_SOFT_TEMPLATE = """\
<geom name="{side}_distal_link_geom" type="cylinder" fromto="0 0 0 0 0 {distal_link_end_z}" size="{shaft_radius}" rgba="{shaft_rgba}"
    solref="{solref}" solimp="{solimp}" friction="{friction}" mass="{distal_link_mass}" contype="0" conaffinity="0"/>
<geom name="{side}_n1_tip_soft_geom" type="sphere" pos="0 0 {tip_center_z}" size="{cap_radius}" rgba="{tip_rgba}"
    solref="{solref}" solimp="{solimp}" friction="{friction}" mass="{tip_soft_mass}" contype="{tip_contype}" conaffinity="{conaffinity}"/>
<site name="site_touch_{side}_tip" pos="0 0 {touch_site_z}" size="{tip_site_size}" type="sphere" rgba="{touch_site_rgba}"/>
<site name="{side}_n1_cavity_site" pos="0 0 {cavity_pos_z}" size="{n1_cavity_site_size}" rgba="{n1_cavity_site_rgba}"/>
"""


_A2_BASIC_SOFT_TEMPLATE = """\
<geom name="{side}_distal_link_geom" type="cylinder" fromto="0 0 0 0 0 {distal_link_end_z}" size="{shaft_radius}" rgba="{shaft_rgba}"
    solref="{solref}" solimp="{solimp}" friction="{friction}" mass="{distal_link_mass}" contype="0" conaffinity="0"/>
<geom name="{side}_a2_tip_soft_geom" type="sphere" pos="0 0 {tip_center_z}" size="{cap_radius}" rgba="{tip_rgba}"
    solref="{solref}" solimp="{solimp}" friction="{friction}" mass="{tip_soft_mass}" contype="{tip_contype}" conaffinity="{conaffinity}"/>
<site name="site_touch_{side}_tip" pos="0 0 {touch_site_z}" size="{tip_site_size}" type="sphere" rgba="{touch_site_rgba}"/>
<site name="{side}_a2_surface_0" pos="{a2_surface_x} 0 {ring_z}" size="{a2_surface_site_size}" rgba="{a2_surface_0_rgba}"/>
<site name="{side}_a2_surface_1" pos="0 {a2_surface_x} {ring_z}" size="{a2_surface_site_size}" rgba="{a2_surface_1_rgba}"/>
<site name="{side}_a2_surface_2" pos="-{a2_surface_x} 0 {ring_z}" size="{a2_surface_site_size}" rgba="{a2_surface_2_rgba}"/>
<site name="{side}_a2_surface_3" pos="0 -{a2_surface_x} {ring_z}" size="{a2_surface_site_size}" rgba="{a2_surface_3_rgba}"/>
"""


_FAMILY_TEMPLATES = {
    "IDEAL": {
        _TIP_BODY_FLEXCOMP: _IDEAL_FLEXCOMP_TEMPLATE,
        _TIP_BODY_BASIC_SOFT: _IDEAL_BASIC_SOFT_TEMPLATE,
    },
    "P1": {
        _TIP_BODY_FLEXCOMP: _P1_FLEXCOMP_TEMPLATE,
        _TIP_BODY_BASIC_SOFT: _P1_BASIC_SOFT_TEMPLATE,
    },
    "N1": {
        _TIP_BODY_FLEXCOMP: _N1_FLEXCOMP_TEMPLATE,
        _TIP_BODY_BASIC_SOFT: _N1_BASIC_SOFT_TEMPLATE,
    },
    "A2": {
        _TIP_BODY_FLEXCOMP: _A2_FLEXCOMP_TEMPLATE,
        _TIP_BODY_BASIC_SOFT: _A2_BASIC_SOFT_TEMPLATE,
    },
}


class _SafeFormatDict(dict):
    def __missing__(self, key: str) -> str:
        return "{" + str(key) + "}"


def _as_mapping(value: Any) -> Mapping[str, Any]:
    if isinstance(value, Mapping):
        return value
    return {}


def _fmt_signed(axis_sign: int, value: Any) -> str:
    try:
        out = float(axis_sign) * float(value)
    except (TypeError, ValueError):
        out = 0.0
    txt = f"{out:.6f}".rstrip("0").rstrip(".")
    return txt if txt else "0"


def _fmt_scalar(value: Any) -> str:
    try:
        out = float(value)
    except (TypeError, ValueError):
        out = 0.0
    txt = f"{out:.6f}".rstrip("0").rstrip(".")
    return txt if txt else "0"


def _coerce_float(value: Any, fallback: float, *, min_value: float | None = None) -> float:
    try:
        out = float(value)
    except (TypeError, ValueError):
        out = float(fallback)
    if min_value is not None:
        out = max(float(min_value), out)
    return float(out)


def _normalize_family(family: str) -> str:
    upper = str(family or "").strip().upper()
    if upper in _MODELED_FAMILIES:
        return upper
    return "IDEAL"


def _normalize_tip_body_type(raw_value: Any) -> str:
    return sensor_defaults.canonical_tip_body_type(raw_value)


def _resolve_contact_profile(family: str, params: Mapping[str, Any]) -> str:
    raw_profile = params.get("tip_contact_profile", params.get("contact_profile"))
    if str(raw_profile or "").strip():
        return sensor_defaults.canonical_tip_contact_profile(raw_profile)
    return sensor_defaults.default_tip_contact_profile_for_family(family)


def _apply_contact_profile_defaults(
    params: dict[str, Any],
    *,
    family: str,
    explicit_keys: set[str] | None = None,
) -> None:
    explicit = set(explicit_keys or ())
    profile = _resolve_contact_profile(family, params)
    params["tip_contact_profile"] = profile
    profile_params = sensor_defaults.tip_contact_profile_params(profile)
    for key, value in profile_params.items():
        if key in explicit:
            continue
        params[key] = value


def _resolve_material_profile(family: str, params: Mapping[str, Any]) -> str:
    raw_profile = params.get("tip_material_profile", params.get("material_profile"))
    if str(raw_profile or "").strip():
        return sensor_defaults.canonical_tip_material_profile(raw_profile)
    return sensor_defaults.default_tip_material_profile_for_family(family)


def _apply_material_profile_defaults(
    params: dict[str, Any],
    *,
    family: str,
    explicit_keys: set[str] | None = None,
) -> None:
    explicit = set(explicit_keys or ())
    profile = _resolve_material_profile(family, params)
    params["tip_material_profile"] = profile
    profile_params = sensor_defaults.tip_material_profile_params(profile)
    for key, value in profile_params.items():
        if key in explicit:
            continue
        params[key] = value


def _apply_parametric_geometry(
    params: dict[str, Any],
    *,
    axis_sign: int,
    body_type: Any | None = None,
    explicit_keys: set[str] | None = None,
) -> None:
    explicit = set(explicit_keys or ())

    tip_length_m = _coerce_float(
        params.get("tip_length_m", sensor_defaults.DEFAULT_TIP_LENGTH_M),
        sensor_defaults.DEFAULT_TIP_LENGTH_M,
        min_value=1e-6,
    )
    tip_diameter_m = _coerce_float(
        params.get("tip_diameter_m", sensor_defaults.DEFAULT_TIP_DIAMETER_M),
        sensor_defaults.DEFAULT_TIP_DIAMETER_M,
        min_value=1e-6,
    )
    tip_radius_m = 0.5 * tip_diameter_m

    tip_center_ratio = _coerce_float(
        params.get("tip_center_ratio", sensor_defaults.DEFAULT_TIP_CENTER_RATIO),
        sensor_defaults.DEFAULT_TIP_CENTER_RATIO,
    )
    flex_base_length_ratio = _coerce_float(
        params.get("flex_base_length_ratio", sensor_defaults.DEFAULT_FLEX_BASE_LENGTH_RATIO),
        sensor_defaults.DEFAULT_FLEX_BASE_LENGTH_RATIO,
        min_value=0.0,
    )
    flex_base_length_ratio = min(1.0, flex_base_length_ratio)

    resolved_body_type = _normalize_tip_body_type(
        body_type if body_type is not None else params.get("tip_body_type", params.get("tip_body"))
    )
    if "tip_end_length_m" in explicit:
        tip_end_length_m = _coerce_float(
            params.get("tip_end_length_m", tip_length_m),
            tip_length_m,
            min_value=1e-6,
        )
    else:
        tip_end_length_m = tip_length_m
    # For flex bodies, keep sensor site and cap placement aligned with the shortened
    # effective fingertip length unless user explicitly overrides tip_end_length_m.
    if "tip_end_length_m" not in explicit and resolved_body_type == _TIP_BODY_FLEXCOMP:
        tip_end_length_m = tip_length_m * flex_base_length_ratio

    touch_site_ratio = _coerce_float(
        params.get("touch_site_ratio", sensor_defaults.DEFAULT_TOUCH_SITE_RATIO),
        sensor_defaults.DEFAULT_TOUCH_SITE_RATIO,
    )
    touch_site_length_m = tip_end_length_m * touch_site_ratio
    cavity_pos_ratio = _coerce_float(
        params.get("cavity_pos_ratio", sensor_defaults.DEFAULT_CAVITY_POS_RATIO),
        sensor_defaults.DEFAULT_CAVITY_POS_RATIO,
    )
    ring_z_ratio = _coerce_float(
        params.get("ring_z_ratio", sensor_defaults.DEFAULT_RING_Z_RATIO),
        sensor_defaults.DEFAULT_RING_Z_RATIO,
    )
    tip_site_radius_ratio = _coerce_float(
        params.get("tip_site_radius_ratio", sensor_defaults.DEFAULT_TIP_SITE_RADIUS_RATIO),
        sensor_defaults.DEFAULT_TIP_SITE_RADIUS_RATIO,
        min_value=0.0,
    )
    n1_cavity_site_radius_ratio = _coerce_float(
        params.get("n1_cavity_site_radius_ratio", sensor_defaults.DEFAULT_N1_CAVITY_SITE_RADIUS_RATIO),
        sensor_defaults.DEFAULT_N1_CAVITY_SITE_RADIUS_RATIO,
        min_value=0.0,
    )
    a2_surface_x_radius_ratio = _coerce_float(
        params.get("a2_surface_x_radius_ratio", sensor_defaults.DEFAULT_A2_SURFACE_X_RADIUS_RATIO),
        sensor_defaults.DEFAULT_A2_SURFACE_X_RADIUS_RATIO,
        min_value=0.0,
    )
    a2_surface_site_radius_ratio = _coerce_float(
        params.get("a2_surface_site_radius_ratio", sensor_defaults.DEFAULT_A2_SURFACE_SITE_RADIUS_RATIO),
        sensor_defaults.DEFAULT_A2_SURFACE_SITE_RADIUS_RATIO,
        min_value=0.0,
    )
    flex_touch_offset_m = _coerce_float(
        params.get("flex_touch_offset_m", _DEFAULT_FLEX_TOUCH_OFFSET_M),
        _DEFAULT_FLEX_TOUCH_OFFSET_M,
    )

    tip_site_radius_m = tip_radius_m * tip_site_radius_ratio
    touch_site_length_m_flex = touch_site_length_m + flex_touch_offset_m

    derived = {
        "tip_length_m": _fmt_scalar(tip_length_m),
        "tip_diameter_m": _fmt_scalar(tip_diameter_m),
        "tip_end_length_m": _fmt_scalar(tip_end_length_m),
        "distal_link_end_z": _fmt_signed(axis_sign, tip_length_m),
        "distal_link_end_z_flex": _fmt_signed(axis_sign, tip_length_m * flex_base_length_ratio),
        "flex_base_length_ratio": _fmt_scalar(flex_base_length_ratio),
        "flex_touch_offset_m": _fmt_scalar(flex_touch_offset_m),
        "tip_center_z": _fmt_signed(axis_sign, tip_end_length_m * tip_center_ratio),
        "touch_site_z": _fmt_signed(axis_sign, touch_site_length_m),
        "touch_site_z_flex": _fmt_signed(axis_sign, touch_site_length_m_flex),
        "cavity_pos_z": _fmt_signed(axis_sign, tip_end_length_m * cavity_pos_ratio),
        "ring_z": _fmt_signed(axis_sign, tip_end_length_m * ring_z_ratio),
        "shaft_radius": _fmt_scalar(tip_radius_m),
        "cap_radius": _fmt_scalar(tip_radius_m),
        "tip_site_size": _fmt_scalar(tip_site_radius_m),
        "n1_cavity_site_size": _fmt_scalar(tip_radius_m * n1_cavity_site_radius_ratio),
        "a2_surface_x": _fmt_scalar(tip_radius_m * a2_surface_x_radius_ratio),
        "a2_surface_site_size": _fmt_scalar(tip_radius_m * a2_surface_site_radius_ratio),
    }

    for key, value in derived.items():
        if key in explicit:
            continue
        params[key] = value


def _default_params(side: str, family: str, axis_sign: int) -> dict[str, Any]:
    family = _normalize_family(family)
    side = str(side or "left").strip().lower()
    if side not in {"left", "right"}:
        side = "left"

    # Group defaults by tuning concern so trial runs can focus on one block.
    axis_params: dict[str, Any] = {
        "side": side,
        "family": family,
        "tip_length_m": sensor_defaults.DEFAULT_TIP_LENGTH_M,
        "tip_diameter_m": sensor_defaults.DEFAULT_TIP_DIAMETER_M,
        "tip_center_ratio": sensor_defaults.DEFAULT_TIP_CENTER_RATIO,
        "flex_base_length_ratio": sensor_defaults.DEFAULT_FLEX_BASE_LENGTH_RATIO,
        "flex_touch_offset_m": _DEFAULT_FLEX_TOUCH_OFFSET_M,
        "touch_site_ratio": sensor_defaults.DEFAULT_TOUCH_SITE_RATIO,
        "cavity_pos_ratio": sensor_defaults.DEFAULT_CAVITY_POS_RATIO,
        "ring_z_ratio": sensor_defaults.DEFAULT_RING_Z_RATIO,
        "tip_site_radius_ratio": sensor_defaults.DEFAULT_TIP_SITE_RADIUS_RATIO,
        "n1_cavity_site_radius_ratio": sensor_defaults.DEFAULT_N1_CAVITY_SITE_RADIUS_RATIO,
        "a2_surface_x_radius_ratio": sensor_defaults.DEFAULT_A2_SURFACE_X_RADIUS_RATIO,
        "a2_surface_site_radius_ratio": sensor_defaults.DEFAULT_A2_SURFACE_SITE_RADIUS_RATIO,
        "shaft_pin_id": "1 3 5 7" if axis_sign < 0 else "0 2 4 6",
    }

    geom_params: dict[str, Any] = {
        "distal_link_mass": sensor_defaults.DEFAULT_TIP_DISTAL_LINK_MASS,
        "tip_shape": sensor_defaults.DEFAULT_TIP_SHAPE,
        "tip_dof": sensor_defaults.DEFAULT_TIP_DOF,
        "tip_dim": sensor_defaults.DEFAULT_TIP_DIM,
        "tip_mesh_file": _DEFAULT_TIP_MESH_FILE,
        "tip_mesh_scale": sensor_defaults.DEFAULT_TIP_MESH_SCALE,
        "tip_euler": "180 0 0" if axis_sign < 0 else "0 0 0",
        "tip_origin": sensor_defaults.DEFAULT_TIP_ORIGIN,
        "tip_count": sensor_defaults.DEFAULT_TIP_COUNT,
        "tip_spacing": sensor_defaults.DEFAULT_TIP_SPACING,
        "tip_soft_mass": sensor_defaults.DEFAULT_TIP_SOFT_MASS,
        "tip_radius": sensor_defaults.DEFAULT_TIP_FLEX_RADIUS,
    }

    contact_profile = sensor_defaults.default_tip_contact_profile_for_family(family)
    contact_params: dict[str, Any] = {
        "tip_contact_profile": contact_profile,
        **sensor_defaults.tip_contact_profile_params(contact_profile),
    }

    sensing_params: dict[str, Any] = {
        "touch_site_rgba": "1 1 0 0.25",
        "tip_site_size": "0.012",
        "n1_cavity_site_size": "0.0016",
        "n1_cavity_site_rgba": "1 0.7 0.2 0.95",
        "a2_surface_x": "0.004",
        "a2_surface_site_size": "0.0013",
        "a2_surface_0_rgba": "1 0.3 0.3 0.9",
        "a2_surface_1_rgba": "0.3 1 0.3 0.9",
        "a2_surface_2_rgba": "0.3 0.5 1 0.9",
        "a2_surface_3_rgba": "1 1 0.3 0.9",
    }

    material_profile = sensor_defaults.default_tip_material_profile_for_family(family)
    material_params: dict[str, Any] = {
        "tip_material_profile": material_profile,
        **sensor_defaults.tip_material_profile_params(material_profile),
        "poisson": "0.35",
    }

    params: dict[str, Any] = {
        **axis_params,
        **geom_params,
        **contact_params,
        **sensing_params,
        **material_params,
    }

    if side == "left":
        params["tip_contype"] = "2"
        base_shaft_rgba = "0.45 0.78 0.92 1"
        base_tip_rgba = "0.45 0.78 0.92 1"
    else:
        params["tip_contype"] = "8"
        base_shaft_rgba = "0.35 0.78 0.55 1"
        base_tip_rgba = "0.35 0.78 0.55 1"

    params["shaft_rgba"] = base_shaft_rgba
    params["tip_rgba"] = base_tip_rgba

    _apply_parametric_geometry(
        params,
        axis_sign=axis_sign,
        body_type=sensor_defaults.DEFAULT_TIP_BODY_TYPE,
        explicit_keys=set(),
    )

    if family == "N1":
        if side == "left":
            params["shaft_rgba"] = "0.88 0.56 0.30 0.9"
            params["tip_rgba"] = "0.92 0.62 0.35 0.9"
        else:
            params["shaft_rgba"] = "0.89 0.60 0.36 0.9"
            params["tip_rgba"] = "0.92 0.66 0.40 0.9"
    elif family == "A2":
        if side == "left":
            params["shaft_rgba"] = "0.28 0.68 0.85 0.86"
            params["tip_rgba"] = "0.34 0.74 0.89 0.86"
        else:
            params["shaft_rgba"] = "0.32 0.72 0.88 0.86"
            params["tip_rgba"] = "0.38 0.78 0.91 0.86"
    elif family == "P1":
        if side == "left":
            params["shaft_rgba"] = "0.76 0.76 0.80 0.9"
            params["tip_rgba"] = "0.82 0.82 0.86 0.9"
        else:
            params["shaft_rgba"] = "0.70 0.74 0.76 0.9"
            params["tip_rgba"] = "0.76 0.79 0.81 0.9"

    return params


def _inject_scalar_model_fields(params: dict[str, Any], sensor_model_cfg: Mapping[str, Any]) -> None:
    for key, value in sensor_model_cfg.items():
        if key in {
            "model",
            "channel",
            "processor",
            "xml",
            "tip_xml",
            "xml_params",
            "tip_xml_params",
            "tip_body",
            "tip_body_type",
        }:
            continue
        if isinstance(value, (str, int, float, bool)):
            params[str(key)] = value

    for section in ("analytical", "surrogate", "passive"):
        payload = sensor_model_cfg.get(section)
        if not isinstance(payload, Mapping):
            continue
        for key, value in payload.items():
            if isinstance(value, (str, int, float, bool)):
                params[f"{section}_{key}"] = value


def _template_and_params_overrides(
    sensor_model_cfg: Mapping[str, Any] | None,
    family: str,
) -> tuple[str | None, str | None, dict[str, Any], str]:
    if not isinstance(sensor_model_cfg, Mapping):
        return None, None, {}, sensor_defaults.DEFAULT_TIP_BODY_TYPE

    family = _normalize_family(family)
    params: dict[str, Any] = {}
    template_xml: str | None = None
    template_key: str | None = None
    body_type: str = _normalize_tip_body_type(
        sensor_model_cfg.get("tip_body", sensor_model_cfg.get("tip_body_type"))
    )

    def _merge_params(candidate: Any) -> None:
        if isinstance(candidate, Mapping):
            params.update({str(k): v for k, v in candidate.items()})

    _merge_params(sensor_model_cfg.get("xml_params"))
    _merge_params(sensor_model_cfg.get("tip_xml_params"))

    for container_name in ("xml", "tip_xml"):
        container = _as_mapping(sensor_model_cfg.get(container_name))
        if "body_type" in container:
            body_type = _normalize_tip_body_type(container.get("body_type"))
        elif "tip_body" in container:
            body_type = _normalize_tip_body_type(container.get("tip_body"))

        raw_contact_profile = container.get("tip_contact_profile", container.get("contact_profile"))
        if isinstance(raw_contact_profile, (str, int, float, bool)):
            params["tip_contact_profile"] = raw_contact_profile

        raw_material_profile = container.get("tip_material_profile", container.get("material_profile"))
        if isinstance(raw_material_profile, (str, int, float, bool)):
            params["tip_material_profile"] = raw_material_profile

        _merge_params(container.get("params"))
        _merge_params(container.get("parameters"))

        family_params = container.get("families")
        if isinstance(family_params, Mapping):
            _merge_params(_as_mapping(family_params.get(family)))
            _merge_params(_as_mapping(family_params.get(family.lower())))

        _merge_params(container.get(f"{family.lower()}_params"))

        raw_template = container.get("template")
        if isinstance(raw_template, str) and raw_template.strip():
            if "<" in raw_template:
                template_xml = raw_template
            else:
                template_key = raw_template

        raw_template_key = container.get("template_key")
        if isinstance(raw_template_key, str) and raw_template_key.strip():
            template_key = raw_template_key

    top_template = sensor_model_cfg.get("tip_xml_template")
    if isinstance(top_template, str) and top_template.strip():
        if "<" in top_template:
            template_xml = top_template
        else:
            template_key = top_template

    top_template_key = sensor_model_cfg.get("tip_template_key")
    if isinstance(top_template_key, str) and top_template_key.strip():
        template_key = top_template_key

    _inject_scalar_model_fields(params, sensor_model_cfg)
    return template_xml, template_key, params, body_type


def _resolve_template(
    family: str,
    body_type: str,
    template_xml: str | None,
    template_key: str | None,
) -> str:
    if isinstance(template_xml, str) and template_xml.strip():
        return template_xml

    resolved_family = _normalize_family(family)
    resolved_body_type = _normalize_tip_body_type(body_type)

    if isinstance(template_key, str) and template_key.strip():
        raw_key = str(template_key).strip()
        if ":" in raw_key:
            key_family_raw, key_body_raw = raw_key.split(":", 1)
            resolved_family = _normalize_family(key_family_raw)
            resolved_body_type = _normalize_tip_body_type(key_body_raw)
        elif "/" in raw_key:
            key_family_raw, key_body_raw = raw_key.split("/", 1)
            resolved_family = _normalize_family(key_family_raw)
            resolved_body_type = _normalize_tip_body_type(key_body_raw)
        else:
            resolved_family = _normalize_family(raw_key)

    family_templates = _FAMILY_TEMPLATES.get(resolved_family, _FAMILY_TEMPLATES["IDEAL"])
    return family_templates.get(resolved_body_type, family_templates[_TIP_BODY_FLEXCOMP])


def render_tip_xml_fragment(
    *,
    side: str,
    family: str,
    axis_sign: int,
    sensor_model_cfg: Mapping[str, Any] | None = None,
) -> str:
    """Render one tip-block XML fragment for a side/family with parameter overrides.

    Supported override locations inside `sensor_model_cfg`:
    - `tip_xml.params` or `xml.params`: direct key-value overrides.
    - `tip_xml.template` / `tip_xml.template_key`: custom XML block string or family key.
    - `tip_xml.families.<FAMILY>`: family-specific parameter block.
    - top-level `tip_xml_params` / `xml_params`.

    Parametric geometry keys (recommended):
    - `tip_length_m`, `tip_diameter_m`
    - `tip_center_ratio`, `touch_site_ratio`
    - `tip_site_radius_ratio`

    Changing `tip_length_m` updates dependent Z positions (`distal_link_end_z`,
    `tip_center_z`, `touch_site_z`, `cavity_pos_z`, `ring_z`) unless explicitly
    overridden. Changing `tip_diameter_m` updates `shaft_radius`, `cap_radius`,
    and sensor marker sizes by ratio defaults.

    Any scalar fields in the model config are also exposed as template parameters,
    including prefixed keys from `analytical.*`, `surrogate.*`, and `passive.*`.
    """

    normalized_family = _normalize_family(family)
    params = _default_params(side=side, family=normalized_family, axis_sign=axis_sign)
    template_xml, template_key, model_params, body_type = _template_and_params_overrides(sensor_model_cfg, normalized_family)
    params.update(model_params)
    _apply_contact_profile_defaults(
        params,
        family=normalized_family,
        explicit_keys=set(model_params.keys()),
    )
    _apply_material_profile_defaults(
        params,
        family=normalized_family,
        explicit_keys=set(model_params.keys()),
    )
    _apply_parametric_geometry(
        params,
        axis_sign=axis_sign,
        body_type=body_type,
        explicit_keys=set(model_params.keys()),
    )

    template = _resolve_template(normalized_family, body_type, template_xml, template_key)
    return template.format_map(_SafeFormatDict(params))


__all__ = ["render_tip_xml_fragment"]
