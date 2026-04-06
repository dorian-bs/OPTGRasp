"""Runtime module for robot_grasp.simulator.pinch_task.

Role in runtime architecture:
    Bridges MuJoCo stepping, reset semantics, and sensor/control integration for runtime execution.
Key collaborators:
    - `robot_grasp.config.paths.DATA_DIR`
    - `robot_grasp.robotics.sensing.defaults`
    - `robot_grasp.robotics.sensing.factory.build_sensor_processor`
Invariants and safety constraints:
    - Preserve deterministic reset lifecycle and scenario synchronization semantics.
    - Keep XML path and XML string loading behavior consistent and explicit.
"""


import hashlib
import logging
from collections import defaultdict
from pathlib import Path
import xml.etree.ElementTree as ET

import mujoco
import numpy as np
import re

from robot_grasp.config.paths import DATA_DIR
from robot_grasp.robotics.sensing import defaults as sensor_defaults
from robot_grasp.robotics.sensing.factory import build_sensor_processor

logger = logging.getLogger(__name__)

# Module-level MjModel cache. MjModel is immutable after compilation,
# so reusing it across PinchTaskEnv instances within the same process is safe.
# MjData must always be freshly allocated.
_model_cache: dict[str, "mujoco.MjModel"] = {}
_MODEL_CACHE_MAX_SIZE = 4


def clear_model_cache() -> None:
    """Clear the compiled MjModel cache. Call on optimization stop."""
    _model_cache.clear()


def _is_relative_path(path_value):
    """Return True when a MuJoCo file path should be resolved against XML dir."""

    text = str(path_value or "").strip()
    if not text:
        return False
    if text.startswith(("http://", "https://", "package://", "file://")):
        return False
    return not Path(text).is_absolute()


def _prepare_xml_string_for_loading(xml_string, xml_path=None):
    """Resolve relative XML file references against the source XML directory."""

    if not xml_string or not xml_path:
        return xml_string

    try:
        base_dir = Path(xml_path).expanduser().resolve().parent
    except (OSError, RuntimeError, TypeError, ValueError):
        return xml_string

    try:
        root = ET.fromstring(xml_string)
    except ET.ParseError:
        return xml_string

    for compiler in root.iter("compiler"):
        for attr_name in ("meshdir", "texturedir", "assetdir"):
            attr_value = compiler.get(attr_name)
            if _is_relative_path(attr_value):
                compiler.set(attr_name, str((base_dir / str(attr_value)).resolve()))

    for node in root.iter():
        file_attr = node.get("file")
        if not _is_relative_path(file_attr):
            continue

        # Keep basename-only mesh/texture filenames intact so MuJoCo can
        # combine them with compiler meshdir/texturedir when provided.
        tag = str(node.tag or "").strip().lower()
        file_text = str(file_attr).strip()
        has_explicit_subpath = ("/" in file_text) or ("\\" in file_text)
        if tag == "include" or has_explicit_subpath:
            node.set("file", str((base_dir / file_text).resolve()))

    return ET.tostring(root, encoding="unicode")


def _detect_soft_touch_sensor_names(xml_string):
    """Return touch sensor names whose site is mounted in a body with flex/flexcomp."""

    if not xml_string:
        return set()

    try:
        root = ET.fromstring(xml_string)
    except ET.ParseError:
        return set()

    sensor_block = root.find("sensor")
    if sensor_block is None:
        return set()

    touch_site_to_name = {}
    for sensor in sensor_block.findall("touch"):
        sensor_name = str(sensor.get("name") or "").strip()
        site_name = str(sensor.get("site") or "").strip()
        if sensor_name and site_name:
            touch_site_to_name[site_name] = sensor_name
    if not touch_site_to_name:
        return set()

    soft_sites = set()

    def _walk_body(body_elem, inherited_soft=False):
        local_soft = inherited_soft or any(
            str(child.tag or "").strip().lower() in {"flex", "flexcomp"}
            for child in list(body_elem)
        )

        for site_elem in body_elem.findall("site"):
            site_name = str(site_elem.get("name") or "").strip()
            if local_soft and site_name:
                soft_sites.add(site_name)

        for child_body in body_elem.findall("body"):
            _walk_body(child_body, inherited_soft=local_soft)

    worldbody = root.find("worldbody")
    if worldbody is not None:
        for body in worldbody.findall("body"):
            _walk_body(body, inherited_soft=False)

    return {
        touch_site_to_name[site_name]
        for site_name in soft_sites
        if site_name in touch_site_to_name
    }

