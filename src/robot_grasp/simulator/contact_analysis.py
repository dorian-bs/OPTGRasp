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
from collections import defaultdict
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import mujoco

logger = logging.getLogger(__name__)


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
                rigid_geom = geom2 if geom1 < 0 else geom1
                try:
                    rigid_body = int(self.model.geom_bodyid[rigid_geom])
                except (TypeError, ValueError, IndexError, AttributeError):
                    for name in self._sensor_body_descendants:
                        sensor_contacts[name].append(idx)
                    continue

                sensors_containing_rigid = body_to_sensors.get(rigid_body, set())
                for name in self._sensor_body_descendants:
                    if name not in sensors_containing_rigid:
                        sensor_contacts[name].append(idx)
                continue

            try:
                body1 = int(self.model.geom_bodyid[geom1])
                body2 = int(self.model.geom_bodyid[geom2])
            except (TypeError, ValueError, IndexError, AttributeError):
                for name in self._sensor_body_descendants:
                    sensor_contacts[name].append(idx)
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
