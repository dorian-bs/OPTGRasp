"""Runtime module for robot_grasp.simulator.contact_analysis.

Role in runtime architecture:
    Encapsulates MuJoCo contact analysis logic -- descendant body traversal,
    per-step contact routing, and branch filtering -- so that PinchTaskEnv
    can delegate tree-structural contact queries without embedding them inline.
Key collaborators:
    - ``robot_grasp.simulator.pinch_task.PinchTaskEnv`` (owner/composer)
    - ``mujoco`` (MjModel / MjData contact arrays)
Invariants and safety constraints:
    - Pure computation from model/data/metadata -- no dependency on PinchTaskEnv instance state.
    - Contact routing must remain O(n_contacts) per step, not O(n_contacts x n_sensors).
    - Flex-generated sentinel geom ids (negative) must be handled conservatively.
"""

from __future__ import annotations

import logging
import math
from collections import defaultdict
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import mujoco
import numpy as np

from robot_grasp.robotics.sensing.geometry import (
    surface_projection_xy,
    tip_normal_at_local,
)

if TYPE_CHECKING:
    pass

logger = logging.getLogger(__name__)


@dataclass
class FingertipContactSample:
    """Per-channel, per-manifold fingertip contact summary.

    A "manifold" is a cluster of one or more raw MuJoCo contacts that touch the
    same fingertip side and lie within ``manifold_radius_factor * tip_radius``
    of each other on the unwrapped tip surface. Two real contacts on opposite
    sides of a tip therefore become two distinct ``FingertipContactSample``
    entries instead of being averaged to the centre (the cancellation bug).

    Attributes:
        channel: sensor channel name this sample belongs to.
        normal_force_n: sum of MuJoCo wrench normal force across merged contacts.
        tangent_force_n: sum of in-plane wrench magnitudes.
        penetration_depth_m: ``max(0, -dist) * |n_contact . n_tip|``; the
            penetration projected onto the local outward tip normal at the
            contact point. Zero for grazing contacts.
        local_xyz: position of the manifold representative (highest-force
            constituent contact) in the site-local frame.
        surface_xy: ``(arc, axial)`` unwrap of ``local_xyz``; ``None`` only
            when projection is undefined.
        contact_count: number of raw MuJoCo contacts merged into this manifold.
        contact_index: MuJoCo contact id of the highest-force constituent.
    """

    channel: str
    normal_force_n: float
    tangent_force_n: float
    penetration_depth_m: float
    local_xyz: tuple[float, float, float]
    surface_xy: tuple[float, float] | None
    contact_count: int
    contact_index: int

    def to_context_dict(self, *, tip_radius_m: float, tip_length_m: float) -> dict:
        """Render this sample as the per-channel ``context`` dict consumed by sensor models."""
        sxy = self.surface_xy if self.surface_xy is not None else (0.0, 0.0)
        return {
            "contact_xy": [float(self.local_xyz[0]), float(self.local_xyz[1])],
            "contact_surface_xy": [float(sxy[0]), float(sxy[1])],
            "contact_surface_has_data": self.surface_xy is not None,
            "contact_surface_radius_m": float(tip_radius_m),
            "contact_surface_length_m": float(tip_length_m),
            "contact_normal_force": float(self.normal_force_n),
            "contact_normal_force_sum": float(self.normal_force_n),
            "contact_count": int(self.contact_count),
            "contact_tangent_force_xy": [0.0, 0.0],
            "contact_tangent_force_n": float(self.tangent_force_n),
            "contact_friction_estimate": (
                float(self.tangent_force_n) / max(float(self.normal_force_n), 1e-6)
            ),
            "contact_distance_m": float(np.linalg.norm(np.asarray(self.local_xyz, dtype=np.float64))),
            "compression_depth_m": float(self.penetration_depth_m),
            "effective_contact_force_n": float(self.normal_force_n),
        }


@dataclass
class _RawContact:
    """Internal scratch record for a single MuJoCo contact touching a channel."""

    contact_index: int
    local_xyz: np.ndarray
    surface_xy: tuple[float, float] | None
    penetration_depth_m: float
    normal_force_n: float
    tangent_force_n: float


