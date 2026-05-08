# Prompt 4 — Floating Debug Window

> **Read first:** `shared-context.md` in this directory, then `CLAUDE.md`, then `docs/design/ui-subsystem.md`
> **Depends on:** Prompt 1, 2, 3

## Goal

Extract the debug panel from the Advanced collapsing header into a standalone
floating DPG window, toggled by a button in the Advanced section. The debug
panel is currently buried deep in the layout and requires scrolling past the
entire Advanced section to reach. A floating window makes it instantly accessible.

## Current Structure (in layout.py)

```
Advanced (collapsing_header)
    ... other content (run params, sensor sign, topology, camera viz) ...
    Debug (tree_node, tag="ui_debug_tree")
        "Live diagnostics are throttled..." (help text)
        Overview (tree_node, tag="ui_dbg_group_overview")
            10 text rows (ui_dbg_overview_row_00..09)
        Runtime (tree_node, tag="ui_dbg_group_runtime")
            24 text rows (ui_dbg_runtime_row_00..23)
        Force + Sensors (tree_node, tag="ui_dbg_group_force_sensors")
            24 text rows (ui_dbg_force_sensors_row_00..23)
        Control (tree_node, tag="ui_dbg_group_control")
            20 text rows (ui_dbg_control_row_00..19)
        Compatibility + Plugin (tree_node, tag="ui_dbg_group_compatibility")
            14 text rows (ui_dbg_compatibility_row_00..13)
        Joint Offsets (tree_node, tag="ui_dbg_group_offsets")
            24 text rows (ui_dbg_offsets_row_00..23)
```

## Target Structure

```
Advanced (collapsing_header)
    ... other content unchanged ...
    [Debug button] — "Show Debug" / "Hide Debug" toggle

ui_debug_window (dpg.window, no_collapse=True, show=False)
    "Live diagnostics are throttled..." (tooltip on window or as header)
    Overview (tree_node, tag="ui_dbg_group_overview")
        ... same 10 rows, same tags ...
    Runtime (tree_node, tag="ui_dbg_group_runtime")
        ... same 24 rows, same tags ...
    Force + Sensors (tree_node, tag="ui_dbg_group_force_sensors")
        ... same 24 rows, same tags ...
    Control (tree_node, tag="ui_dbg_group_control")
        ... same 20 rows, same tags ...
    Compatibility + Plugin (tree_node, tag="ui_dbg_group_compatibility")
        ... same 14 rows, same tags ...
    Joint Offsets (tree_node, tag="ui_dbg_group_offsets")
        ... same 24 rows, same tags ...
```

## Implementation Steps

### Step 1: Create the floating debug window in layout.py

In `_build_dashboard_window()`, **after** the main `ui_dashboard_window` is
closed (i.e. after all the plot code), add a new top-level DPG window:

```python
with dpg.window(
    label="Debug Panel",
    tag="ui_debug_window",
    width=420,
    height=600,
    pos=(10, 280),
    show=False,
    no_collapse=True,
    on_close=self._on_debug_window_close,
):
    with dpg.tooltip(parent="ui_debug_window"):
        dpg.add_text("Live diagnostics are throttled to reduce runtime overhead.", wrap=300)
    with dpg.tree_node(label="Overview", default_open=True, tag="ui_dbg_group_overview"):
        for idx in range(10):
            dpg.add_text("-", tag=f"ui_dbg_overview_row_{idx:02d}")
    with dpg.tree_node(label="Runtime", default_open=False, tag="ui_dbg_group_runtime"):
        for idx in range(24):
            dpg.add_text("-", tag=f"ui_dbg_runtime_row_{idx:02d}")
    with dpg.tree_node(label="Force + Sensors", default_open=False, tag="ui_dbg_group_force_sensors"):
        for idx in range(24):
            dpg.add_text("-", tag=f"ui_dbg_force_sensors_row_{idx:02d}")
    with dpg.tree_node(label="Control", default_open=False, tag="ui_dbg_group_control"):
        for idx in range(20):
            dpg.add_text("-", tag=f"ui_dbg_control_row_{idx:02d}")
    with dpg.tree_node(label="Compatibility + Plugin", default_open=False, tag="ui_dbg_group_compatibility"):
        for idx in range(14):
            dpg.add_text("-", tag=f"ui_dbg_compatibility_row_{idx:02d}")
    with dpg.tree_node(label="Joint Offsets", default_open=False, tag="ui_dbg_group_offsets"):
        for idx in range(24):
            dpg.add_text("-", tag=f"ui_dbg_offsets_row_{idx:02d}")
```