class PinchTaskEnv:
    """Environment wrapper used by runtime and validation workflows."""

    @staticmethod
    def _load_or_cache_model(xml_string):
        """Reuse compiled MjModel when XML content is unchanged.

        MjModel is immutable after compilation — sharing it across resets is safe.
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
            "MjModel cache miss — compiled new model",
            extra={"event": "mjmodel_cache_miss", "xml_hash": xml_hash[:12], "cache_size": len(_model_cache)},
        )
        return model, data, True

    def __init__(
        self,
        xml_string,
        sensor_config,
        xml_path=None,
        sensor_saturation_limits_enabled=sensor_defaults.DEFAULT_SENSOR_SATURATION_LIMITS_ENABLED,
        load_from_path=False,
        ideal_force_clip_n=200.0,
        sensor_strict_mode=False,
        sensor_processor_cache=None,
    ):
        """
        sensor_config is a dictionary
        Example: {"tactile_left_tip": "N1", "tactile_right_tip": "G1", "torque_left_j1": "ideal"}

        sensor_processor_cache: optional SensorProcessorCache to reuse loaded
            processors across resets instead of re-building them.
        """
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

        self.sensor_processors = {}
        self.sensor_configs = {}
        self.sensor_context = {}
        self._default_sensor_context = {}
        self._sensor_ids = {}
        self._sensor_site_ids = {}
        self._sensor_site_body_ids = {}
        self._contact_scan_cache = {}
        self._contact_scan_cache_time = None
        self._step_contact_index = None
        self._step_contact_index_time = None
        self._step_contact_index_ncon = None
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

    def _build_sensor_classification_cache(self):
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

    def _sensor_tip_radius_m(self, sensor_name: str) -> float:
        cfg = self.sensor_configs.get(str(sensor_name), {})
        if not isinstance(cfg, dict):
            return 0.5 * float(sensor_defaults.DEFAULT_TIP_DIAMETER_M)

        tip_xml = cfg.get("tip_xml", {}) if isinstance(cfg, dict) else {}
        params = tip_xml.get("params", {}) if isinstance(tip_xml, dict) else {}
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

    def _sensor_tip_length_m(self, sensor_name: str) -> float:
        cfg = self.sensor_configs.get(str(sensor_name), {})
        if not isinstance(cfg, dict):
            return float(sensor_defaults.DEFAULT_TIP_LENGTH_M)

        tip_xml = cfg.get("tip_xml", {}) if isinstance(cfg, dict) else {}
        params = tip_xml.get("params", {}) if isinstance(tip_xml, dict) else {}
        if isinstance(params, dict):
            for key in ("tip_length_m", "tip_length"):
                if key in params:
                    try:
                        l = float(params.get(key))
                        if l > 0.0:
                            return l
                    except (TypeError, ValueError):
                        pass

        return float(sensor_defaults.DEFAULT_TIP_LENGTH_M)

    def _sensor_surface_half_length_m(self, sensor_name: str) -> float:
        cfg = self.sensor_configs.get(str(sensor_name), {})
        if isinstance(cfg, dict):
            tip_xml = cfg.get("tip_xml", {}) if isinstance(cfg, dict) else {}
            params = tip_xml.get("params", {}) if isinstance(tip_xml, dict) else {}
            if isinstance(params, dict):
                try:
                    tip_center_z = float(params.get("tip_center_z"))
                    touch_site_z = float(params.get("touch_site_z"))
                    return max(0.0, abs(tip_center_z - touch_site_z))
                except (TypeError, ValueError):
                    pass

        return 0.5 * float(self._sensor_tip_length_m(sensor_name))

    def _refresh_sensor_metadata(self):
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

        self._build_sensor_descendant_sets()

    def _build_sensor_descendant_sets(self):
        """Pre-compute descendant body sets and reverse body-to-sensor map.

        Called once at model init.  Enables O(n_contacts) per-step contact
        routing instead of O(n_contacts × n_sensors) tree walks.
        """
        self._sensor_body_descendants = {}
        for name, site_body_id in self._sensor_site_body_ids.items():
            if site_body_id < 0:
                continue
            descendants = set()
            for b in range(self.model.nbody):
                if self._body_is_descendant(b, site_body_id):
                    descendants.add(int(b))
            self._sensor_body_descendants[name] = frozenset(descendants)

        # Reverse map: body_id -> set of sensor names whose branch contains it.
        self._body_to_sensors = {}
        for name, descendants in self._sensor_body_descendants.items():
            for body_id in descendants:
                self._body_to_sensors.setdefault(body_id, set()).add(name)

        # Invalidate per-step contact index cache.
        self._step_contact_index = None
        self._step_contact_index_time = None

    def _body_is_descendant(self, body_id: int, ancestor_id: int) -> bool:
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

    def _contact_touches_site_branch(self, contact_idx: int, site_body_id: int) -> bool:
        if site_body_id < 0:
            return True

        try:
            contact = self.data.contact[int(contact_idx)]
            geom1 = int(contact.geom1)
            geom2 = int(contact.geom2)
        except (TypeError, ValueError, IndexError, AttributeError):
            return False

        # Flex-generated contacts can expose sentinel geom ids; keep them eligible.
        if geom1 < 0 and geom2 < 0:
            return False

        if geom1 < 0 or geom2 < 0:
            rigid_geom = geom2 if geom1 < 0 else geom1
            try:
                rigid_body = int(self.model.geom_bodyid[rigid_geom])
            except (TypeError, ValueError, IndexError, AttributeError):
                return True

            # Ignore internal flex-rigid contacts inside the sensor branch.
            if self._body_is_descendant(rigid_body, site_body_id):
                return False
            return True

        try:
            body1 = int(self.model.geom_bodyid[geom1])
            body2 = int(self.model.geom_bodyid[geom2])
        except (TypeError, ValueError, IndexError, AttributeError):
            return True

        if body1 < 0 or body2 < 0:
            return True

        in_branch_1 = self._body_is_descendant(body1, site_body_id)
        in_branch_2 = self._body_is_descendant(body2, site_body_id)

        # Skip internal branch contacts so modeled force context tracks
        # branch-vs-external interactions only.
        if in_branch_1 and in_branch_2:
            return False
        return in_branch_1 or in_branch_2

    def _get_step_contact_index(self):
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
        body_to_sensors = getattr(self, "_body_to_sensors", {})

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
                # Flex-generated sentinel geom: route to sensors where the
                # rigid-side body is NOT inside the sensor branch (external contact).
                rigid_geom = geom2 if geom1 < 0 else geom1
                try:
                    rigid_body = int(self.model.geom_bodyid[rigid_geom])
                except (TypeError, ValueError, IndexError, AttributeError):
                    # Cannot determine body — include for all sensors that have
                    # descendant sets (conservative).
                    for name in self._sensor_body_descendants:
                        sensor_contacts[name].append(idx)
                    continue

                # This contact touches ANY sensor whose branch does NOT contain
                # the rigid body (external flex contact).
                sensors_containing_rigid = body_to_sensors.get(rigid_body, set())
                for name in self._sensor_body_descendants:
                    if name not in sensors_containing_rigid:
                        sensor_contacts[name].append(idx)
                continue

            try:
                body1 = int(self.model.geom_bodyid[geom1])
                body2 = int(self.model.geom_bodyid[geom2])
            except (TypeError, ValueError, IndexError, AttributeError):
                # Unknown bodies — include conservatively.
                for name in self._sensor_body_descendants:
                    sensor_contacts[name].append(idx)
                continue

            sensors1 = body_to_sensors.get(body1, set())
            sensors2 = body_to_sensors.get(body2, set())
            touching = sensors1 | sensors2
            for name in touching:
                in1 = name in sensors1
                in2 = name in sensors2
                # Skip internal branch contacts (both bodies inside sensor).
                if in1 and in2:
                    continue
                sensor_contacts[name].append(idx)

        self._step_contact_index = dict(sensor_contacts)
        self._step_contact_index_time = sim_time
        self._step_contact_index_ncon = ncon
        return self._step_contact_index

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
        contact_count = 0
        wrench = np.zeros(6, dtype=np.float64)

        if relevant_indices is not None:
            # Fast path: iterate only pre-filtered contacts for this sensor.
            contact_iter = relevant_indices
        else:
            # Fallback: iterate all contacts with per-contact branch check.
            contact_iter = range(ncon)

        for idx in contact_iter:
            if relevant_indices is None:
                if not self._contact_touches_site_branch(idx, site_body_id):
                    continue

            contact = self.data.contact[idx]
            cpos = np.asarray(contact.pos[:3], dtype=np.float64).reshape(3)
            dist = float(np.linalg.norm(cpos - site_pos))
            if dist < best_dist:
                best_idx = idx
                best_dist = dist
                best_pos = cpos

            try:
                mujoco.mj_contactForce(self.model, self.data, int(idx), wrench)
            except (TypeError, ValueError):
                continue

            normal_force = float(max(0.0, wrench[0]))
            total_normal_force += normal_force
            contact_count += 1

            if normal_force <= 0.0:
                continue

            local = site_rot_t @ (cpos - site_pos)
            weighted_local += normal_force * np.asarray(local[:3], dtype=np.float64)
            total_weight += normal_force
            used_weighted_contacts += 1
            if normal_force > strongest_force:
                strongest_force = normal_force
                strongest_local = np.asarray(local[:3], dtype=np.float64)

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
            "contact_count": int(contact_count),
            "site_rot": site_rot,
        }

    def _clip_modeled_force(self, force_n: float) -> float:
        force = max(0.0, float(force_n))
        if self._ideal_force_clip_n is None:
            return force
        return float(min(force, float(self._ideal_force_clip_n)))

    @staticmethod
    def _zero_modeled_contact_context() -> dict:
        return {
            "contact_normal_force": 0.0,
            "contact_normal_force_sum": 0.0,
            "contact_count": 0,
            "effective_contact_force_n": 0.0,
            "compression_depth_m": 0.0,
        }

    def _surface_projection_xy(self, sensor_name: str, local_xyz: np.ndarray | None):
        if local_xyz is None:
            return None
        try:
            xyz = np.asarray(local_xyz, dtype=np.float64).reshape(3)
        except (TypeError, ValueError):
            return None

        # Canonicalize right-side fingertip local frames to the same angular
        # convention as left tips so side-mirrored kinematics do not rotate the
        # A2 surface coordinate by half a turn.
        if self._is_right_tip_sensor(sensor_name):
            xyz = xyz.copy()
            xyz[0] = -float(xyz[0])
            xyz[1] = -float(xyz[1])

        theta = float(np.arctan2(float(xyz[1]), float(xyz[0])))
        radius = float(max(1e-6, self._sensor_tip_radius_m(sensor_name)))
        half_len = float(max(0.0, self._sensor_surface_half_length_m(sensor_name)))

        # Unwrap coordinate system:
        # - x: arc-length around circumference
        # - y: axial coordinate with hemispherical cap continuation on both ends
        # For caps, x contracts with the local cap radius so the outline remains rounded.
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

    @staticmethod
    def _is_right_tip_sensor(sensor_name: str) -> bool:
        tokens = [
            tok
            for tok in re.split(r"[^a-z0-9]+", str(sensor_name or "").strip().lower())
            if tok
        ]
        if not tokens:
            return False
        return "right" in tokens or "r" in tokens

    def _build_contact_context(self, sensor_name: str, raw_scalar=None):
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
            "contact_distance_m": float(np.linalg.norm(contact_pos - site_pos)),
            "compression_depth_m": float(penetration_depth_m),
            "effective_contact_force_n": effective_force,
        }

    def set_sensor_context(self, sensor_name=None, **context):
        """Update runtime context for one sensor or all modeled sensors."""

        if sensor_name is None:
            for name in self.active_sensors:
                base = dict(self.sensor_context.get(name, {}))
                base.update(context)
                self.sensor_context[name] = base
            return

        key = str(sensor_name)
        if key not in self.active_sensors:
            return
        base = dict(self.sensor_context.get(key, {}))
        base.update(context)
        self.sensor_context[key] = base

    def clear_sensor_context(self, sensor_name=None):
        """Clear runtime context for one sensor or for all sensors."""

        if sensor_name is None:
            self.sensor_context = {}
            return

        key = str(sensor_name)
        if key in self.sensor_context:
            self.sensor_context.pop(key, None)

    def reset(self):
        """Reset MuJoCo state and return initial observations."""

        mujoco.mj_resetData(self.model, self.data)
        mujoco.mj_forward(self.model, self.data)
        for processor in self.sensor_processors.values():
            if hasattr(processor, "reset"):
                processor.reset()
        self.sensor_context = {}
        return self._get_observations()

    def step(self, action=None):
        """
        Apply one physics step and return current observations.
        action: array-like of actuator commands (length should match model control dimension).
        """
        self.step_physics(action=action, nstep=1)
        return self._get_observations()

    def step_physics(self, action=None, nstep=1):
        """Apply control and advance MuJoCo without observation extraction."""

        if action is not None:
            self.data.ctrl[:] = action

        steps = int(max(1, nstep))
        if steps == 1:
            mujoco.mj_step(self.model, self.data)
            return

        # Prefer MuJoCo's native C-side stepping loop when available.
        try:
            mujoco.mj_step(self.model, self.data, nstep=steps)
            return
        except TypeError:
            pass

        for _ in range(steps):
            mujoco.mj_step(self.model, self.data)

    def _all_sensors_ideal(self):
        """Return True when every active sensor uses an ideal-family processor."""
        for name in self.active_sensors:
            family = self._sensor_family(name)
            if family != "IDEAL":
                return False
        return True

    def _get_observations_fast(self):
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

    def _get_observations(self):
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

            raw_val = self.data.sensordata[adr:adr+dim].copy()

            if dim == 1:
                ctx = dict(self._default_sensor_context.get(name, {}))
                ctx.update(self.sensor_context.get(name, {}))
                raw_scalar = float(raw_val[0]) if raw_val.size > 0 else 0.0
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
                obs[name] = raw_val

        if sensor_signals:
            obs["__sensor_signals__"] = sensor_signals
        if sensor_contact_context:
            obs["__contact_context__"] = sensor_contact_context
        if sensor_ideal_forces:
            obs["__ideal_forces__"] = sensor_ideal_forces

        return obs

