"""Dashboard interaction feature mixins.

Role in runtime architecture:
    Provide mixin classes for UI controls, layout, camera, and runtime loop in the dashboard.

Key collaborators:
    - `robot_grasp.ui.runtime.shared.SharedState`
    - `dearpygui` for widget rendering

Invariants and safety constraints:
    - DearPyGui item APIs must only be called from the UI thread, never from worker threads.
"""
