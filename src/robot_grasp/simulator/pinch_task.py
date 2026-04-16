"""MuJoCo pinch-task environment with sensor and contact integration.

Role in runtime architecture:
    Bridge MuJoCo stepping, reset semantics, and sensor/control integration
    for both interactive runtime and headless optimization workflows. Own the
    compiled ``MjModel`` cache and sensor processor lifecycle.
Key collaborators:
    - ``robot_grasp.config.xml.parser`` (XML path resolution and soft-touch detection)
    - ``robot_grasp.robotics.sensing.factory.build_sensor_processor`` (sensor construction)
    - ``robot_grasp.simulator.contact_analysis.ContactAnalyzer`` (per-step contact routing)
    - ``robot_grasp.robotics.sensing.geometry`` (tip geometry helpers)
Invariants and safety constraints:
    - Preserve deterministic reset lifecycle and scenario synchronization semantics.
    - Keep XML path and XML string loading behavior consistent and explicit.
"""


from __future__ import annotations

import hashlib
import logging
import math
from pathlib import Path
from typing import Any

import mujoco
import numpy as np

from robot_grasp.config.paths import DATA_DIR
from robot_grasp.config.xml.parser import (
    prepare_xml_string_for_loading as _prepare_xml_string_for_loading_impl,
    detect_soft_touch_sensor_names as _detect_soft_touch_sensor_names_impl,
)
from robot_grasp.robotics.sensing import defaults as sensor_defaults
from robot_grasp.robotics.sensing.factory import build_sensor_processor
from robot_grasp.robotics.sensing import geometry as _geom
from robot_grasp.simulator.contact_analysis import ContactAnalyzer

logger = logging.getLogger(__name__)

# Module-level MjModel cache. MjModel is immutable after compilation,
# so reusing it across PinchTaskEnv instances within the same process is safe.
# MjData must always be freshly allocated.
_model_cache: dict[str, "mujoco.MjModel"] = {}
_MODEL_CACHE_MAX_SIZE = 4


def clear_model_cache() -> None:
    """Clear the compiled MjModel cache. Call on optimization stop."""
    _model_cache.clear()


# ------------------------------------------------------------------
# Module-level aliases kept for backward compatibility with tests that
# import directly from this module.
# ------------------------------------------------------------------

def _prepare_xml_string_for_loading(xml_string: str, xml_path: str | None = None) -> str:
    """Resolve relative XML file references against the source XML directory."""
    return _prepare_xml_string_for_loading_impl(xml_string, xml_path=xml_path)


def _detect_soft_touch_sensor_names(xml_string: str) -> set[str]:
    """Return touch sensor names whose site is mounted in a body with flex/flexcomp."""
    return _detect_soft_touch_sensor_names_impl(xml_string)


