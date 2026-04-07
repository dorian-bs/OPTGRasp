"""Dedicated JSON file I/O service extracted from SharedState.

Role in runtime architecture:
    Encapsulates all filesystem persistence (save, load, list, delete) for
    controller profiles, setup recipes, sensor/plot/optimization preferences,
    and optimization results.  Returns pure data (dicts, lists, booleans) and
    never writes to SharedState directly, preserving the lock-safety boundary.

Key collaborators:
    - ``robot_grasp.ui.runtime.shared.state.SharedState`` -- delegates all I/O
      through a ``self.persistence`` attribute.
    - ``robot_grasp.ui.runtime.shared.defaults`` -- supplies canonical defaults,
      validation ranges, and normalization helpers.
    - ``robot_grasp.config.paths`` -- provides default directory locations.

Invariants and safety constraints:
    - File I/O must never be performed while holding the SharedState lock.
    - All returned data is plain Python (dicts, lists, scalars) -- callers are
      responsible for applying results to SharedState under lock.
    - Protected profile / recipe names are rejected at the persistence layer.
"""

import json
import logging
import math
from datetime import datetime
from pathlib import Path

import robot_grasp.ui.runtime.shared.defaults as ui_defaults

CONTROLLER_CONFIG_SCHEMA_VERSION = 1
SETUP_RECIPE_SCHEMA_VERSION = 1
PLOT_PREFERENCES_SCHEMA_VERSION = 1
SENSOR_PREFERENCES_SCHEMA_VERSION = 1
OPTIMIZATION_RESULT_SCHEMA_VERSION = 1
OPTIMIZATION_PREFERENCES_SCHEMA_VERSION = 1

PROTECTED_CONTROLLER_CONFIGS = {ui_defaults.DEFAULT_CONTROLLER_CONFIG_FILENAME}
PROTECTED_SETUP_RECIPES = {ui_defaults.DEFAULT_SETUP_RECIPE_FILENAME}

logger = logging.getLogger(__name__)