def _merge_raw_into_manifolds(
    raws: list[_RawContact],
    *,
    cluster_radius_m: float,
) -> list[FingertipContactSample]:
    """Greedy single-link cluster on surface_xy, falling back to local_xyz when XY missing.

    The strongest-force contact seeds a manifold; remaining contacts whose
    surface_xy falls within ``cluster_radius_m`` of any member join that
    manifold. Multi-pass not required given typical n=1..6 contacts per tip.
    """
    if not raws:
        return []

    # Sort by descending normal force so the strongest contact seeds first.
    ordered = sorted(raws, key=lambda r: -r.normal_force_n)
    clusters: list[list[_RawContact]] = []
    radius_sq = float(cluster_radius_m * cluster_radius_m)

    for raw in ordered:
        joined = False
        for cluster in clusters:
            for member in cluster:
                if raw.surface_xy is not None and member.surface_xy is not None:
                    dx = raw.surface_xy[0] - member.surface_xy[0]
                    dy = raw.surface_xy[1] - member.surface_xy[1]
                    if (dx * dx + dy * dy) <= radius_sq:
                        cluster.append(raw)
                        joined = True
                        break
                else:
                    diff = raw.local_xyz - member.local_xyz
                    if float(np.dot(diff, diff)) <= radius_sq:
                        cluster.append(raw)
                        joined = True
                        break
            if joined:
                break
        if not joined:
            clusters.append([raw])

    manifolds: list[FingertipContactSample] = []
    for cluster in clusters:
        seed = cluster[0]  # highest-force contact in the cluster
        normal_sum = float(sum(r.normal_force_n for r in cluster))
        tangent_sum = float(sum(r.tangent_force_n for r in cluster))
        depth = float(max((r.penetration_depth_m for r in cluster), default=0.0))
        manifolds.append(
            FingertipContactSample(
                channel="",  # filled by caller
                normal_force_n=normal_sum,
                tangent_force_n=tangent_sum,
                penetration_depth_m=depth,
                local_xyz=(float(seed.local_xyz[0]), float(seed.local_xyz[1]), float(seed.local_xyz[2])),
                surface_xy=seed.surface_xy,
                contact_count=len(cluster),
                contact_index=int(seed.contact_index),
            )
        )

    return manifolds


