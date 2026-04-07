"""Protocol types for UI dashboard mixin interface contracts.

Role in runtime architecture:
    Defines ``UIManagerProtocol`` -- a ``typing.Protocol`` that captures the
    implicit ``self.*`` attribute contracts shared across the seven dashboard
    mixins composing ``UIManager``.  Any mixin method can declare
    ``self: UIManagerProtocol`` so that a type-checker can verify attribute
    access without relying on the concrete ``UIManager`` class.

Key collaborators:
    - ``robot_grasp.ui.dashboard.manager.UIManager`` (concrete implementation)
    - ``robot_grasp.ui.runtime.shared.state.SharedState`` (cross-thread state)

Invariants and safety constraints:
    - This module is purely additive and has zero runtime effect.
    - Protocol classes are not enforced at runtime -- they exist for
      documentation and static type-checking only.
"""

from __future__ import annotations

import threading
from typing import Any, Dict, List, Optional, Protocol, Tuple


class UIManagerProtocol(Protocol):
    """Attribute contract shared by all UIManager dashboard mixins.

    Every attribute listed below is set in ``UIManager.__init__`` and read
    (or written) by one or more mixin classes.  Declaring
    ``self: UIManagerProtocol`` on a mixin method lets a type-checker verify
    that the method only touches attributes that actually exist on the
    composite class.

    Categories
    ----------
    SharedState reference
        ``state`` -- the cross-thread ``SharedState`` instance with a
        ``lock`` attribute (``threading.Lock``).

    XML / asset context
        ``available_xmls`` -- list of user-selectable XML asset paths.

    DearPyGui tag strings
        String constants used as DearPyGui item identifiers.  These are API
        contracts -- renaming requires explicit migration.

    Dynamic series / control tag registries
        Mutable dicts mapping channel names or keys to DearPyGui series or
        checkbox tags, created lazily as sensor channels appear.

    Plot / visualization state
        Bookkeeping for plot refresh cadence, curve visibility, previous-run
        overlay, and responsive layout.

    Camera interaction state
        Transient state for mouse-orbit camera controls.

    Sensor configuration UI state
        Per-sensor-row tag registries and combo-box tags.

    Optimization UI state
        Current optimization run parameters, saved result selection,
        checkbox tag registries, and the background worker thread reference.

    Controller startup snapshot
        Captured once during ``__init__`` and used by ``_reset_controller``.
    """

    # ------------------------------------------------------------------
    # SharedState reference
    # ------------------------------------------------------------------
    state: Any  # SharedState with .lock: threading.Lock

    # ------------------------------------------------------------------
    # XML / asset context
    # ------------------------------------------------------------------
    available_xmls: List[str]

    # ------------------------------------------------------------------
    # DearPyGui tag constants (string item identifiers)
    # ------------------------------------------------------------------
    tex_tag: str
    camera_image_tag: str
    camera_panel_tag: str
    camera_handlers_tag: str
    dashboard_window_tag: str
    left_panel_tag: str
    right_panel_tag: str
    torque_selector_group_tag: str
    xml_control_group_tag: str
    sensor_control_group_tag: str
    sensor_empty_text_tag: str
    pin_previous_run_button_tag: str

    # ------------------------------------------------------------------
    # Plot slot tags
    # ------------------------------------------------------------------
    plot_slot_container_tags: List[str]
    plot_slot_selector_tags: Dict[str, str]

    # ------------------------------------------------------------------
    # Camera interaction state
    # ------------------------------------------------------------------
    _camera_drag_active: bool
    _camera_last_mouse_pos: Optional[Tuple[float, float]]
    camera_panel_height_regular: int
    camera_image_size_regular: int

    # ------------------------------------------------------------------
    # Dynamic series tag registries (channel -> DearPyGui tag)
    # ------------------------------------------------------------------
    dynamic_torque_tags: Dict[str, str]
    dynamic_torque_checks: Dict[str, str]
    dynamic_adc_tags: Dict[str, str]
    dynamic_adc_noisy_tags: Dict[str, str]
    dynamic_opt_numeric_tags: Dict[str, str]
    dynamic_opt_categorical_tags: Dict[Tuple[str, str], str]
    dynamic_opt_star_tags: Dict[int, str]
    dynamic_opt_evolution_curve_checks: Dict[str, str]
    dynamic_opt_star_curve_checks: Dict[str, str]
    dynamic_adc_curve_checks: Dict[str, str]
    dynamic_torque_curve_checks: Dict[str, str]

    # ------------------------------------------------------------------
    # Plot / visualization bookkeeping
    # ------------------------------------------------------------------
    plot_curve_labels: Dict[str, str]
    torque_channel_visibility: Dict[str, bool]
    _responsive_layout_sig: Optional[Any]
    _last_plotted_t: Optional[float]
    _plot_last_refresh_wall_s: float
    _plot_last_sample_seq: int
    _debug_panel_text_cache: Dict[str, str]
    _debug_panel_last_refresh_wall_s: float
    _debug_panel_last_refresh_hz: float

    # ------------------------------------------------------------------
    # XML secondary control tags
    # ------------------------------------------------------------------
    xml_secondary_control_tags: Dict[str, str]
    _position_target_bounds: Tuple[float, float]

    # ------------------------------------------------------------------
    # Sensor configuration UI tags
    # ------------------------------------------------------------------
    sensor_row_tags: Dict[str, str]
    sensor_model_combo_tags: Dict[str, str]
    sensor_tip_profile_combo_tags: Dict[str, str]
    sensor_tip_body_combo_tags: Dict[str, str]
    sensor_tip_young_tags: Dict[str, str]
    sensor_tip_damping_tags: Dict[str, str]
    sensor_tip_poisson_tags: Dict[str, str]

    # ------------------------------------------------------------------
    # Previous-run overlay state
    # ------------------------------------------------------------------
    previous_run_snapshot: Optional[Dict[str, Any]]
    show_previous_run_overlay: bool
    pin_previous_run_mode: bool

    # ------------------------------------------------------------------
    # Optimization UI state
    # ------------------------------------------------------------------
    optimization_sensor_groups_text: str
    optimization_link_selected_tips: bool
    optimization_sensor_families_text: str
    optimization_scenarios_text: str
    optimization_sensor_group_checkbox_tags: Dict[str, str]
    optimization_sensor_family_checkbox_tags: Dict[str, str]
    optimization_scenario_checkbox_tags: Dict[str, str]
    optimization_material_preset_checkbox_tags: Dict[str, str]
    optimization_object_material_preset_checkbox_tags: Dict[str, str]
    optimization_controller_type_checkbox_tags: Dict[str, str]
    optimization_controller_gene_checkbox_tags: Dict[str, str]
    optimization_controller_gene_run_checkbox_tags: Dict[str, str]
    optimization_current_run_params: Dict[str, Any]
    optimization_selected_saved_result: str
    optimization_selected_best_candidate: str
    optimization_best_candidate_map: Dict[str, Any]
    optimization_worker_thread: Optional[Any]

    # ------------------------------------------------------------------
    # Controller startup snapshot
    # ------------------------------------------------------------------
    _startup_controller_profile: str
    _startup_controller_snapshot: Dict[str, Any]
