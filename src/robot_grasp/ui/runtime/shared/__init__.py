"""Shared runtime state namespace."""

from . import defaults
from .camera import apply_camera_config_to_state
from .state import SharedState

__all__ = ["SharedState", "defaults", "apply_camera_config_to_state"]
