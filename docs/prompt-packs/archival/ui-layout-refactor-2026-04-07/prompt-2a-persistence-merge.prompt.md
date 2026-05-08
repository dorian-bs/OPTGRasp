---
type: prompt
status: active
updated: 2026-04-07
tags: [prompt, ui, persistence, save-load]
decision: 2A
---

# Prompt 2A — Unified Session Persistence

## Prompt Text

You are executing UI layout refactor batch 2A.

Prerequisite: Prompts 1A-1C must be complete.

Objective:
- Merge the two separate save/load systems (Setup Recipe + Controller Profile)
  into a unified "Session" persistence model.
- Present a single save/load/delete interface to the user.

Mandatory context:
- Read `prompt-packs/ui-layout-refactor-2026-04-07/shared-context.md` first.
- Read `CLAUDE.md` and `docs/ui.md`.
- Read `src/robot_grasp/ui/dashboard/analysis/persistence.py` fully.
- Read `src/robot_grasp/ui/dashboard/helpers/persistence_payloads.py` fully.
- Read `src/robot_grasp/ui/dashboard/interaction/layout.py` (persistence sections).
- Read `src/robot_grasp/ui/dashboard/interaction/controls.py` (_sync_ui_from_state, reset methods).
- Read `src/robot_grasp/ui/runtime/shared/persistence.py`.
- Read `src/robot_grasp/ui/runtime/shared/state.py` (get_saved_configs, get_saved_setup_recipes).

Primary scope:
- `src/robot_grasp/ui/dashboard/analysis/persistence.py` (MAJOR MODIFY)
- `src/robot_grasp/ui/dashboard/helpers/persistence_payloads.py` (MODERATE MODIFY)
- `src/robot_grasp/ui/dashboard/interaction/layout.py` (MODERATE MODIFY — merge UI sections)
- `src/robot_grasp/ui/runtime/shared/state.py` (MINOR MODIFY — new unified get/set)
- `src/robot_grasp/ui/runtime/shared/persistence.py` (MINOR MODIFY)

## Problem Analysis

The dashboard has two independent persistence flows:

1. **Setup Recipes** (Simulation > Setup):
   - Saves: XML file, scenario, gravity, noise settings, sensor overrides, object material
   - Stored in: `data/control_profiles/.ui_setup_recipes.json`
   - Controlled by: `ui_setup_recipe_combo`, `ui_setup_recipe_name`
   - Buttons: Save, Load, Delete (all width=50)

2. **Controller Profiles** (Controller > Profile I/O):
   - Saves: PID gains, MPC params, controller type, control mode, sampling rate, input filter
   - Stored in: `data/control_profiles/<name>.json`
   - Controlled by: `ui_config_combo`, `ui_save_name`
   - Buttons: Save, Load, Delete (all width=50)

Users confuse these because they look identical and appear in different tabs.
Saving a "Setup Recipe" does NOT save controller gains — and vice versa. This
leads to lost tuning work when the user thinks they've saved everything.

## Implementation Plan

### Step 1: Define Unified Session Format

A "Session" bundles both recipe and controller profile into one JSON:

```python
{
    "version": 3,
    "type": "session",
    "name": "my_session",
    "controller": {
        # Existing controller profile payload
        "controller_type": "MPC",
        "pid_kp": 0.01, "pid_ki": 0.001, "pid_kd": 0.0001,
        "mpc_q": 100.0, "mpc_r": 0.01, ...
    },
    "environment": {
        # Existing setup recipe payload (v2 compact format)
        "xml_file": "pinch.xml",
        "scenario_id": "default",
        "gravity_scale": 1.0,
        "noise": { ... },
        "sensor_overrides": { ... },
        ...
    }
}
```

### Step 2: Add Backward Compatibility

When loading, detect the format:
- If `"type": "session"` → unified format, load both sections
- If `"version": 2` and no `"type"` → legacy setup recipe (v2), load env only
- If neither → legacy controller profile, load controller only

When saving, always use the unified format.

### Step 3: Merge UI Into Single Section

In the Simulate tab (or a new top-level section), create a single persistence panel:

```python
with dpg.collapsing_header(label="Session", default_open=True, tag="ui_session_section"):
    dpg.add_combo(
        session_items,
        default_value=current_session,
        label="Active Session",
        callback=self._load_session,
        width=self._W_FULL,
        tag="ui_session_combo",
    )
    dpg.add_input_text(
        default_value="",
        width=self._W_FULL,
        callback=self._set_var,
        user_data="session_name",
        tag="ui_session_name",
    )
    with dpg.group(horizontal=True):
        dpg.add_button(label="Save All", callback=self._save_session, width=self._W_ACTION)
        dpg.add_button(label="Load", callback=self._load_session, width=self._W_ACTION)
        dpg.add_button(label="Delete", callback=self._delete_session, width=self._W_ACTION)
    dpg.add_text(
        "Sessions save controller gains, environment setup, noise, and sensor config.",
        color=(160, 160, 160, 255), wrap=self._W_FULL,
    )
```

### Step 4: Keep Old Tags as Hidden Aliases

For backward compatibility, keep the old combo/input tags but hide them:
- `ui_setup_recipe_combo` → hidden, synced from `ui_session_combo`
- `ui_setup_recipe_name` → hidden, synced from `ui_session_name`
- `ui_config_combo` → hidden, synced from `ui_session_combo`
- `ui_save_name` → hidden, synced from `ui_session_name`

Or simpler: update all references to use the new tags and let the old tags die.
Check test files first for tag references.

### Step 5: Implement New Persistence Methods

In `persistence.py`:

```python
def _save_session(self, sender=None, app_data=None, user_data=None):
    """Save unified session: controller + environment."""
    name = dpg.get_value("ui_session_name")
    if not name:
        return
    controller_payload = self._build_controller_save_payload()
    env_payload = self._build_compact_setup_recipe_payload()
    session = {
        "version": 3,
        "type": "session",
        "name": name,
        "controller": controller_payload,
        "environment": env_payload,
    }
    self.state.save_session(name, session)
    self._refresh_session_combo()

def _load_session(self, sender=None, app_data=None, user_data=None):
    """Load unified session."""
    name = dpg.get_value("ui_session_combo")
    if not name:
        return
    session = self.state.load_session(name)
    if not session:
        return
    if session.get("type") == "session":
        self._apply_controller_payload(session["controller"])
        self._apply_setup_recipe_payload(session["environment"])
    elif "version" in session:
        self._apply_setup_recipe_payload(session)
    else:
        self._apply_controller_payload(session)
```

### Step 6: Remove Old Sections

Remove the old "Setup" collapsing header's save/load/delete group from the Simulate
tab and the "Profile I/O" collapsing header from the Tune tab.

Keep gravity, noise, and recipe-specific settings in their respective locations —
only the save/load UI merges.

### Step 7: Auto-Save on Exit

Keep `_save_setup_recipe_on_exit()` behavior but extend it to save a unified
session. The last-used session name is preserved for next launch.

## Validation

```bash
python -m pytest src/tests/test_dashboard_helpers.py src/tests/test_dashboard_mixin_characterization.py src/tests/test_shared_state_controller_io.py -q
```

Test:
- Save a session → loads back with correct controller + env values
- Load a legacy controller profile → applies controller gains only
- Load a legacy setup recipe → applies env config only
- Delete works
- Auto-save on exit works
- No tag resolution errors