class PinchTaskEnv:
    """Environment wrapper used by runtime and validation workflows."""

    @staticmethod
    def _load_or_cache_model(xml_string: str) -> tuple[mujoco.MjModel, mujoco.MjData, bool]:
        """Reuse compiled MjModel when XML content is unchanged.

        MjModel is immutable after compilation -- sharing it across resets is safe.
        MjData is always freshly allocated.

        Returns:
            (model, data, model_was_new)
        """
        xml_hash = hashlib.md5(xml_string.encode()).hexdigest()
        cached = _model_cache.get(xml_hash)
        if cached is not None:
            data = mujoco.MjData(cached)
            logger.debug(
                "MjModel cache hit",
                extra={"event": "mjmodel_cache_hit", "xml_hash": xml_hash[:12]},
            )
            return cached, data, False

        model = mujoco.MjModel.from_xml_string(xml_string)
        if len(_model_cache) >= _MODEL_CACHE_MAX_SIZE:
            _model_cache.pop(next(iter(_model_cache)))
        _model_cache[xml_hash] = model
        data = mujoco.MjData(model)
        logger.debug(
            "MjModel cache miss -- compiled new model",
            extra={"event": "mjmodel_cache_miss", "xml_hash": xml_hash[:12], "cache_size": len(_model_cache)},
        )
        return model, data, True

    def __init__(
        self,
        xml_string: str,
        sensor_config: dict[str, Any],
        xml_path: str | None = None,
        sensor_saturation_limits_enabled: bool = sensor_defaults.DEFAULT_SENSOR_SATURATION_LIMITS_ENABLED,
        load_from_path: bool = False,
        ideal_force_clip_n: float = 200.0,
        sensor_strict_mode: bool = False,
        sensor_processor_cache: Any = None,
        include_kinematics: bool = True,
        include_tangential_forces: bool = True,
    ) -> None:
        """Compile MuJoCo model, build sensor processors, and pre-compute metadata.

        Args:
            xml_string: MuJoCo XML scene as a string (used when *load_from_path*
                is ``False``).
            sensor_config: Mapping from sensor name to model identifier, e.g.
                ``{"tactile_left_tip": "N1", "torque_left_j1": "ideal"}``.
            xml_path: Filesystem path to the source XML. Used for relative-path
                resolution when loading from string, or as the direct load path
                when *load_from_path* is ``True``.
            sensor_saturation_limits_enabled: Enable sensor saturation clamping.
            load_from_path: When ``True``, load the model via
                ``MjModel.from_xml_path`` instead of from the string.
            ideal_force_clip_n: Upper bound (N) for ideal-force clipping.
                Non-positive values disable clipping.
            sensor_strict_mode: Raise on sensor configuration errors instead of
                falling back to defaults.
            sensor_processor_cache: Reusable ``SensorProcessorCache`` to avoid
                rebuilding processors across resets.
            include_kinematics: Include kinematic observations (joint velocities,
                fingertip accelerations) in the observation dict.
            include_tangential_forces: Include tangential force magnitude and
                friction estimate per sensor site in the observation dict.
        """
        self.include_kinematics = bool(include_kinematics)
        self.include_tangential_forces = bool(include_tangential_forces)
        self._model_is_new = True
        if load_from_path and xml_path:
            self.model = mujoco.MjModel.from_xml_path(str(xml_path))
            self.data = mujoco.MjData(self.model)
            try:
                xml_for_metadata = Path(xml_path).expanduser().read_text(encoding="utf-8")
            except (OSError, RuntimeError, TypeError, ValueError):
                xml_for_metadata = ""
        else:
            effective_xml = _prepare_xml_string_for_loading(xml_string, xml_path=xml_path)
            self.model, self.data, self._model_is_new = self._load_or_cache_model(effective_xml)
            xml_for_metadata = effective_xml

        self.active_sensors = list(sensor_config.keys())

        # Probe once whether mj_step supports the nstep keyword argument.
        try:
            mujoco.mj_step(self.model, self.data, nstep=0)
            self._mj_step_supports_nstep = True
        except TypeError:
            self._mj_step_supports_nstep = False

        self.sensor_processors = {}
        self.sensor_configs = {}
        self.sensor_context = {}
        self._default_sensor_context = {}
        self._sensor_ids = {}
        self._sensor_site_ids = {}
        self._sensor_site_body_ids = {}
        self._contact_scan_cache = {}
        self._contact_scan_cache_time = None
        self._soft_touch_sensor_names = _detect_soft_touch_sensor_names(xml_for_metadata)
        self.sensor_saturation_limits_enabled = bool(sensor_saturation_limits_enabled)
        self.sensor_strict_mode = bool(sensor_strict_mode)
        try:
            clip_n = float(ideal_force_clip_n)
            self._ideal_force_clip_n = clip_n if clip_n > 0.0 else None
        except (TypeError, ValueError):
            self._ideal_force_clip_n = None

        for s_name, config_val in sensor_config.items():
            if sensor_processor_cache is not None:
                processor, normalized_cfg, default_ctx = sensor_processor_cache.get_or_build(
                    sensor_name=s_name,
                    config_value=config_val,
                    data_dir=DATA_DIR,
                    saturate_limits=self.sensor_saturation_limits_enabled,
                    strict_mode=self.sensor_strict_mode,
                )
            else:
                processor, normalized_cfg, default_ctx = build_sensor_processor(
                    sensor_name=s_name,
                    config_value=config_val,
                    data_dir=DATA_DIR,
                    saturate_limits=self.sensor_saturation_limits_enabled,
                    strict_mode=self.sensor_strict_mode,
                )
            self.sensor_processors[s_name] = processor
            self.sensor_configs[s_name] = normalized_cfg
            self._default_sensor_context[s_name] = dict(default_ctx)

        self._refresh_sensor_metadata()
        self._build_sensor_classification_cache()
        self._build_kinematic_metadata()
        self._build_perf_caches()

    # ------------------------------------------------------------------
    # Sensor classification caches
    # ------------------------------------------------------------------

    def _build_sensor_classification_cache(self) -> None:
        """Pre-compute per-sensor family and soft-touch classification dicts."""
        family_cache = {}
        is_soft_touch_cache = {}
        is_n1_cache = {}
        for name in self.sensor_configs:
            cfg = self.sensor_configs.get(str(name), {})
            model_name = (
                cfg.get("model", sensor_defaults.DEFAULT_SENSOR_MODEL)
                if isinstance(cfg, dict)
                else sensor_defaults.DEFAULT_SENSOR_MODEL
            )
            family = sensor_defaults.infer_sensor_family(model_name)
            family_cache[str(name)] = family
            is_soft_touch_cache[str(name)] = (
                str(name) in self._soft_touch_sensor_names
                and family in {"P1", "N1", "A2"}
            )
            is_n1_cache[str(name)] = (
                family == "N1"
                and str(name) in self._soft_touch_sensor_names
            )
        self._family_cache = family_cache
        self._is_soft_touch_cache = is_soft_touch_cache
        self._is_n1_cache = is_n1_cache

    def _sensor_family(self, sensor_name: str) -> str:
        cached = self._family_cache
        key = str(sensor_name)
        if key in cached:
            return cached[key]
        cfg = self.sensor_configs.get(key, {})
        model_name = (
            cfg.get("model", sensor_defaults.DEFAULT_SENSOR_MODEL)
            if isinstance(cfg, dict)
            else sensor_defaults.DEFAULT_SENSOR_MODEL
        )
        return sensor_defaults.infer_sensor_family(model_name)

    def _is_n1_soft_touch_sensor(self, sensor_name: str) -> bool:
        cached = self._is_n1_cache
        key = str(sensor_name)
        if key in cached:
            return cached[key]
        return (
            self._sensor_family(sensor_name) == "N1"
            and key in self._soft_touch_sensor_names
        )

    def _is_modeled_soft_touch_sensor(self, sensor_name: str) -> bool:
        cached = self._is_soft_touch_cache
        key = str(sensor_name)
        if key in cached:
            return cached[key]
        family = self._sensor_family(sensor_name)
        return (
            key in self._soft_touch_sensor_names
            and family in {"P1", "N1", "A2"}
        )

    def _n1_stiffness_n_per_m(self, sensor_name: str) -> float:
        cfg = self.sensor_configs.get(str(sensor_name), {})
        if not isinstance(cfg, dict):
            return float(sensor_defaults.DEFAULT_ANALYTICAL_STIFFNESS_N_PER_M)
        analytical = cfg.get("analytical", {})
        if not isinstance(analytical, dict):
            return float(sensor_defaults.DEFAULT_ANALYTICAL_STIFFNESS_N_PER_M)
        try:
            return max(
                1e-6,
                float(
                    analytical.get(
                        "stiffness_n_per_m",
                        sensor_defaults.DEFAULT_ANALYTICAL_STIFFNESS_N_PER_M,
                    )
                ),
            )
        except (TypeError, ValueError):
            return float(sensor_defaults.DEFAULT_ANALYTICAL_STIFFNESS_N_PER_M)

    # ------------------------------------------------------------------
    # Performance caches (pre-computed at init, avoid per-step overhead)
    # ------------------------------------------------------------------

    def _build_perf_caches(self) -> None:
        """Pre-compute reusable buffers, geometry lookups, and merged context dicts."""
        # A1: Contact loop scratch buffers
        self._cpos_buf = np.zeros(3, dtype=np.float64)
        self._diff_buf = np.zeros(3, dtype=np.float64)
        self._local_buf = np.zeros(3, dtype=np.float64)
        self._best_wrench_buf = np.zeros(6, dtype=np.float64)

        # A3: Pre-merged static context dicts (default_ctx + sensor_ctx)
        self._merged_static_ctx: dict[str, dict] = {}
        for name in self.active_sensors:
            base = dict(self._default_sensor_context.get(name, {}))
            base.update(self.sensor_context.get(name, {}))
            self._merged_static_ctx[name] = base

        # A4: Geometry lookups cached per sensor
        self._cached_tip_radius: dict[str, float] = {}
        self._cached_surface_half_length: dict[str, float] = {}
        self._cached_is_right_tip: dict[str, bool] = {}
        for name in self.active_sensors:
            cfg = self.sensor_configs.get(str(name), {})
            self._cached_tip_radius[name] = _geom.sensor_tip_radius_m(cfg)
            self._cached_surface_half_length[name] = _geom.sensor_surface_half_length_m(cfg)
            self._cached_is_right_tip[name] = _geom.is_right_tip_sensor(name)

    # ------------------------------------------------------------------
    # Kinematic metadata and observation extraction
    # ------------------------------------------------------------------

    def _build_kinematic_metadata(self) -> None:
        """Pre-compute joint and body IDs used for kinematic observations.

        Discovers actuated joint IDs, fingertip body IDs (from sensor sites),
        and a free-joint ID for the grasped object (if present).
        """
        # Actuated joint IDs: one per actuator
        self._actuated_joint_ids = []
        for i in range(self.model.nu):
            try:
                jnt_id = int(self.model.actuator_trnid[i, 0])
                if jnt_id >= 0:
                    self._actuated_joint_ids.append(jnt_id)
            except (IndexError, TypeError, ValueError):
                continue

        # Fingertip body IDs: bodies hosting sensor sites
        self._fingertip_body_ids = []
        seen_bodies = set()
        for name in self.active_sensors:
            body_id = int(self._sensor_site_body_ids.get(name, -1))
            if body_id >= 0 and body_id not in seen_bodies:
                self._fingertip_body_ids.append(body_id)
                seen_bodies.add(body_id)

        # Finger joint IDs: joints belonging to fingertip body ancestry
        # Used for gripper closing velocity (finite difference from qvel).
        self._finger_joint_ids = []
        finger_joint_set = set()
        for body_id in self._fingertip_body_ids:
            bid = body_id
            while bid >= 0:
                jnt_start = int(self.model.body_jntadr[bid])
                jnt_count = int(self.model.body_jntnum[bid])
                for j in range(jnt_start, jnt_start + jnt_count):
                    if j >= 0 and j not in finger_joint_set:
                        self._finger_joint_ids.append(j)
                        finger_joint_set.add(j)
                bid = int(self.model.body_parentid[bid]) if bid > 0 else -1

        # Free-joint for grasped object (first free joint not in finger chain)
        self._object_free_joint_qvel_slice = None
        for j in range(self.model.njnt):
            try:
                jnt_type = int(self.model.jnt_type[j])
            except (IndexError, TypeError, ValueError):
                continue
            if jnt_type == int(mujoco.mjtJoint.mjJNT_FREE) and j not in finger_joint_set:
                qvel_adr = int(self.model.jnt_dofadr[j])
                self._object_free_joint_qvel_slice = slice(qvel_adr, qvel_adr + 6)
                break

        # A5: Pre-compute numpy index arrays for vectorized kinematic reads
        if self._actuated_joint_ids:
            self._qvel_idx_arr = np.array(
                [int(self.model.jnt_dofadr[j]) for j in self._actuated_joint_ids],
                dtype=np.intp,
            )
        else:
            self._qvel_idx_arr = np.array([], dtype=np.intp)

        if self._finger_joint_ids:
            self._finger_dof_arr = np.array(
                [int(self.model.jnt_dofadr[j]) for j in self._finger_joint_ids],
                dtype=np.intp,
            )
        else:
            self._finger_dof_arr = np.array([], dtype=np.intp)

        if self._fingertip_body_ids:
            self._fingertip_body_id_arr = np.array(self._fingertip_body_ids, dtype=np.intp)
        else:
            self._fingertip_body_id_arr = np.array([], dtype=np.intp)

    def _get_kinematic_observations(self) -> dict[str, Any]:
        """Extract kinematic state from MuJoCo data arrays.

        Returns a dict with keys:
            joint_velocities: 1-D array of qvel for each actuated joint.
            fingertip_accelerations: 2-D array (n_tips, 6) of cacc for fingertip bodies.
            gripper_closing_velocity: scalar sum of absolute finger joint velocities.
            object_velocity: 1-D array (6,) of object free-joint qvel, or zeros.
        """
        # A5: Joint velocities via vectorized index array
        if self._qvel_idx_arr.size > 0:
            joint_velocities = self.data.qvel[self._qvel_idx_arr].astype(np.float64)
        else:
            joint_velocities = np.zeros(0, dtype=np.float64)

        # A5: Fingertip body accelerations via vectorized index array
        if self._fingertip_body_id_arr.size > 0:
            fingertip_accs = self.data.cacc[self._fingertip_body_id_arr].astype(np.float64)
        else:
            fingertip_accs = np.zeros((0, 6), dtype=np.float64)

        # A5: Gripper closing velocity via vectorized index array
        if self._finger_dof_arr.size > 0:
            closing_vel = float(np.sum(np.abs(self.data.qvel[self._finger_dof_arr])))
        else:
            closing_vel = 0.0

        # Object velocity (6-DOF) from free joint
        if self._object_free_joint_qvel_slice is not None:
            try:
                object_velocity = np.array(
                    self.data.qvel[self._object_free_joint_qvel_slice],
                    dtype=np.float64,
                ).reshape(6)
            except (IndexError, TypeError, ValueError):
                object_velocity = np.zeros(6, dtype=np.float64)
        else:
            object_velocity = np.zeros(6, dtype=np.float64)

        return {
            "joint_velocities": joint_velocities,
            "fingertip_accelerations": fingertip_accs,
            "gripper_closing_velocity": float(closing_vel),
            "object_velocity": object_velocity,
        }

    # ------------------------------------------------------------------
    # Geometry delegates (thin wrappers around sensing.geometry)
    # ------------------------------------------------------------------

    def _sensor_tip_radius_m(self, sensor_name: str) -> float:
        cached = self._cached_tip_radius.get(sensor_name)
        if cached is not None:
            return cached
        cfg = self.sensor_configs.get(str(sensor_name), {})
        return _geom.sensor_tip_radius_m(cfg)

    def _sensor_tip_length_m(self, sensor_name: str) -> float:
        cfg = self.sensor_configs.get(str(sensor_name), {})
        return _geom.sensor_tip_length_m(cfg)

    def _sensor_surface_half_length_m(self, sensor_name: str) -> float:
        cached = self._cached_surface_half_length.get(sensor_name)
        if cached is not None:
            return cached
        cfg = self.sensor_configs.get(str(sensor_name), {})
        return _geom.sensor_surface_half_length_m(cfg)

    def _surface_projection_xy(self, sensor_name: str, local_xyz: np.ndarray | None) -> list[float] | None:
        return _geom.surface_projection_xy(
            sensor_name,
            local_xyz,
            tip_radius_m=self._sensor_tip_radius_m(sensor_name),
            surface_half_length_m=self._sensor_surface_half_length_m(sensor_name),
        )

    @staticmethod
    def _is_right_tip_sensor(sensor_name: str) -> bool:
        return _geom.is_right_tip_sensor(sensor_name)

    # ------------------------------------------------------------------
    # Sensor metadata
    # ------------------------------------------------------------------

    def _refresh_sensor_metadata(self) -> None:
        self._sensor_ids = {}
        self._sensor_site_ids = {}
        self._sensor_site_body_ids = {}
        for name in self.active_sensors:
            sensor_id = mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_SENSOR, str(name))
            self._sensor_ids[name] = int(sensor_id)
            if sensor_id < 0:
                self._sensor_site_ids[name] = -1
                self._sensor_site_body_ids[name] = -1
                continue

            try:
                obj_type = int(self.model.sensor_objtype[sensor_id])
                obj_id = int(self.model.sensor_objid[sensor_id])
            except (TypeError, ValueError, IndexError):
                self._sensor_site_ids[name] = -1
                self._sensor_site_body_ids[name] = -1
                continue

            if obj_type == int(mujoco.mjtObj.mjOBJ_SITE) and obj_id >= 0:
                self._sensor_site_ids[name] = obj_id
                try:
                    self._sensor_site_body_ids[name] = int(self.model.site_bodyid[obj_id])
                except (TypeError, ValueError, IndexError, AttributeError):
                    self._sensor_site_body_ids[name] = -1
            else:
                self._sensor_site_ids[name] = -1
                self._sensor_site_body_ids[name] = -1

        # Instantiate / refresh the ContactAnalyzer.
        if hasattr(self, "_contact_analyzer"):
            self._contact_analyzer.update_data(self.data)
            self._contact_analyzer.update_sensor_site_body_ids(self._sensor_site_body_ids)
        else:
            self._contact_analyzer = ContactAnalyzer(
                self.model, self.data, self._sensor_site_body_ids,
            )

        # Expose descendant data on self for backward compat with tests.
        self._sensor_body_descendants = self._contact_analyzer._sensor_body_descendants
        self._body_to_sensors = self._contact_analyzer._body_to_sensors
        self._step_contact_index = self._contact_analyzer._step_contact_index
        self._step_contact_index_time = self._contact_analyzer._step_contact_index_time

    # ------------------------------------------------------------------
    # Contact analysis delegates
    # ------------------------------------------------------------------

    def _build_sensor_descendant_sets(self) -> None:
        """Pre-compute descendant body sets and reverse body-to-sensor map."""
        self._contact_analyzer.build_descendant_sets()
        self._sensor_body_descendants = self._contact_analyzer._sensor_body_descendants
        self._body_to_sensors = self._contact_analyzer._body_to_sensors
        self._step_contact_index = None
        self._step_contact_index_time = None

    def _body_is_descendant(self, body_id: int, ancestor_id: int) -> bool:
        return self._contact_analyzer.body_is_descendant(body_id, ancestor_id)

    def _contact_touches_site_branch(self, contact_idx: int, site_body_id: int) -> bool:
        # Sync data so tests that replace self.data are respected.
        self._contact_analyzer.data = self.data
        return self._contact_analyzer.contact_touches_site_branch(contact_idx, site_body_id)

    def _get_step_contact_index(self) -> dict[str, list[int]]:
        """Return per-sensor contact index for current step. Built once, cached."""
        # Sync data so tests that replace self.data are respected.
        self._contact_analyzer.data = self.data
        return self._contact_analyzer.get_step_contact_index()

    def _scan_contact_metrics_for_site(self, sensor_name: str, site_id: int) -> dict:
        """Collect nearest/weighted/force metrics in one contact pass for a site."""

        empty = {
            "nearest_idx": -1,
            "nearest_site_pos": None,
            "nearest_contact_pos": None,
            "nearest_dist": float("inf"),
            "weighted_local": None,
            "weighted_force_sum": 0.0,
            "weighted_count": 0,
            "strongest_local": None,
            "strongest_force": 0.0,
            "summed_normal_force": 0.0,
            "summed_tangent_force": 0.0,
            "contact_count": 0,
            "site_rot": None,
        }

        if site_id < 0:
            return empty

        ncon = int(getattr(self.data, "ncon", 0))
        if ncon <= 0:
            return empty

        # Use pre-filtered contact index when available (O(relevant) vs O(ncon)).
        step_index = self._get_step_contact_index()
        relevant_indices = step_index.get(str(sensor_name))

        site_body_id = int(self._sensor_site_body_ids.get(str(sensor_name), -1))
        try:
            site_pos = np.asarray(self.data.site_xpos[site_id], dtype=np.float64).reshape(3)
            site_rot = np.asarray(self.data.site_xmat[site_id], dtype=np.float64).reshape(3, 3)
        except (TypeError, ValueError, IndexError, AttributeError):
            return empty

        site_rot_t = site_rot.T
        weighted_local = np.zeros(3, dtype=np.float64)
        total_weight = 0.0
        used_weighted_contacts = 0
        best_idx = -1
        best_pos = None
        best_dist = float("inf")
        strongest_local = None
        strongest_force = 0.0
        total_normal_force = 0.0
        total_tangent_force = 0.0
        contact_count = 0
        wrench = np.zeros(6, dtype=np.float64)

        if relevant_indices is not None:
            contact_iter = relevant_indices
        else:
            contact_iter = range(ncon)

        # A2: Track best wrench to avoid duplicate mj_contactForce in _build_contact_context
        best_wrench = np.zeros(6, dtype=np.float64)
        # A1: Use pre-allocated scratch buffers
        _diff = self._diff_buf

        for idx in contact_iter:
            if relevant_indices is None:
                if not self._contact_touches_site_branch(idx, site_body_id):
                    continue

            contact = self.data.contact[idx]
            cpos = np.asarray(contact.pos[:3], dtype=np.float64).reshape(3)
            np.subtract(cpos, site_pos, out=_diff)
            dist = math.sqrt(float(_diff[0]) ** 2 + float(_diff[1]) ** 2 + float(_diff[2]) ** 2)
            if dist < best_dist:
                best_idx = idx
                best_dist = dist
                best_pos = cpos

            try:
                mujoco.mj_contactForce(self.model, self.data, int(idx), wrench)
            except (TypeError, ValueError):
                continue

            # A2: Cache wrench for nearest contact
            if idx == best_idx:
                best_wrench[:] = wrench

            normal_force = float(max(0.0, wrench[0]))
            total_normal_force += normal_force
            tangent_force = math.sqrt(float(wrench[1]) ** 2 + float(wrench[2]) ** 2)
            total_tangent_force += tangent_force
            contact_count += 1

            if normal_force <= 0.0:
                continue

            local = site_rot_t @ _diff
            weighted_local += normal_force * local
            total_weight += normal_force
            used_weighted_contacts += 1
            if normal_force > strongest_force:
                strongest_force = normal_force
                strongest_local = local.copy()

        weighted_local_out = None
        if total_weight > 1e-9:
            weighted_local_out = weighted_local / total_weight

        nearest_idx = int(best_idx)
        nearest_site_pos = site_pos
        nearest_contact_pos = best_pos
        nearest_dist = float(best_dist)
        if best_idx < 0 or best_pos is None or best_dist > 0.03:
            nearest_idx = -1
            nearest_site_pos = None
            nearest_contact_pos = None
            nearest_dist = float("inf")

        return {
            "nearest_idx": nearest_idx,
            "nearest_site_pos": nearest_site_pos,
            "nearest_contact_pos": nearest_contact_pos,
            "nearest_dist": nearest_dist,
            "weighted_local": weighted_local_out,
            "weighted_force_sum": float(total_weight),
            "weighted_count": int(used_weighted_contacts),
            "strongest_local": strongest_local,
            "strongest_force": float(strongest_force),
            "summed_normal_force": float(total_normal_force),
            "summed_tangent_force": float(total_tangent_force),
            "contact_count": int(contact_count),
            "site_rot": site_rot,
            "nearest_wrench": best_wrench,
        }

    def _clip_modeled_force(self, force_n: float) -> float:
        force = max(0.0, float(force_n))
        if self._ideal_force_clip_n is None:
            return force
        return float(min(force, float(self._ideal_force_clip_n)))

    @staticmethod
    def _zero_modeled_contact_context() -> dict:
        return ContactAnalyzer._zero_modeled_contact_context()

    def _build_contact_context(self, sensor_name: str, raw_scalar: float | None = None) -> dict[str, Any]:
        is_n1_soft = self._is_n1_soft_touch_sensor(sensor_name)
        is_modeled_soft = self._is_modeled_soft_touch_sensor(sensor_name)

        try:
            raw_force = max(0.0, float(raw_scalar))
        except (TypeError, ValueError):
            raw_force = 0.0

        site_id = int(self._sensor_site_ids.get(sensor_name, -1))

        # Zero-force short-circuit: when zero raw force AND the pre-filtered
        # contact index shows no contacts for this sensor, skip full scan.
        ncon = int(getattr(self.data, "ncon", 0))
        if ncon > 0 and raw_force < 1e-9:
            step_index = self._get_step_contact_index()
            sensor_contact_list = step_index.get(str(sensor_name), [])
            if not sensor_contact_list:
                if is_modeled_soft:
                    return self._zero_modeled_contact_context()
                return {}

        try:
            sim_time = float(getattr(self.data, "time", 0.0))
        except (TypeError, ValueError):
            sim_time = 0.0
        cache_key = (
            str(sensor_name),
            int(site_id),
            int(ncon),
            sim_time,
        )

        # Accumulate cache entries across sensors within the same step.
        if getattr(self, "_contact_scan_cache_time", None) != sim_time:
            self._contact_scan_cache = {}
            self._contact_scan_cache_time = sim_time

        contact_metrics = self._contact_scan_cache.get(cache_key)
        if not isinstance(contact_metrics, dict):
            contact_metrics = self._scan_contact_metrics_for_site(sensor_name, site_id)
            self._contact_scan_cache[cache_key] = contact_metrics

        contact_idx = int(contact_metrics.get("nearest_idx", -1))
        site_pos = contact_metrics.get("nearest_site_pos")
        contact_pos = contact_metrics.get("nearest_contact_pos")
        if contact_idx < 0 or site_pos is None or contact_pos is None:
            if is_modeled_soft:
                return self._zero_modeled_contact_context()
            return {}

        penetration_depth_m = 0.0
        try:
            penetration_depth_m = max(0.0, -float(self.data.contact[int(contact_idx)].dist))
        except (TypeError, ValueError, IndexError, AttributeError):
            penetration_depth_m = 0.0

        local_xy = np.array([0.0, 0.0], dtype=np.float64)
        weighted_local = contact_metrics.get("weighted_local")
        weighted_force_sum = float(contact_metrics.get("weighted_force_sum", 0.0))
        weighted_count = int(contact_metrics.get("weighted_count", 0))
        if isinstance(weighted_local, np.ndarray) and weighted_local.size >= 2:
            local_xy = np.asarray(weighted_local[:2], dtype=np.float64)
        else:
            try:
                site_rot = np.asarray(self.data.site_xmat[site_id], dtype=np.float64).reshape(3, 3)
                local = site_rot.T @ (contact_pos - site_pos)
                local_xy = np.asarray(local[:2], dtype=np.float64)
            except (TypeError, ValueError, IndexError):
                local_xy = np.array([0.0, 0.0], dtype=np.float64)

        if isinstance(weighted_local, np.ndarray) and weighted_local.size >= 3:
            local_xyz = np.asarray(weighted_local[:3], dtype=np.float64)
        else:
            try:
                site_rot = np.asarray(self.data.site_xmat[site_id], dtype=np.float64).reshape(3, 3)
                local = site_rot.T @ (contact_pos - site_pos)
                local_xyz = np.asarray(local[:3], dtype=np.float64)
            except (TypeError, ValueError, IndexError):
                local_xyz = None

        # On rigid/non-flexcomp contacts, symmetric manifolds can collapse the
        # weighted centroid onto the axis, freezing the arc coordinate. If that
        # happens, use the strongest contact as the localization anchor.
        if isinstance(local_xyz, np.ndarray) and local_xyz.size >= 3 and weighted_count >= 2:
            radial = float(np.hypot(float(local_xyz[0]), float(local_xyz[1])))
            if radial <= 1e-4:
                strongest_local = contact_metrics.get("strongest_local")
                strongest_force = float(contact_metrics.get("strongest_force", 0.0))
                if isinstance(strongest_local, np.ndarray) and strongest_local.size >= 3 and strongest_force > 0.0:
                    local_xyz = np.asarray(strongest_local[:3], dtype=np.float64)

        surface_xy = self._surface_projection_xy(sensor_name, local_xyz)
        tip_radius = float(self._sensor_tip_radius_m(sensor_name))
        tip_length = float(2.0 * self._sensor_surface_half_length_m(sensor_name))

        # A2: Use cached wrench from scan instead of re-calling mj_contactForce
        cached_wrench = contact_metrics.get("nearest_wrench")
        if cached_wrench is not None and isinstance(cached_wrench, np.ndarray) and cached_wrench.size >= 6:
            wrench = cached_wrench
        else:
            wrench = np.zeros(6, dtype=np.float64)
            try:
                mujoco.mj_contactForce(self.model, self.data, int(contact_idx), wrench)
            except (TypeError, ValueError):
                wrench[:] = 0.0

        normal_force = float(max(0.0, wrench[0]))
        summed_normal_force = float(contact_metrics.get("summed_normal_force", 0.0))
        contact_count = int(contact_metrics.get("contact_count", 0))
        if weighted_force_sum > 0.0:
            summed_normal_force = float(max(summed_normal_force, weighted_force_sum))
            contact_count = int(max(contact_count, weighted_count))
        if summed_normal_force <= 0.0 and normal_force > 0.0:
            summed_normal_force = normal_force

        has_active_contact = (penetration_depth_m > 0.0) or (summed_normal_force > 0.0)
        if is_modeled_soft:
            # Correct raw-touch under-reporting by promoting branch-aggregated
            # contact force when it is significantly higher than raw scalar.
            if raw_force > 0.0 and summed_normal_force > 0.0:
                if summed_normal_force > ((2.0 * raw_force) + 0.05):
                    effective_force = float(summed_normal_force)
                else:
                    effective_force = float(raw_force)
            elif raw_force > 0.0:
                effective_force = float(raw_force)
            elif has_active_contact and summed_normal_force > 0.0:
                effective_force = float(summed_normal_force)
            else:
                effective_force = 0.0
            effective_force = self._clip_modeled_force(effective_force)
        else:
            effective_force = normal_force

        if is_n1_soft and penetration_depth_m <= 0.0 and effective_force > 0.0:
            stiffness = self._n1_stiffness_n_per_m(sensor_name)
            fallback_depth = effective_force / stiffness
            penetration_depth_m = max(float(penetration_depth_m), float(fallback_depth))

        # -- Tangential force and friction estimate (additive-only) ----------
        _TANGENTIAL_EPSILON = 1e-6
        if self.include_tangential_forces:
            summed_tangent_force = float(contact_metrics.get("summed_tangent_force", 0.0))
            tangent_force_n = float(max(0.0, summed_tangent_force))
            normal_denom = float(max(summed_normal_force, _TANGENTIAL_EPSILON))
            friction_estimate = float(tangent_force_n / normal_denom)
        else:
            tangent_force_n = 0.0
            friction_estimate = 0.0

        return {
            "contact_xy": [float(local_xy[0]), float(local_xy[1])],
            "contact_surface_xy": surface_xy if isinstance(surface_xy, list) else [0.0, 0.0],
            "contact_surface_has_data": bool(surface_xy is not None),
            "contact_surface_radius_m": tip_radius,
            "contact_surface_length_m": tip_length,
            "contact_normal_force": normal_force,
            "contact_normal_force_sum": float(summed_normal_force),
            "contact_count": int(contact_count),
            "contact_tangent_force_xy": [float(wrench[1]), float(wrench[2])],
            "contact_tangent_force_n": tangent_force_n,
            "contact_friction_estimate": friction_estimate,
            "contact_distance_m": float(np.linalg.norm(contact_pos - site_pos)),
            "compression_depth_m": float(penetration_depth_m),
            "effective_contact_force_n": effective_force,
        }

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def clear_sensor_context(self, sensor_name: str | None = None) -> None:
        """Clear runtime context for one sensor or for all sensors."""

        if sensor_name is None:
            self.sensor_context = {}
            return

        key = str(sensor_name)
        if key in self.sensor_context:
            self.sensor_context.pop(key, None)

    def reset(self) -> dict[str, Any]:
        """Reset MuJoCo state and return initial observations."""

        mujoco.mj_resetData(self.model, self.data)
        mujoco.mj_forward(self.model, self.data)
        for processor in self.sensor_processors.values():
            if hasattr(processor, "reset"):
                processor.reset()
        self.sensor_context = {}
        return self._get_observations()

    def step(self, action: np.ndarray | None = None) -> dict[str, Any]:
        """Apply one physics step and return current observations.

        Args:
            action: Actuator commands whose length should match model control
                dimension.  When ``None``, the previous control is held.
        """
        self.step_physics(action=action, nstep=1)
        return self._get_observations()

    def step_physics(self, action: np.ndarray | None = None, nstep: int = 1) -> None:
        """Apply control and advance MuJoCo without observation extraction."""

        if action is not None:
            self.data.ctrl[:] = action

        steps = int(max(1, nstep))
        if steps == 1:
            mujoco.mj_step(self.model, self.data)
            return

        # Use C-side batch stepping when supported, otherwise Python loop.
        if self._mj_step_supports_nstep:
            mujoco.mj_step(self.model, self.data, nstep=steps)
        else:
            for _ in range(steps):
                mujoco.mj_step(self.model, self.data)

    # ------------------------------------------------------------------
    # Observation extraction
    # ------------------------------------------------------------------

    def _all_sensors_ideal(self) -> bool:
        """Return True when every active sensor uses an ideal-family processor."""
        for name in self.active_sensors:
            family = self._sensor_family(name)
            if family != "IDEAL":
                return False
        return True

    def _get_observations_fast(self) -> dict[str, Any]:
        """Fast observation path for optimization with ideal sensors.

        Skips contact context building, signal_vector calls, and debug dict
        construction.  Returns only scalar readings and ideal forces needed
        for fitness evaluation.  Caller must verify ideal-only prerequisite.
        """
        obs = {}
        sensor_ideal_forces = {}
        dt = float(getattr(self.model.opt, "timestep", 0.002))

        for name in self.active_sensors:
            sensor_id = int(self._sensor_ids.get(name, -1))
            if sensor_id < 0:
                continue
            adr = self.model.sensor_adr[sensor_id]
            dim = self.model.sensor_dim[sensor_id]

            if dim == 1:
                raw_scalar = float(self.data.sensordata[adr])
                sensor_ideal_forces[name] = raw_scalar
                reading = self.sensor_processors[name].read(raw_scalar, dt=dt, context=None)
                obs[name] = reading
            else:
                obs[name] = self.data.sensordata[adr:adr + dim].copy()

        if sensor_ideal_forces:
            obs["__ideal_forces__"] = sensor_ideal_forces
        return obs

    def _get_observations(self) -> dict[str, Any]:
        """Extracts data from MuJoCo and applies the Sim2Real MATLAB filters."""
        obs = {}
        sensor_signals = {}
        sensor_contact_context = {}
        sensor_ideal_forces = {}
        dt = float(getattr(self.model.opt, "timestep", 0.002))
        sim_time = float(self.data.time)

        for name in self.active_sensors:
            sensor_id = int(self._sensor_ids.get(name, -1))
            if sensor_id < 0:
                continue
            adr = self.model.sensor_adr[sensor_id]
            dim = self.model.sensor_dim[sensor_id]

            if dim == 1:
                # A6: Read scalar directly, skip .copy() slice
                raw_scalar = float(self.data.sensordata[adr])
                # A3: Use pre-merged static context instead of rebuilding each step
                ctx = dict(self._merged_static_ctx.get(name, {}))
                contact_ctx = self._build_contact_context(name, raw_scalar=raw_scalar)
                ctx.update(contact_ctx)
                ctx.setdefault("sim_time", sim_time)
                if isinstance(contact_ctx, dict) and contact_ctx:
                    sensor_contact_context[name] = dict(contact_ctx)

                effective_scalar = raw_scalar
                if self._is_modeled_soft_touch_sensor(name):
                    try:
                        effective_scalar = float(contact_ctx.get("effective_contact_force_n", raw_scalar))
                    except (TypeError, ValueError):
                        effective_scalar = raw_scalar

                sensor_ideal_forces[name] = float(effective_scalar)

                reading = self.sensor_processors[name].read(effective_scalar, dt=dt, context=ctx)
                obs[name] = reading

                if hasattr(self.sensor_processors[name], "signal_vector"):
                    signal = np.asarray(self.sensor_processors[name].signal_vector(), dtype=np.float64).reshape(-1)
                    if signal.size > 0:
                        sensor_signals[name] = signal
            else:
                obs[name] = self.data.sensordata[adr:adr + dim].copy()

        if sensor_signals:
            obs["__sensor_signals__"] = sensor_signals
        if sensor_contact_context:
            obs["__contact_context__"] = sensor_contact_context
        if sensor_ideal_forces:
            obs["__ideal_forces__"] = sensor_ideal_forces

        if self.include_kinematics:
            obs["__kinematics__"] = self._get_kinematic_observations()

        return obs
