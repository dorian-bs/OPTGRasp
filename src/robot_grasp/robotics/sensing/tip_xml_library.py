"""Editable XML library for modular fingertip tip-block injection.

This module intentionally keeps explicit per-family XML snippets so users can
modify tip block geometry/material/contact directly without going through a
complex builder.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping

from robot_grasp.config.paths import ASSETS_DIR


_MODELED_FAMILIES = {"P1", "N1", "A2"}
_DEFAULT_TIP_MESH_FILE = str((Path(ASSETS_DIR) / "mesh" / "fingeritp.obj").resolve())


_IDEAL_TEMPLATE = """\
<geom name="{side}_tip_shaft_geom" type="cylinder" fromto="0 0 0 0 0 {shaft_end_z}" size="{shaft_radius}" rgba="{shaft_rgba}"
      solref="{solref}" solimp="{solimp}" friction="{friction}" mass="{shaft_mass}"/>
<geom name="{side}_tip_cap_geom" type="sphere" pos="0 0 {cap_center_z}" size="{cap_radius}" rgba="{cap_rgba}"
      solref="{solref}" solimp="{solimp}" friction="{friction}" mass="{cap_mass}"/>
<site name="site_touch_{side}_tip" pos="0 0 {touch_site_z}" size="{tip_site_size}" type="sphere" rgba="{touch_site_rgba}"/>
"""


_P1_TEMPLATE = """\
<geom name="{side}_distal_link_geom" type="cylinder" fromto="0 0 0 0 0 {distal_link_end_z}" size="{shaft_radius}" rgba="{shaft_rgba}"
    solref="{solref}" solimp="{solimp}" friction="{friction}" mass="{distal_link_mass}"/>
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
<site name="site_touch_{side}_tip" pos="0 0 {touch_site_z}" size="{tip_site_size}" type="sphere" rgba="{touch_site_rgba}"/>
"""


_N1_TEMPLATE = """\
<geom name="{side}_distal_link_geom" type="cylinder" fromto="0 0 0 0 0 {distal_link_end_z}" size="{shaft_radius}" rgba="{shaft_rgba}"
    solref="{solref}" solimp="{solimp}" friction="{friction}" mass="{distal_link_mass}"/>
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
<site name="site_touch_{side}_tip" pos="0 0 {touch_site_z}" size="{tip_site_size}" type="sphere" rgba="{touch_site_rgba}"/>
<site name="{side}_n1_cavity_site" pos="0 0 {cavity_pos_z}" size="{n1_cavity_site_size}" rgba="{n1_cavity_site_rgba}"/>
"""


_A2_TEMPLATE = """\
<geom name="{side}_distal_link_geom" type="cylinder" fromto="0 0 0 0 0 {distal_link_end_z}" size="{shaft_radius}" rgba="{shaft_rgba}"
    solref="{solref}" solimp="{solimp}" friction="{friction}" mass="{distal_link_mass}"/>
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
<site name="site_touch_{side}_tip" pos="0 0 {touch_site_z}" size="{tip_site_size}" type="sphere" rgba="{touch_site_rgba}"/>
<site name="{side}_a2_surface_0" pos="{a2_surface_x} 0 {ring_z}" size="{a2_surface_site_size}" rgba="{a2_surface_0_rgba}"/>
<site name="{side}_a2_surface_1" pos="0 {a2_surface_x} {ring_z}" size="{a2_surface_site_size}" rgba="{a2_surface_1_rgba}"/>
<site name="{side}_a2_surface_2" pos="-{a2_surface_x} 0 {ring_z}" size="{a2_surface_site_size}" rgba="{a2_surface_2_rgba}"/>
<site name="{side}_a2_surface_3" pos="0 -{a2_surface_x} {ring_z}" size="{a2_surface_site_size}" rgba="{a2_surface_3_rgba}"/>
"""


_TEMPLATES = {
    "IDEAL": _IDEAL_TEMPLATE,
    "P1": _P1_TEMPLATE,
    "N1": _N1_TEMPLATE,
    "A2": _A2_TEMPLATE,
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


def _normalize_family(family: str) -> str:
    upper = str(family or "").strip().upper()
    if upper in _MODELED_FAMILIES:
        return upper
    if upper == "IDEAL":
        return "IDEAL"
    return "IDEAL"


def _default_params(side: str, family: str, axis_sign: int) -> dict[str, Any]:
    family = _normalize_family(family)
    side = str(side or "left").strip().lower()
    if side not in {"left", "right"}:
        side = "left"

    # Group defaults by tuning concern so trial runs can focus on one block.
    axis_params: dict[str, Any] = {
        "side": side,
        "family": family,
        "shaft_end_z": _fmt_signed(axis_sign, 0.055),
        "cap_center_z": _fmt_signed(axis_sign, 0.055),
        "touch_site_z": _fmt_signed(axis_sign, 0.055),
        "tip_center_z": _fmt_signed(axis_sign, 0.032),
        "distal_link_end_z": _fmt_signed(axis_sign, 0.0275),
        "cavity_pos_z": _fmt_signed(axis_sign, 0.0045),
        "ring_z": _fmt_signed(axis_sign, 0.0600),
        "shaft_pin_id": "1 3 5 7" if axis_sign < 0 else "0 2 4 6",
    }

    geom_params: dict[str, Any] = {
        "shaft_radius": "0.0125",
        "cap_radius": "0.0125",
        "shaft_mass": "0.070",
        "cap_mass": "0.030",
        "distal_link_mass": "0.018",
        "tip_shape": "mesh",
        "tip_dof": "trilinear",
        "tip_dim": "3",
        "tip_mesh_file": _DEFAULT_TIP_MESH_FILE,
        "tip_mesh_scale": "0.01 0.01 0.01",
        "tip_euler": "180 0 0" if axis_sign < 0 else "0 0 0",
        "tip_origin": "0 0 1.875",
        "tip_count": "6 6 12",
        "tip_spacing": "0.005 0.005 0.0035",
        "tip_soft_mass": "0.012",
        "tip_radius": "0.00",
    }

    contact_params: dict[str, Any] = {
        "solref": "0.02 1",
        "solimp": "0.9 0.95 0.001 0.5 2",
        "friction": "1.2 0.2 0.0002",
        "conaffinity": "1",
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

    material_params: dict[str, Any] = {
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
        ideal_shaft_rgba = "0.45 0.78 0.92 1"
        ideal_cap_rgba = "0.45 0.78 0.92 1"
    else:
        params["tip_contype"] = "8"
        ideal_shaft_rgba = "0.35 0.78 0.55 1"
        ideal_cap_rgba = "0.35 0.78 0.55 1"

    params["shaft_rgba"] = ideal_shaft_rgba
    params["cap_rgba"] = ideal_cap_rgba
    params["tip_rgba"] = ideal_cap_rgba

    if family == "N1":
        params["young"] = "5e4"
        params["damping"] = "0.08"
        if side == "left":
            params["shaft_rgba"] = "0.88 0.56 0.30 0.9"
            params["cap_rgba"] = "0.95 0.68 0.40 0.9"
            params["tip_rgba"] = "0.92 0.62 0.35 0.9"
        else:
            params["shaft_rgba"] = "0.89 0.60 0.36 0.9"
            params["cap_rgba"] = "0.95 0.72 0.45 0.9"
            params["tip_rgba"] = "0.92 0.66 0.40 0.9"
    elif family == "A2":
        params["young"] = "8.5e3"
        params["damping"] = "0.09"
        if side == "left":
            params["shaft_rgba"] = "0.28 0.68 0.85 0.86"
            params["cap_rgba"] = "0.38 0.78 0.92 0.86"
            params["tip_rgba"] = "0.34 0.74 0.89 0.86"
        else:
            params["shaft_rgba"] = "0.32 0.72 0.88 0.86"
            params["cap_rgba"] = "0.42 0.82 0.94 0.86"
            params["tip_rgba"] = "0.38 0.78 0.91 0.86"
    elif family == "P1":
        params["young"] = "3.2e4"
        params["damping"] = "0.07"
        if side == "left":
            params["shaft_rgba"] = "0.76 0.76 0.80 0.9"
            params["cap_rgba"] = "0.86 0.86 0.90 0.9"
            params["tip_rgba"] = "0.82 0.82 0.86 0.9"
        else:
            params["shaft_rgba"] = "0.70 0.74 0.76 0.9"
            params["cap_rgba"] = "0.80 0.84 0.86 0.9"
            params["tip_rgba"] = "0.76 0.79 0.81 0.9"

    return params


def _inject_scalar_model_fields(params: dict[str, Any], sensor_model_cfg: Mapping[str, Any]) -> None:
    for key, value in sensor_model_cfg.items():
        if key in {"model", "channel", "processor", "xml", "tip_xml", "xml_params", "tip_xml_params"}:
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
) -> tuple[str | None, str | None, dict[str, Any]]:
    if not isinstance(sensor_model_cfg, Mapping):
        return None, None, {}

    family = _normalize_family(family)
    params: dict[str, Any] = {}
    template_xml: str | None = None
    template_key: str | None = None

    def _merge_params(candidate: Any) -> None:
        if isinstance(candidate, Mapping):
            params.update({str(k): v for k, v in candidate.items()})

    _merge_params(sensor_model_cfg.get("xml_params"))
    _merge_params(sensor_model_cfg.get("tip_xml_params"))

    for container_name in ("xml", "tip_xml"):
        container = _as_mapping(sensor_model_cfg.get(container_name))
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
    return template_xml, template_key, params


def _resolve_template(family: str, template_xml: str | None, template_key: str | None) -> str:
    if isinstance(template_xml, str) and template_xml.strip():
        return template_xml

    if isinstance(template_key, str) and template_key.strip():
        key = _normalize_family(template_key)
        return _TEMPLATES.get(key, _TEMPLATES[family])

    return _TEMPLATES[family]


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

    Any scalar fields in the model config are also exposed as template parameters,
    including prefixed keys from `analytical.*`, `surrogate.*`, and `passive.*`.
    """

    normalized_family = _normalize_family(family)
    params = _default_params(side=side, family=normalized_family, axis_sign=axis_sign)
    template_xml, template_key, model_params = _template_and_params_overrides(sensor_model_cfg, normalized_family)
    params.update(model_params)

    template = _resolve_template(normalized_family, template_xml, template_key)
    return template.format_map(_SafeFormatDict(params))


__all__ = ["render_tip_xml_fragment"]
