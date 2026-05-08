"""Runtime module for robot_grasp.ui.dashboard.helpers.layout_geometry.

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

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class ResponsiveLayoutMetrics:
    """Pure layout geometry values computed from viewport and panel sizes."""

    viewport_width: int
    viewport_height: int
    left_width: int
    panel_height: int
    image_size: int
    helper_wrap: int
    button_width: int
    plot_width: int
    plot_height: int

    @property
    def signature(self) -> tuple[int, ...]:
        """Stable tuple used to skip redundant DearPyGui reconfiguration calls."""
        return (
            int(self.viewport_width),
            int(self.viewport_height),
            int(self.left_width),
            int(self.panel_height),
            int(self.image_size),
            int(self.helper_wrap),
            int(self.button_width),
            int(self.plot_width),
            int(self.plot_height),
        )


def compute_responsive_layout_metrics(
    *,
    viewport_width: int,
    viewport_height: int,
    left_inner_width: int,
    camera_panel_width: int,
    right_panel_width: int,
    right_panel_height: int,
    image_cap: int,
    camera_pad: int = 0,
    button_gap: int = 4,
) -> ResponsiveLayoutMetrics:
    """Compute dashboard layout geometry without touching UI state."""
    vw = max(900, int(viewport_width))
    vh = max(640, int(viewport_height))

    left_ratio = 0.30 if vw < 1300 else 0.27
    left_w = int(np.clip(vw * left_ratio, 400, 460))

    panel_w = max(64, int(camera_panel_width or left_inner_width or left_w))
    image_available_w = max(240, panel_w - (2 * int(camera_pad)))
    image_s = int(np.clip(image_available_w, 240, max(int(image_cap), image_available_w)))

    panel_target_h = image_s + 115
    panel_h = int(np.clip(panel_target_h, 320, max(340, int(vh * 0.62))))
    helper_wrap = max(220, image_s)
    button_w = max(120, int((panel_w - (2 * int(camera_pad)) - int(button_gap)) / 2))

    right_w = max(620, int(right_panel_width))
    right_h = max(460, int(right_panel_height))
    plot_w = max(280, int(right_w / 2))
    plot_h = max(220, int(right_h / 2))

    return ResponsiveLayoutMetrics(
        viewport_width=vw,
        viewport_height=vh,
        left_width=left_w,
        panel_height=panel_h,
        image_size=image_s,
        helper_wrap=helper_wrap,
        button_width=button_w,
        plot_width=plot_w,
        plot_height=plot_h,
    )
