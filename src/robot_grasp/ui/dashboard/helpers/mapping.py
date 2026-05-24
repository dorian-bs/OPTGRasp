"""Runtime module for robot_grasp.ui.dashboard.helpers.mapping.

Role in runtime architecture:
    Implements dashboard interaction, layout, persistence, and visualization adapters.
Key collaborators:
    - `robot_grasp.config.paths.ROOT_DIR`
    - `robot_grasp.config.runtime_logging.log_event`
Invariants and safety constraints:
    - Preserve lock-safe SharedState access boundaries between UI and physics threads.
    - Keep runtime state transitions explicit and deterministic across reset/start/stop operations.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence


def sensor_sync_group_signature(
    sensor_name: str,
    *,
    modality_token_map: Sequence[tuple[str, Sequence[str]]],
    descriptor_tokens: Sequence[str],
    side_tokens: set[str],
) -> str:
    """Build a stable group signature for synchronized sensor edits."""
    tokens = [tok for tok in re.split(r"[^a-z0-9]+", str(sensor_name or "").lower()) if tok]
    if not tokens:
        return "generic:default"

    token_set = set(tokens)
    modality = "generic"
    for candidate_modality, candidate_tokens in modality_token_map:
        if any(tok in token_set for tok in candidate_tokens):
            modality = candidate_modality
            break

    descriptors = [tok for tok in descriptor_tokens if tok in token_set]
    if not descriptors:
        filtered = [tok for tok in tokens if tok not in side_tokens and not tok.isdigit()]
        descriptors = filtered[:2] if filtered else ["default"]

    return f"{modality}:{'_'.join(descriptors)}"


def sensor_sync_group_map(
    sensor_names: Iterable[str],
    *,
    modality_token_map: Sequence[tuple[str, Sequence[str]]],
    descriptor_tokens: Sequence[str],
    side_tokens: set[str],
) -> dict[str, list[str]]:
    """Group sensor names by sync signature."""
    groups: dict[str, list[str]] = {}
    for sensor_name in list(sensor_names or []):
        key = sensor_sync_group_signature(
            str(sensor_name),
            modality_token_map=modality_token_map,
            descriptor_tokens=descriptor_tokens,
            side_tokens=side_tokens,
        )
        groups.setdefault(key, []).append(str(sensor_name))
    return groups


def sensor_sync_representatives(
    sensor_names: Iterable[str],
    *,
    modality_token_map: Sequence[tuple[str, Sequence[str]]],
    descriptor_tokens: Sequence[str],
    side_tokens: set[str],
) -> list[str]:
    """Return one stable representative per synchronized sensor group."""
    groups = sensor_sync_group_map(
        sensor_names,
        modality_token_map=modality_token_map,
        descriptor_tokens=descriptor_tokens,
        side_tokens=side_tokens,
    )
    return [members[0] for members in groups.values() if members]


def synced_sensor_peers_for_source(
    src_sensor: str,
    candidate_names: Iterable[str],
    *,
    modality_token_map: Sequence[tuple[str, Sequence[str]]],
    descriptor_tokens: Sequence[str],
    side_tokens: set[str],
) -> list[str]:
    """Resolve synchronized peers for one sensor with deterministic ordering."""
    source = str(src_sensor or "").strip()
    if not source:
        return []

    groups = sensor_sync_group_map(
        candidate_names,
        modality_token_map=modality_token_map,
        descriptor_tokens=descriptor_tokens,
        side_tokens=side_tokens,
    )
    src_key = sensor_sync_group_signature(
        source,
        modality_token_map=modality_token_map,
        descriptor_tokens=descriptor_tokens,
        side_tokens=side_tokens,
    )
    peers = list(groups.get(src_key, []))
    if source not in peers:
        peers.append(source)
    return sorted(set(peers))


def sensor_row_label(
    sensor_name: str,
    *,
    sync_all: bool,
    group_map: Mapping[str, Sequence[str]],
    modality_token_map: Sequence[tuple[str, Sequence[str]]],
    descriptor_tokens: Sequence[str],
    side_tokens: set[str],
) -> str:
    """Create row labels that include sync-group cardinality when enabled."""
    label = str(sensor_name or "")
    if not sync_all:
        return label

    key = sensor_sync_group_signature(
        label,
        modality_token_map=modality_token_map,
        descriptor_tokens=descriptor_tokens,
        side_tokens=side_tokens,
    )
    members = list(group_map.get(key, []))
    if len(members) <= 1:
        return label
    return f"{label} ({len(members)} synced)"


def short_token(token: str) -> str:
    """Convert long optimization field names into compact plot labels."""
    raw = str(token or "").strip()
    if not raw:
        return "?"

    aliases = {
        "young": "E",
        "damping": "dmp",
        "poisson": "nu",
        "family": "fam",
        "sensor_group": "sg",
        "scenario_id": "sc",
        "controller_type": "ct",
        "controller_sampling_rate_hz": "fs",
        "controller_input_filter_method": "filt",
        "controller_input_filter_alpha": "alpha",
        "controller_input_filter_beta": "beta",
        "controller_input_filter_gamma": "gamma",
        "pre_contact_velocity_scale": "pc_vel",
        "pid_kp": "kp",
        "pid_ki": "ki",
        "pid_kd": "kd",
        "mpc_q": "Q",
        "mpc_r": "R",
        "mpc_lf": "Lf",
        "mpc_ld": "Ld",
        "mpc_horizon": "N",
        "tip_material_profile": "mat",
        "noise_quality_preset": "nq",
        "object_material_preset": "omat",
        "object_material_prese": "omat",
        "object_young": "oE",
        "object_damping": "odmp",
        "object_poisson": "onu",
    }
    if raw in aliases:
        return aliases[raw]

    out = raw
    for src, dst in (
        ("optimization_", ""),
        ("controller_", "c_"),
        ("material_", "m_"),
        ("sensor_", "s_"),
        ("scenario_", "sc_"),
    ):
        out = out.replace(src, dst)

    if len(out) > 14:
        out = out[:14]
    return out


def short_category(token: str) -> str:
    """Convert category values into compact legend labels."""
    raw = str(token or "").strip()
    if not raw:
        return "?"

    aliases = {
        "manual_hold": "hold",
        "grip_pulses": "pulse",
        "ideal": "id",
        "low": "lo",
        "medium": "med",
        "high": "hi",
    }
    if raw in aliases:
        return aliases[raw]
    if len(raw) <= 10:
        return raw
    return raw[:10]


def numeric_label(key: str) -> str:
    """Label used for numeric optimization evolution series."""
    return f"{short_token(key)}~"


def categorical_label(param: str, category: str) -> str:
    """Label used for categorical optimization evolution series."""
    return f"{short_token(param)}={short_category(category)}"