class PersistenceService:
    """Handles all JSON file I/O for SharedState persistence.

    Constructor takes directory paths; all methods operate on those directories
    and return pure data.  The caller (SharedState) is responsible for writing
    returned values to state fields under lock.
    """

    def __init__(self, persistence_dir, optimization_results_dir):
        self._persistence_dir = Path(persistence_dir)
        self._optimization_results_dir = Path(optimization_results_dir)

    # ------------------------------------------------------------------
    # Path helpers
    # ------------------------------------------------------------------

    def _ensure_persistence_dir(self):
        """Ensure the persistence directory exists and return it."""
        self._persistence_dir.mkdir(parents=True, exist_ok=True)
        return self._persistence_dir

    def last_profile_path(self):
        """Return path to the file storing the last-used controller profile."""
        return self._ensure_persistence_dir() / ".last_profile.json"

    def plot_preferences_path(self):
        """Return path to the persistent UI plot-preferences file."""
        return self._ensure_persistence_dir() / ".ui_plot_preferences.json"

    def sensor_preferences_path(self):
        """Return path to the persistent sensor-selector preferences file."""
        return self._ensure_persistence_dir() / ".ui_sensor_preferences.json"

    def optimization_results_dir(self):
        """Return the optimization-result directory, creating it if needed."""
        self._optimization_results_dir.mkdir(parents=True, exist_ok=True)
        return self._optimization_results_dir

    def optimization_preferences_path(self):
        """Return path to the persistent optimization-preferences file."""
        return self._ensure_persistence_dir() / ".ui_optimization_preferences.json"

    def last_xml_path(self):
        """Return path to the file storing the last-used robot XML."""
        return self._ensure_persistence_dir() / ".last_xml.json"

    def setup_recipe_dir(self):
        """Return the setup-recipe directory, creating it if needed."""
        path = self._persistence_dir / "setup_recipes"
        path.mkdir(parents=True, exist_ok=True)
        return path

    def last_setup_recipe_path(self):
        """Return path to the file storing the last-used setup recipe."""
        return self.setup_recipe_dir() / ".last_setup_recipe.json"

    # ------------------------------------------------------------------
    # JSON helpers
    # ------------------------------------------------------------------

    @staticmethod
    def normalize_float_for_json(value):
        """Round-trip floats into stable, human-readable persisted values."""
        try:
            out = float(value)
        except (TypeError, ValueError):
            return 0.0
        if not math.isfinite(out):
            return 0.0
        out = float(round(out, 6))
        if out == 0.0:
            out = 0.0
        return out

    @classmethod
    def normalize_persisted_json(cls, value):
        """Recursively normalize persisted JSON values to reduce float noise."""
        if isinstance(value, dict):
            return {
                str(k): cls.normalize_persisted_json(v)
                for k, v in value.items()
                if isinstance(k, (str, int, float, bool))
            }
        if isinstance(value, list):
            return [cls.normalize_persisted_json(v) for v in value]
        if isinstance(value, tuple):
            return [cls.normalize_persisted_json(v) for v in value]
        if isinstance(value, bool):
            return bool(value)
        if isinstance(value, int):
            return int(value)
        if isinstance(value, float):
            return cls.normalize_float_for_json(value)
        return value

    @classmethod
    def write_json(cls, path, payload):
        """Best-effort JSON write helper used for lightweight metadata files."""
        normalized_payload = cls.normalize_persisted_json(payload)
        try:
            with open(path, 'w') as f:
                json.dump(normalized_payload, f, indent=2)
            return True
        except OSError:
            return False

    @staticmethod
    def read_json_field(path, field):
        """Read one string field from a JSON file; return ``None`` on failure."""
        if not path.exists():
            return None
        try:
            with open(path, 'r') as f:
                data = json.load(f)
        except (OSError, json.JSONDecodeError, TypeError):
            return None
        value = data.get(field)
        if isinstance(value, str) and value:
            return value
        return None

    # ------------------------------------------------------------------
    # Name normalization and protection
    # ------------------------------------------------------------------

    @staticmethod
    def normalize_controller_config_name(name):
        """Normalize profile name to a non-empty ``.json`` filename."""
        file_name = str(name or "").strip()
        if not file_name:
            file_name = ui_defaults.DEFAULT_CONTROLLER_CONFIG_NAME
        if not file_name.endswith('.json'):
            file_name += '.json'
        return file_name

    @staticmethod
    def normalize_setup_recipe_name(name):
        """Normalize recipe name to a non-empty ``.json`` filename."""
        file_name = str(name or "").strip()
        if not file_name:
            file_name = ui_defaults.DEFAULT_SETUP_RECIPE_NAME
        if not file_name.endswith('.json'):
            file_name += '.json'
        return file_name

    @classmethod
    def is_protected_controller_config_name(cls, name):
        """Check whether a config is protected from overwrite/delete actions."""
        return cls.normalize_controller_config_name(name) in PROTECTED_CONTROLLER_CONFIGS

    @classmethod
    def is_protected_setup_recipe_name(cls, name):
        """Check whether a setup recipe name is protected."""
        return cls.normalize_setup_recipe_name(name) in PROTECTED_SETUP_RECIPES

    def normalize_optimization_result_name(self, name):
        """Normalize optimization result name, auto-generating if empty."""
        file_name = str(name or "").strip()
        if not file_name:
            out_dir = self.optimization_results_dir()
            next_id = 1
            for existing in out_dir.glob("opt_*.json"):
                stem = str(existing.stem)
                suffix = stem.removeprefix("opt_")
                if suffix.isdigit():
                    next_id = max(next_id, int(suffix) + 1)
            file_name = f"opt_{next_id:04d}"
        if not file_name.endswith(".json"):
            file_name += ".json"
        return file_name

    @staticmethod
    def normalize_optimization_preference_value(value, default_value=None):
        """Normalize persisted optimization preferences for stable, readable JSON."""
        if isinstance(default_value, bool):
            return bool(value)
        if isinstance(default_value, int) and not isinstance(default_value, bool):
            try:
                return int(value)
            except (TypeError, ValueError):
                return int(default_value)
        if isinstance(default_value, float):
            try:
                out = float(value)
            except (TypeError, ValueError):
                out = float(default_value)
            if not math.isfinite(out):
                out = float(default_value)
            return PersistenceService.normalize_float_for_json(out)
        if isinstance(default_value, str):
            return str(value or "")
        if isinstance(value, float):
            return PersistenceService.normalize_float_for_json(float(value))
        return value

    # ------------------------------------------------------------------
    # Last-used tracking (pure file I/O, no state writes)
    # ------------------------------------------------------------------

    def write_last_used_profile(self, profile_name):
        """Persist the active controller profile name for next app startup."""
        if not profile_name:
            return
        name = profile_name if profile_name.endswith('.json') else f"{profile_name}.json"
        self.write_json(self.last_profile_path(), {"last_profile": name})
        return name

    def get_last_used_profile(self):
        """Return the last-used controller profile filename, if available."""
        return self.read_json_field(self.last_profile_path(), "last_profile")

    def write_last_used_xml(self, xml_rel_path):
        """Persist the active XML relative path for next app startup."""
        if not xml_rel_path:
            return
        self.write_json(self.last_xml_path(), {"last_xml": str(xml_rel_path)})

    def get_last_used_xml(self):
        """Return the last-used XML path, if available."""
        return self.read_json_field(self.last_xml_path(), "last_xml")

    def write_last_used_setup_recipe(self, recipe_name):
        """Persist the active setup-recipe filename for next app startup."""
        if not recipe_name:
            return
        name = recipe_name if recipe_name.endswith('.json') else f"{recipe_name}.json"
        self.write_json(self.last_setup_recipe_path(), {"last_setup_recipe": name})
        return name

    def get_last_used_setup_recipe(self):
        """Return the last-used setup recipe filename, if available."""
        return self.read_json_field(self.last_setup_recipe_path(), "last_setup_recipe")

    # ------------------------------------------------------------------
    # List operations
    # ------------------------------------------------------------------

    def get_saved_configs(self):
        """List available controller config files in the config directory."""
        out_dir = self._ensure_persistence_dir()
        return sorted([f.name for f in out_dir.glob('*.json') if not f.name.startswith('.')])

    def get_saved_setup_recipes(self):
        """List saved setup recipe files from the recipe directory."""
        out_dir = self.setup_recipe_dir()
        return sorted([f.name for f in out_dir.glob('*.json') if not f.name.startswith('.')])

    def get_saved_optimization_results(self):
        """List saved optimization result files from the result directory."""
        out_dir = self.optimization_results_dir()
        return sorted([f.name for f in out_dir.glob("*.json") if not f.name.startswith(".")])

    # ------------------------------------------------------------------
    # Plot preferences I/O
    # ------------------------------------------------------------------

    def read_plot_preferences(self):
        """Read plot preferences from disk.  Returns parsed dict or ``None``."""
        path = self.plot_preferences_path()
        if not path.exists():
            return None
        try:
            with open(path, 'r') as f:
                data = json.load(f)
        except (OSError, json.JSONDecodeError, TypeError, ValueError):
            return None
        if not isinstance(data, dict):
            return None
        return data

    def write_plot_preferences(self, payload):
        """Persist plot-preferences payload to disk."""
        return self.write_json(self.plot_preferences_path(), payload)

    # ------------------------------------------------------------------
    # Sensor preferences I/O
    # ------------------------------------------------------------------

    def read_sensor_preferences(self):
        """Read sensor preferences from disk.  Returns parsed dict or ``None``."""
        path = self.sensor_preferences_path()
        if not path.exists():
            return None
        try:
            with open(path, 'r') as f:
                data = json.load(f)
        except (OSError, json.JSONDecodeError, TypeError, ValueError):
            return None
        if not isinstance(data, dict):
            return None
        return data

    def write_sensor_preferences(self, payload):
        """Persist sensor-preferences payload to disk."""
        return self.write_json(self.sensor_preferences_path(), payload)

    # ------------------------------------------------------------------
    # Optimization preferences I/O
    # ------------------------------------------------------------------

    def read_optimization_preferences(self):
        """Read optimization preferences from disk.  Returns parsed dict or ``None``."""
        path = self.optimization_preferences_path()
        if not path.exists():
            return None
        try:
            with open(path, "r") as f:
                data = json.load(f)
        except (OSError, json.JSONDecodeError, TypeError, ValueError):
            return None
        if not isinstance(data, dict):
            return None
        return data

    def write_optimization_preferences(self, payload):
        """Persist optimization-preferences payload to disk."""
        return self.write_json(self.optimization_preferences_path(), payload)

    # ------------------------------------------------------------------
    # Optimization results I/O
    # ------------------------------------------------------------------

    def read_optimization_result(self, name):
        """Load one optimization result by name.  Returns dict or ``None``."""
        if not name:
            return None
        file_name = name if str(name).endswith(".json") else f"{name}.json"
        path = self.optimization_results_dir() / file_name
        if not path.exists():
            return None
        try:
            with open(path, "r") as f:
                data = json.load(f)
        except (OSError, json.JSONDecodeError, TypeError):
            return None
        if not isinstance(data, dict):
            return None
        return data

    def write_optimization_result(self, result_name, payload):
        """Save an optimization result payload to disk.

        Returns ``(bool, str)`` -- success flag and the resolved filename.
        """
        if not isinstance(payload, dict):
            return False, ""

        file_name = self.normalize_optimization_result_name(result_name)
        out_dir = self.optimization_results_dir()
        path = out_dir / file_name
        result_payload = dict(payload)
        result_payload["schema_version"] = int(
            result_payload.get("schema_version", OPTIMIZATION_RESULT_SCHEMA_VERSION)
            or OPTIMIZATION_RESULT_SCHEMA_VERSION
        )
        result_payload["saved_name"] = str(Path(file_name).stem)
        result_payload["saved_at_utc"] = datetime.utcnow().isoformat(timespec="seconds") + "Z"

        if not self.write_json(path, result_payload):
            return False, ""
        return True, str(path.name)

    # ------------------------------------------------------------------
    # Setup recipe I/O
    # ------------------------------------------------------------------

    def read_setup_recipe(self, name):
        """Load one setup recipe by name.  Returns dict or ``None``."""
        if not name:
            return None
        file_name = name if str(name).endswith('.json') else f"{name}.json"
        path = self.setup_recipe_dir() / file_name
        if not path.exists():
            return None
        try:
            with open(path, 'r') as f:
                data = json.load(f)
        except (OSError, json.JSONDecodeError, TypeError):
            return None
        if not isinstance(data, dict):
            return None
        return data

    def write_setup_recipe(self, recipe_name, recipe_payload):
        """Save a setup recipe payload with schema/version metadata.

        Returns ``(bool, str)`` -- success flag and the resolved filename.
        """
        if not recipe_name or not isinstance(recipe_payload, dict):
            return False, ""
        file_name = self.normalize_setup_recipe_name(recipe_name)
        if self.is_protected_setup_recipe_name(file_name):
            logger.warning(
                "Refusing to overwrite protected setup recipe",
                extra={
                    "event": "setup_recipe_overwrite_protected",
                    "file_name": str(file_name),
                },
            )
            return False, ""
        payload = dict(recipe_payload)
        payload["schema_version"] = int(
            payload.get("schema_version", SETUP_RECIPE_SCHEMA_VERSION)
            or SETUP_RECIPE_SCHEMA_VERSION
        )
        payload["recipe_name"] = str(Path(file_name).stem)

        out_dir = self.setup_recipe_dir()
        path = out_dir / file_name
        if not self.write_json(path, payload):
            return False, ""
        logger.info(
            "Saved setup recipe",
            extra={
                "event": "setup_recipe_saved",
                "path": str(path),
            },
        )
        return True, str(path.name)

    def delete_setup_recipe_file(self, recipe_name):
        """Delete a setup recipe file from disk.

        Returns ``(bool, str)`` -- success flag and the normalized filename.
        """
        file_name = self.normalize_setup_recipe_name(recipe_name)
        if self.is_protected_setup_recipe_name(file_name):
            logger.warning(
                "Refusing to delete protected setup recipe",
                extra={
                    "event": "setup_recipe_delete_protected",
                    "file_name": str(file_name),
                },
            )
            return False, file_name

        path = self.setup_recipe_dir() / file_name
        if not path.exists() or not path.is_file():
            return False, file_name

        try:
            path.unlink()
        except OSError:
            return False, file_name

        return True, file_name

    # ------------------------------------------------------------------
    # Controller config I/O
    # ------------------------------------------------------------------

    def read_controller_config(self, name):
        """Load a controller profile from disk.  Returns dict or ``None``."""
        if not name:
            return None
        if not name.endswith('.json'):
            name += '.json'

        path = self._persistence_dir / name
        if not path.exists():
            logger.error(
                "Could not find controller config",
                extra={
                    "event": "controller_config_missing",
                    "path": str(path),
                },
            )
            return None

        try:
            with open(path, 'r') as f:
                data = json.load(f)
        except (OSError, json.JSONDecodeError, TypeError):
            return None
        if not isinstance(data, dict):
            return None
        return data

    def write_controller_config(self, file_name, data):
        """Save a controller config payload to disk.

        Returns ``bool`` indicating success.
        """
        if self.is_protected_controller_config_name(file_name):
            logger.warning(
                "Refusing to overwrite protected controller config",
                extra={
                    "event": "controller_config_overwrite_protected",
                    "file_name": str(file_name),
                },
            )
            return False

        out_dir = self._ensure_persistence_dir()
        path = out_dir / file_name

        if not self.write_json(path, data):
            return False
        logger.info(
            "Saved controller settings",
            extra={
                "event": "controller_config_saved",
                "path": str(path),
            },
        )
        return True

    def delete_controller_config(self, name):
        """Delete a controller config file from disk.

        Returns ``(bool, str)`` -- success flag and the normalized filename.
        """
        file_name = self.normalize_controller_config_name(name)
        if self.is_protected_controller_config_name(file_name):
            logger.warning(
                "Refusing to delete protected controller config",
                extra={
                    "event": "controller_config_delete_protected",
                    "file_name": str(file_name),
                },
            )
            return False, file_name

        path = self._persistence_dir / file_name
        if not path.exists() or not path.is_file():
            return False, file_name

        try:
            path.unlink()
        except OSError:
            return False, file_name

        return True, file_name