class ContactAnalyzer:
    """Contact tree traversal and per-step routing engine.

    Instantiated once per ``PinchTaskEnv`` lifetime and re-pointed to fresh
    ``MjData`` on reset.  Owns descendant-set pre-computation and the cached
    per-step contact index that routes contacts to sensors in O(n_contacts).
    """

    def __init__(self, model: mujoco.MjModel, data: mujoco.MjData, sensor_site_body_ids: dict[str, int]) -> None:
        """Initialise the analyzer.

        Args:
            model: Immutable compiled MuJoCo model.
            data: Mutable simulation state; caller must update via
                ``update_data`` after every reset.
            sensor_site_body_ids: Mapping from sensor name to the body id of
                its touch site (or -1 when unknown).
        """
        self.model = model
        self.data = data
        self._sensor_site_body_ids: dict[str, int] = dict(sensor_site_body_ids)

        # Pre-computed descendant sets and reverse map.
        self._sensor_body_descendants: dict[str, frozenset[int]] = {}
        self._body_to_sensors: dict[int, set[str]] = {}

        # Per-step contact index cache.
        self._step_contact_index: dict[str, list[int]] | None = None
        self._step_contact_index_time: float | None = None
        self._step_contact_index_ncon: int | None = None

        self.build_descendant_sets()

    # ------------------------------------------------------------------
    # Data hot-swap (called on env reset)
    # ------------------------------------------------------------------

    def update_data(self, data: mujoco.MjData) -> None:
        """Point the analyzer at a new ``MjData`` instance after reset."""
        self.data = data
        self._step_contact_index = None
        self._step_contact_index_time = None
        self._step_contact_index_ncon = None

    def update_sensor_site_body_ids(self, sensor_site_body_ids: dict[str, int]) -> None:
        """Refresh sensor metadata and rebuild descendant sets."""
        self._sensor_site_body_ids = dict(sensor_site_body_ids)
        self.build_descendant_sets()

    # ------------------------------------------------------------------
    # Descendant sets
    # ------------------------------------------------------------------

    def build_descendant_sets(self) -> None:
        """Pre-compute descendant body sets and reverse body-to-sensor map.

        Called once at model init.  Enables O(n_contacts) per-step contact
        routing instead of O(n_contacts x n_sensors) tree walks.
        """
        new_descendants: dict[str, frozenset[int]] = {}
        for name, site_body_id in self._sensor_site_body_ids.items():
            if site_body_id < 0:
                continue
            desc: set[int] = set()
            for b in range(self.model.nbody):
                if self.body_is_descendant(b, site_body_id):
                    desc.add(int(b))
            new_descendants[name] = frozenset(desc)
        self._sensor_body_descendants = new_descendants

        new_body_to_sensors: dict[int, set[str]] = {}
        for name, frozen_desc in self._sensor_body_descendants.items():
            for body_id in frozen_desc:
                new_body_to_sensors.setdefault(body_id, set()).add(name)
        self._body_to_sensors = new_body_to_sensors

        # Invalidate per-step contact index cache.
        self._step_contact_index = None
        self._step_contact_index_time = None

    def body_is_descendant(self, body_id: int, ancestor_id: int) -> bool:
        """Return True if *body_id* is *ancestor_id* or one of its descendants."""
        if body_id < 0 or ancestor_id < 0:
            return False

        current = int(body_id)
        while current >= 0:
            if current == int(ancestor_id):
                return True
            try:
                parent = int(self.model.body_parentid[current])
            except (TypeError, ValueError, IndexError, AttributeError):
                return False
            if parent == current:
                break
            current = parent
        return False

    # ------------------------------------------------------------------
    # Contact branch filtering
    # ------------------------------------------------------------------

    def contact_touches_site_branch(self, contact_idx: int, site_body_id: int) -> bool:
        """Return True when a contact touches a sensor site's body branch."""
        if site_body_id < 0:
            return True

        try:
            contact = self.data.contact[int(contact_idx)]
            geom1 = int(contact.geom1)
            geom2 = int(contact.geom2)
        except (TypeError, ValueError, IndexError, AttributeError):
            return False

        if geom1 < 0 and geom2 < 0:
            return False

        if geom1 < 0 or geom2 < 0:
            rigid_geom = geom2 if geom1 < 0 else geom1
            try:
                rigid_body = int(self.model.geom_bodyid[rigid_geom])
            except (TypeError, ValueError, IndexError, AttributeError):
                return True

            if self.body_is_descendant(rigid_body, site_body_id):
                return False
            return True

        try:
            body1 = int(self.model.geom_bodyid[geom1])
            body2 = int(self.model.geom_bodyid[geom2])
        except (TypeError, ValueError, IndexError, AttributeError):
            return True

        if body1 < 0 or body2 < 0:
            return True

        in_branch_1 = self.body_is_descendant(body1, site_body_id)
        in_branch_2 = self.body_is_descendant(body2, site_body_id)

        if in_branch_1 and in_branch_2:
            return False
        return in_branch_1 or in_branch_2

    # ------------------------------------------------------------------
    # Per-step contact index
    # ------------------------------------------------------------------

    def get_step_contact_index(self) -> dict[str, list[int]]:
        """Return per-sensor contact index for current step. Built once, cached."""
        try:
            sim_time = float(getattr(self.data, "time", 0.0))
        except (TypeError, ValueError):
            sim_time = 0.0
        ncon = int(getattr(self.data, "ncon", 0))
        if (
            self._step_contact_index is not None
            and self._step_contact_index_time == sim_time
            and self._step_contact_index_ncon == ncon
        ):
            return self._step_contact_index

        sensor_contacts = defaultdict(list)
        body_to_sensors = self._body_to_sensors

        for idx in range(ncon):
            try:
                contact = self.data.contact[idx]
                geom1 = int(contact.geom1)
                geom2 = int(contact.geom2)
            except (TypeError, ValueError, IndexError, AttributeError):
                continue

            if geom1 < 0 and geom2 < 0:
                continue

            if geom1 < 0 or geom2 < 0:
                # Sentinel/flex contact whose rigid side cannot be resolved to a
                # single sensor branch is dropped. Prior behaviour broadcast
                # such contacts to every non-owning sensor, which over-routed
                # spurious events into channels that had nothing to do with
                # the manifold.
                rigid_geom = geom2 if geom1 < 0 else geom1
                try:
                    rigid_body = int(self.model.geom_bodyid[rigid_geom])
                except (TypeError, ValueError, IndexError, AttributeError):
                    continue

                sensors_containing_rigid = body_to_sensors.get(rigid_body, set())
                # Only route to sensors whose own branch contains the rigid body.
                for name in sensors_containing_rigid:
                    sensor_contacts[name].append(idx)
                continue

            try:
                body1 = int(self.model.geom_bodyid[geom1])
                body2 = int(self.model.geom_bodyid[geom2])
            except (TypeError, ValueError, IndexError, AttributeError):
                continue

            sensors1 = body_to_sensors.get(body1, set())
            sensors2 = body_to_sensors.get(body2, set())
            touching = sensors1 | sensors2
            for name in touching:
                in1 = name in sensors1
                in2 = name in sensors2
                if in1 and in2:
                    continue
                sensor_contacts[name].append(idx)

        self._step_contact_index = dict(sensor_contacts)
        self._step_contact_index_time = sim_time
        self._step_contact_index_ncon = ncon
        return self._step_contact_index

    # ------------------------------------------------------------------
    # Per-channel fingertip sample collector
    # ------------------------------------------------------------------

    def collect_fingertip_samples(
        self,
        *,
        sensor_site_ids: dict[str, int],
        sensor_tip_radius_m: dict[str, float],
        sensor_surface_half_length_m: dict[str, float],
        manifold_radius_factor: float = 0.4,
    ) -> dict[str, list[FingertipContactSample]]:
        """Single-pass collector returning per-channel manifold samples.

        For every active sensor channel the routed contacts are scanned once,
        each contact's penetration depth is projected onto the local outward
        tip normal, the contact position is unwrapped onto the tip surface,
        and contacts are clustered into manifolds (so opposite-side contacts
        are kept distinct). Per-contact ``mj_contactForce`` is invoked exactly
        once per contact, even when multiple sensors share it.

        Args:
            sensor_site_ids: channel -> mujoco site id (negative = unknown).
            sensor_tip_radius_m: channel -> tip radius (m).
            sensor_surface_half_length_m: channel -> half cylinder length (m).
            manifold_radius_factor: clustering radius as fraction of tip radius
                on the unwrapped surface; default 0.4 keeps opposite-side
                contacts in separate manifolds while merging clearly
                co-located contacts.

        Returns:
            ``{channel: [FingertipContactSample, ...]}``. Channels with no
            routed contacts are omitted.
        """
        ncon = int(getattr(self.data, "ncon", 0))
        if ncon <= 0:
            return {}

        step_index = self.get_step_contact_index()
        if not step_index:
            return {}

        # Wrench cache (one mj_contactForce per contact across all sensors).
        wrench_cache: dict[int, np.ndarray] = {}

        def _wrench_for(idx: int) -> np.ndarray | None:
            cached = wrench_cache.get(idx)
            if cached is not None:
                return cached
            buf = np.zeros(6, dtype=np.float64)
            try:
                mujoco.mj_contactForce(self.model, self.data, int(idx), buf)
            except (TypeError, ValueError):
                return None
            wrench_cache[idx] = buf
            return buf

        results: dict[str, list[FingertipContactSample]] = {}

        for channel, contact_ids in step_index.items():
            if not contact_ids:
                continue
            site_id = int(sensor_site_ids.get(channel, -1))
            if site_id < 0:
                continue
            try:
                site_pos = np.asarray(self.data.site_xpos[site_id], dtype=np.float64).reshape(3)
                site_rot = np.asarray(self.data.site_xmat[site_id], dtype=np.float64).reshape(3, 3)
            except (TypeError, ValueError, IndexError, AttributeError):
                continue
            site_rot_t = site_rot.T

            tip_radius = float(max(1e-6, sensor_tip_radius_m.get(channel, 1e-3)))
            half_len = float(max(0.0, sensor_surface_half_length_m.get(channel, 1e-3)))
            cluster_radius = float(manifold_radius_factor * tip_radius)

            raws: list[_RawContact] = []

            for idx in contact_ids:
                try:
                    contact = self.data.contact[int(idx)]
                except (TypeError, ValueError, IndexError, AttributeError):
                    continue

                wrench = _wrench_for(int(idx))
                if wrench is None:
                    continue

                normal_force = float(max(0.0, wrench[0]))
                if normal_force <= 0.0 and float(getattr(contact, "dist", 0.0)) >= 0.0:
                    # No force and no penetration -- inactive contact.
                    continue

                tangent_force = float(math.hypot(float(wrench[1]), float(wrench[2])))

                try:
                    cpos = np.asarray(contact.pos[:3], dtype=np.float64).reshape(3)
                except (TypeError, ValueError, AttributeError):
                    continue
                local = site_rot_t @ (cpos - site_pos)

                # Normal-projected penetration: |contact.dist| * |n_contact . n_tip|.
                # contact.frame is row-major 3x3 in MuJoCo; first 3 entries are the
                # contact normal in world frame.
                raw_dist = float(getattr(contact, "dist", 0.0))
                penetration_along_normal = max(0.0, -raw_dist)
                if penetration_along_normal > 0.0:
                    tip_normal_local = tip_normal_at_local(
                        local,
                        tip_radius_m=tip_radius,
                        surface_half_length_m=half_len,
                    )
                    if tip_normal_local is not None:
                        try:
                            cframe = np.asarray(contact.frame, dtype=np.float64).reshape(-1)[:3]
                            tip_normal_world = site_rot @ np.asarray(tip_normal_local, dtype=np.float64)
                            cos_theta = float(abs(np.dot(cframe, tip_normal_world)))
                            cos_theta = max(0.0, min(1.0, cos_theta))
                        except (TypeError, ValueError, AttributeError):
                            cos_theta = 1.0
                        penetration_along_normal *= cos_theta

                surface_xy_list = surface_projection_xy(
                    channel,
                    local,
                    tip_radius_m=tip_radius,
                    surface_half_length_m=half_len,
                )
                surface_xy: tuple[float, float] | None
                if isinstance(surface_xy_list, list) and len(surface_xy_list) >= 2:
                    surface_xy = (float(surface_xy_list[0]), float(surface_xy_list[1]))
                else:
                    surface_xy = None

                raws.append(
                    _RawContact(
                        contact_index=int(idx),
                        local_xyz=local,
                        surface_xy=surface_xy,
                        penetration_depth_m=penetration_along_normal,
                        normal_force_n=normal_force,
                        tangent_force_n=tangent_force,
                    )
                )

            if not raws:
                continue

            manifolds = _merge_raw_into_manifolds(raws, cluster_radius_m=cluster_radius)
            for m in manifolds:
                m.channel = channel
            # Sort manifolds by descending normal force so primary == manifolds[0].
            manifolds.sort(key=lambda m: -m.normal_force_n)
            results[channel] = manifolds

        return results

    @staticmethod
    def _zero_modeled_contact_context() -> dict[str, float]:
        """Return a zeroed-out contact context for modeled soft-touch sensors."""
        return {
            "contact_normal_force": 0.0,
            "contact_normal_force_sum": 0.0,
            "contact_count": 0,
            "effective_contact_force_n": 0.0,
            "compression_depth_m": 0.0,
            "contact_tangent_force_n": 0.0,
            "contact_friction_estimate": 0.0,
        }