### Step 2: Remove the old debug tree_node from Advanced

Delete the entire `with dpg.tree_node(label="Debug", ..., tag="ui_debug_tree"):`
block from the Advanced collapsing header (lines ~1632-1655).

**Important:** The tag `ui_debug_tree` will no longer exist as a tree_node. If
any code references it, those references must be updated (see Step 4).

### Step 3: Add a toggle button in place of the old debug tree

Where the debug tree_node was in the Advanced section, add:

```python
dpg.add_button(
    label="Show Debug",
    callback=self._toggle_debug_window,
    width=compact_action_btn_w,
    tag="ui_btn_toggle_debug",
)
```

### Step 4: Add the toggle callback in controls.py

Add to `UIControlsMixin`:

```python
def _toggle_debug_window(self, sender=None, app_data=None, user_data=None):
    """Toggle visibility of the floating debug window."""
    visible = dpg.is_item_shown("ui_debug_window")
    if visible:
        dpg.hide_item("ui_debug_window")
        dpg.set_item_label("ui_btn_toggle_debug", "Show Debug")
    else:
        dpg.show_item("ui_debug_window")
        dpg.set_item_label("ui_btn_toggle_debug", "Hide Debug")

def _on_debug_window_close(self, sender=None, app_data=None, user_data=None):
    """Handle debug window close via X button."""
    dpg.set_item_label("ui_btn_toggle_debug", "Show Debug")
```

### Step 5: Update `_debug_panel_is_visible()` in plotting.py

The current implementation checks `ui_debug_tree`:

```python
@staticmethod
def _debug_panel_is_visible():
    probe_tag = "ui_debug_tree"
    if not dpg.does_item_exist(probe_tag):
        return False
    ...
```

Update to check the floating window:

```python
@staticmethod
def _debug_panel_is_visible():
    probe_tag = "ui_debug_window"
    if not dpg.does_item_exist(probe_tag):
        return False
    try:
        return bool(dpg.is_item_shown(probe_tag))
    except Exception:
        return False
```

This simplifies the logic — a floating window is either shown or hidden, no
need to check tree_node expansion state.

### Step 6: Verify `_update_debug_panel()` still works

The `_update_debug_panel()` method in `plotting.py` writes to
`ui_dbg_*_row_*` tags. Since those tags are preserved in the new window,
the method should work without changes. Verify by reading it.

### Step 7: Run tests

```bash
python -m pytest src/tests/test_shared_state_controller_io.py src/tests/test_dashboard_helpers.py src/tests/test_dashboard_mixin_characterization.py -q
```

Fix any failures before proceeding.

## What NOT to Change

- Widget widths, heights, or any sizing
- `layout_geometry.py`
- The `_update_debug_panel()` method (it writes to individual row tags, unchanged)
- The `_DEBUG_PANEL_GROUP_ROW_TAGS` mapping (tag names are preserved)
- Any other content in the Advanced section

## Verification Checklist

- [ ] `ui_debug_window` exists as a floating DPG window
- [ ] All 6 debug groups with their row tags are inside `ui_debug_window`
- [ ] Old `ui_debug_tree` block removed from Advanced section
- [ ] Toggle button `ui_btn_toggle_debug` exists in Advanced
- [ ] `_toggle_debug_window` and `_on_debug_window_close` callbacks work
- [ ] `_debug_panel_is_visible()` checks `ui_debug_window`
- [ ] Debug panel still receives live updates when visible
- [ ] Window X button syncs the toggle button label
- [ ] UI tests pass
