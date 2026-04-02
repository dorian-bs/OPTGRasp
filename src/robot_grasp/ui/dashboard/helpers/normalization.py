from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from typing import Any

import numpy as np


def clamp_float(value: Any, lo: float, hi: float, fallback: float) -> float:
    """Parse and clamp a float-like value with a deterministic fallback."""
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        parsed = float(fallback)
    return float(np.clip(parsed, float(lo), float(hi)))


def clamp_int(value: Any, lo: int, hi: int, fallback: int) -> int:
    """Parse and clamp an int-like value with a deterministic fallback."""
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        parsed = int(fallback)
    return int(np.clip(parsed, int(lo), int(hi)))


def normalize_range_pair(
    raw_values: Iterable[Any] | None,
    *,
    hard_lo: float,
    hard_hi: float,
    fallback_lo: float,
    fallback_hi: float,
    as_int: bool,
) -> tuple[float, float] | tuple[int, int]:
    """Normalize a two-value range payload from UI controls.

    Values are clipped to hard bounds and returned as an ordered low/high pair.
    """
    try:
        values = list(raw_values or [])
    except TypeError:
        values = []
    if len(values) < 2:
        lo_value = fallback_lo
        hi_value = fallback_hi
    else:
        lo_value, hi_value = values[0], values[1]

    if as_int:
        lo_i = clamp_int(lo_value, int(hard_lo), int(hard_hi), int(fallback_lo))
        hi_i = clamp_int(hi_value, int(hard_lo), int(hard_hi), int(fallback_hi))
        return tuple(sorted((lo_i, hi_i)))

    lo_f = clamp_float(lo_value, float(hard_lo), float(hard_hi), float(fallback_lo))
    hi_f = clamp_float(hi_value, float(hard_lo), float(hard_hi), float(fallback_hi))
    return tuple(sorted((lo_f, hi_f)))


def canonical_choice(value: Any, allowed: Sequence[str], fallback: str, *, lowercase: bool = False) -> str:
    """Canonicalize text values to a constrained set, preserving backward compatibility."""
    text = str(value or "").strip()
    if lowercase:
        text = text.lower()
        allowed_set = {str(v).strip().lower() for v in allowed}
        return text if text in allowed_set else str(fallback).strip().lower()

    allowed_set = {str(v) for v in allowed}
    return text if text in allowed_set else str(fallback)


def normalize_plot_slot_assignments(
    raw_assignments: Mapping[str, Any] | None,
    *,
    default_assignments: Mapping[str, str],
    slot_keys: Sequence[str],
    valid_plot_keys: Sequence[str],
) -> dict[str, str]:
    """Return valid and unique plot assignments for dashboard slots."""
    merged = dict(default_assignments)
    raw = dict(raw_assignments or {})
    valid_set = {str(v) for v in valid_plot_keys}

    for slot_key in slot_keys:
        value = raw.get(slot_key, merged.get(slot_key))
        if isinstance(value, str) and value in valid_set:
            merged[slot_key] = str(value)

    used: set[str] = set()
    for slot_key in slot_keys:
        picked = str(merged.get(slot_key, ""))
        if picked in valid_set and picked not in used:
            used.add(picked)
            continue

        for candidate in valid_plot_keys:
            candidate_str = str(candidate)
            if candidate_str in used:
                continue
            merged[slot_key] = candidate_str
            used.add(candidate_str)
            break

    return merged
