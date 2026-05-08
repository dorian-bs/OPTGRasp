---
type: prompt
status: active
updated: 2026-04-07
tags: [prompt, ui, validation, polish]
decision: 3A
---

# Prompt 3A — Validation Sweep + Visual Polish

## Prompt Text

You are executing UI layout refactor batch 3A — the final validation pass.

Prerequisite: ALL prompts 1A-2C must be complete.

Objective:
- Run full test suite and fix any failures introduced by the refactor.
- Verify all DPG tags resolve and all callbacks work correctly.
- Apply final visual polish for consistency.
- Update `docs/ui.md` to reflect the new layout.

Mandatory context:
- Read `prompt-packs/ui-layout-refactor-2026-04-07/shared-context.md` first.
- Read `CLAUDE.md` and `docs/ui.md`.
- Read ALL modified files from prompts 1A through 2C.

Primary scope:
- Test files (`src/tests/test_dashboard_*.py`)
- `docs/ui.md` (MODIFY)
- Any files with test failures

## Validation Checklist

### Phase 1: Test Suite

Run the full test suite:
```bash
python -m pytest src/tests -q
```

Expected: All tests pass except the 4 known failures in `test_optimization_fitness_components.py`.

If tests fail:
1. Read the failing test file
2. Identify if the failure is due to tag renames, missing widgets, or changed callbacks
3. Fix the root cause (prefer updating test expectations over reverting layout changes)
4. Re-run until green

### Phase 2: Tag Audit

Verify every tag in the shared-context.md inventory resolves:

```python
# Generate a quick audit script
import dearpygui.dearpygui as dpg

TAGS = [
    "ui_dashboard_window", "ui_left_panel", "ui_right_panel", ...
    # (all tags from shared-context.md)
]

for tag in TAGS:
    try:
        info = dpg.get_item_info(tag)
        assert info is not None, f"Tag {tag} returned None"
    except Exception as e:
        print(f"FAIL: {tag} — {e}")
```

### Phase 3: Callback Audit

Verify critical callbacks still work:
1. `_set_var` → changes SharedState field
2. `_toggle_mode` → pauses/resumes simulation
3. `_trigger_reset` → resets environment
4. `_start_optimization` / `_stop_optimization` → optimization lifecycle
5. `_save_session` / `_load_session` → unified persistence
6. `_toggle_camera_panel` → shows/hides camera
7. `_toggle_debug_window` → shows/hides debug inspector
8. `_set_plot_slot_assignment` → changes plot slots

### Phase 4: Visual Consistency

Check for:
- All sliders use `_W_FULL` width
- All paired inputs use `_W_HALF` width
- All action buttons use `_W_ACTION` width
- No orphaned separators (separator with nothing after it)
- No double separators
- Consistent text colors:
  - Section labels: `(180, 180, 180, 255)`
  - Status text: context-dependent (green/amber/blue)
  - Warning text: `(180, 140, 140, 255)`
- All collapsing headers use consistent capitalization (Title Case)
- Tab labels: "Simulate", "Tune", "Optimize" (Title Case, single word each)

### Phase 5: Nesting Depth Audit

Verify maximum nesting depth is ≤ 3 levels everywhere.
Write a recursive DPG tree walker:

```python
def max_depth(tag, current=0):
    children = dpg.get_item_children(tag, 1)  # slot 1 = regular children
    if not children:
        return current
    return max(max_depth(child, current + 1) for child in children)

assert max_depth("ui_dashboard_window") <= 10  # account for DPG internal nesting
# Logical nesting from tab content should be ≤ 3
```

### Phase 6: Update docs/ui.md

Update the Dashboard Manager mixin table:
- Replace "Controls" description with new tab structure
- Add status bar, debug window, plot toolbar to the description
- Update the callback pipeline if the unified persistence changes the flow
- Note the new 3-tab layout in the architecture section

Update the mixin table:
```markdown
| Mixin | Module | Responsibility |
|-------|--------|---------------|
| Layout | `interaction/layout.py` | 3-tab layout: Simulate, Tune, Optimize |
| Controls | `interaction/controls.py` | Callbacks, visibility sync, camera toggle |
| Runtime | `interaction/runtime.py` | Render loop, status bar, sample drain |
| Camera | `interaction/camera.py` | Camera interaction |
| Plotting | `analysis/plotting.py` | Plot toolbar, curve visibility, debug window |
| Persistence | `analysis/persistence.py` | Unified session persistence |
| Optimization | `analysis/optimization.py` | 3-phase optimization workflow |
```

### Phase 7: Performance Spot Check

Verify the refactor didn't introduce performance regressions:
- Status bar update shouldn't add measurable overhead to the render loop
- Debug window should only update when visible
- Tooltip rendering is lazy (only when hovered)
- Plot toolbar doesn't recalculate on every frame

## Output

Produce a completion report:
```
UI Layout Refactor — Completion Report
--------------------------------------
Tests: X passed, Y failed (expected failures: 4)
Tags resolved: N / N total
Nesting depth: max M levels (target ≤ 3)
Files modified: [list]
New features: [status bar, collapsible camera, plot toolbar, debug window, unified sessions, tooltips]
Known issues: [any remaining]
```
