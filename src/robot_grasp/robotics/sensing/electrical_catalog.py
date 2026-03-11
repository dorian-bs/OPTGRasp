"""Catalog helpers for explicit electrical sensor physics models."""

from __future__ import annotations

from pathlib import Path


ELECTRICAL_MODEL_IDS: tuple[str, ...] = (
    "A1_electrical_surface",
    "F1_electrical_bridge",
    "R1_electrical_quadrant",
)


ELECTRICAL_PROCESSOR_HINTS: set[str] = {
    "electrical",
    "electrical_capacitive",
    "electrical_piezoresistive",
    "electrical_piezoelectric",
}


def _canonical(model_name: str) -> str:
    stem = Path(str(model_name or "").strip()).stem
    if stem.lower().startswith("sensor_"):
        stem = stem[len("sensor_") :]
    return str(stem)


def infer_electrical_family(model_name: str) -> str:
    model = _canonical(model_name)
    if not model:
        return ""
    return str(model.split("_", 1)[0]).upper()


def is_electrical_model_id(model_name: str) -> bool:
    return _canonical(model_name) in set(ELECTRICAL_MODEL_IDS)


def default_geometry_for_electrical_model(model_name: str) -> str:
    model = _canonical(model_name)
    family = infer_electrical_family(model)

    if model == "A1_electrical_surface" or family in {"A1", "A2", "G1", "Q1"}:
        return "A1_surface_ring8"
    if model == "F1_electrical_bridge" or family in {"F1", "F2"}:
        return "F1_triax_3site"
    if model == "R1_electrical_quadrant" or family in {"R1", "B1", "Z1"}:
        return "R1_quadrant_4site"
    return "generic_center"


def default_circuit_for_electrical_model(model_name: str) -> str:
    model = _canonical(model_name)
    if model == "A1_electrical_surface":
        return "capacitive_ac"
    if model == "F1_electrical_bridge":
        return "piezoresistive_bridge"
    if model == "R1_electrical_quadrant":
        return "piezoresistive_bridge"

    family = infer_electrical_family(model)
    if family in {"A1", "A2", "G1", "Q1"}:
        return "capacitive_ac"
    if family in {"F1", "F2", "R1", "B1", "Z1"}:
        return "piezoresistive_bridge"
    return "piezoresistive_bridge"
