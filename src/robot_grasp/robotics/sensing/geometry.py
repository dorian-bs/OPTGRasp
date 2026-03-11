"""Geometry-bank parsing and multi-site response helpers for tactile sensors."""

from __future__ import annotations

import math
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Mapping

import numpy as np

from robot_grasp.robotics.sensing.electrical_catalog import default_geometry_for_electrical_model


def _as_float(value: Any, default: float) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return float(default)


def _parse_xyz(text: str | None, default: tuple[float, float, float] = (0.0, 0.0, 0.0)) -> tuple[float, float, float]:
    if not text:
        return default
    toks = str(text).replace(",", " ").split()
    if len(toks) < 3:
        return default
    try:
        return float(toks[0]), float(toks[1]), float(toks[2])
    except (TypeError, ValueError):
        return default


@dataclass
class SensorGeometrySite:
    name: str
    pos_m: tuple[float, float, float]
    area_scale: float = 1.0
    normal_gain: float = 1.0
    shear_gain: float = 0.0
    sensitivity: float = 1.0


@dataclass
class SensorGeometrySpec:
    geometry_id: str
    dof: str
    tip_radius_m: float
    spread_sigma_m: float
    sites: tuple[SensorGeometrySite, ...]

    @classmethod
    def default(cls) -> "SensorGeometrySpec":
        return cls(
            geometry_id="generic_center",
            dof="1d",
            tip_radius_m=0.008,
            spread_sigma_m=0.003,
            sites=(
                SensorGeometrySite(
                    name="center",
                    pos_m=(0.0, 0.0, 0.0),
                    area_scale=1.0,
                    normal_gain=1.0,
                    shear_gain=0.0,
                    sensitivity=1.0,
                ),
            ),
        )

    def _sanitize_contact_xy(self, contact_xy: Iterable[float] | None) -> tuple[float, float]:
        if contact_xy is None:
            return 0.0, 0.0

        vals = [float(v) for v in contact_xy]
        if len(vals) < 2:
            return 0.0, 0.0

        x, y = float(vals[0]), float(vals[1])

        if max(abs(x), abs(y)) <= 1.2:
            x *= self.tip_radius_m
            y *= self.tip_radius_m

        return x, y

    def site_weights(self, contact_xy: Iterable[float] | None = None) -> np.ndarray:
        cx, cy = self._sanitize_contact_xy(contact_xy)
        sigma = max(1e-6, float(self.spread_sigma_m))

        weights = []
        for site in self.sites:
            sx, sy, _ = site.pos_m
            dist2 = (float(sx) - cx) ** 2 + (float(sy) - cy) ** 2
            locality = math.exp(-0.5 * dist2 / (sigma * sigma))
            weights.append(max(0.0, float(site.area_scale)) * locality)

        out = np.asarray(weights, dtype=np.float64)
        norm = float(np.sum(out))
        if norm <= 1e-12:
            return np.full((len(self.sites),), 1.0 / max(1, len(self.sites)), dtype=np.float64)
        return out / norm

    def site_stimulus(
        self,
        normal_force_n: float,
        shear_xy_n: Iterable[float] | None = None,
        contact_xy: Iterable[float] | None = None,
    ) -> np.ndarray:
        fn = max(0.0, float(normal_force_n))
        sh = np.asarray(list(shear_xy_n) if shear_xy_n is not None else [0.0, 0.0], dtype=np.float64).reshape(-1)
        sx = float(sh[0]) if sh.size > 0 else 0.0
        sy = float(sh[1]) if sh.size > 1 else 0.0

        dof = str(self.dof or "1d").strip().lower()
        if dof in {"1", "1d", "normal", "scalar"}:
            sx, sy = 0.0, 0.0
        elif dof in {"2", "2d", "planar"}:
            sy = 0.0

        shear_mag = float(np.hypot(sx, sy))

        weights = self.site_weights(contact_xy=contact_xy)
        out = np.zeros((len(self.sites),), dtype=np.float64)

        for idx, site in enumerate(self.sites):
            radial = np.asarray(site.pos_m[:2], dtype=np.float64)
            radial_norm = float(np.linalg.norm(radial))
            if radial_norm <= 1e-12:
                shear_proj = shear_mag
            else:
                radial_u = radial / radial_norm
                shear_proj = abs((sx * radial_u[0]) + (sy * radial_u[1]))

            val = (
                weights[idx] * float(site.sensitivity) * (
                    float(site.normal_gain) * fn
                    + float(site.shear_gain) * shear_proj
                )
            )
            out[idx] = max(0.0, float(val))

        return out


def _geometry_root(data_dir) -> Path:
    return Path(data_dir) / "sensor_geometry"


def list_sensor_geometry_options(data_dir) -> list[str]:
    root = _geometry_root(data_dir)
    if not root.exists():
        return ["generic_center"]

    out = {"generic_center"}
    for xml_path in root.rglob("*.xml"):
        stem = str(xml_path.stem)
        if stem:
            out.add(stem)
    return sorted(out)


def resolve_sensor_geometry_xml_path(geometry_name: str, data_dir) -> Path | None:
    name = str(geometry_name or "").strip()
    if not name or name == "generic_center":
        return None

    root = _geometry_root(data_dir)
    if not root.exists():
        return None

    direct = root / f"{Path(name).stem}.xml"
    if direct.exists():
        return direct

    needle = f"{Path(name).stem}.xml".lower()
    for xml_path in root.rglob("*.xml"):
        if xml_path.name.lower() == needle:
            return xml_path
    return None


def load_sensor_geometry(
    *,
    data_dir,
    model_name: str = "",
    geometry_config: Mapping[str, Any] | str | None = None,
) -> SensorGeometrySpec:
    if isinstance(geometry_config, Mapping):
        geometry_name = str(geometry_config.get("model", geometry_config.get("name", "")) or "").strip()
    else:
        geometry_name = str(geometry_config or "").strip()

    if not geometry_name:
        geometry_name = default_geometry_for_electrical_model(model_name)

    path = resolve_sensor_geometry_xml_path(geometry_name, data_dir)
    if path is None:
        return SensorGeometrySpec.default()

    try:
        root = ET.parse(path).getroot()
    except (ET.ParseError, OSError, ValueError):
        return SensorGeometrySpec.default()

    if root.tag != "sensor_geometry":
        return SensorGeometrySpec.default()

    geometry_id = str(root.get("id", path.stem) or path.stem)
    dof = str(root.get("dof", "1d") or "1d").strip().lower()
    tip_radius = _as_float(root.get("tip_radius_m"), 0.008)
    sigma = _as_float(root.get("spread_sigma_m"), 0.003)

    sites: list[SensorGeometrySite] = []
    for node in root.findall("site"):
        sites.append(
            SensorGeometrySite(
                name=str(node.get("name", f"site_{len(sites)}") or f"site_{len(sites)}"),
                pos_m=_parse_xyz(node.get("pos")),
                area_scale=max(0.0, _as_float(node.get("area_scale"), 1.0)),
                normal_gain=_as_float(node.get("normal_gain"), 1.0),
                shear_gain=max(0.0, _as_float(node.get("shear_gain"), 0.0)),
                sensitivity=max(0.0, _as_float(node.get("sensitivity"), 1.0)),
            )
        )

    if not sites:
        return SensorGeometrySpec.default()

    return SensorGeometrySpec(
        geometry_id=geometry_id,
        dof=dof,
        tip_radius_m=max(1e-5, float(tip_radius)),
        spread_sigma_m=max(1e-5, float(sigma)),
        sites=tuple(sites),
    )
