# Shared Context — UI Minimal Refactor

> **Every prompt in this pack must read this file first.**

## Mandatory Pre-reads

1. `CLAUDE.md` — project invariants, architecture, test commands
2. `docs/design/ui-subsystem.md` — UI subsystem architecture, DPG tag contract, callback pipeline

## Scope Constraints

This refactor is **conservative**. It reorganizes features within the existing
layout structure without changing responsive geometry, widget sizing, panel
dimensions, or visual styling. Two additive quality-of-life features are
included: tooltip migration and a floating debug window.

### What Changes

- Dual stacked tab bars merge into one 4-tab bar
- "Controller" tab renamed to "Manual"
- Minor nesting reduction in the Optimization Execute section
- Inline help text converted to DPG tooltips (hover info)
- Debug panel extracted from Advanced to a floating window with toggle
- Parameter Reference tree converted to per-slider tooltips

### What Does NOT Change

- Camera panel (stays 500px, same layout)
- Plot tab (stays as-is)
- Right panel plots (no changes)
- Persistence (Setup Recipe + Profile I/O stay separate)
- Widget widths, themes, responsive layout, layout_geometry.py
- Advanced section structure (minus debug panel extraction)
- Parameters section in Optimization tab (stays as-is)
- Callback pipeline (`_set_var` -> `_normalize_callback_value` -> lock)

## DPG Tag Contract

DearPyGui item tags are **API contracts**. Renaming a tag breaks persistence,
cross-mixin references, and test assertions.

**Rules:**
- Keep all existing tags. Only change their *parent* container when moving widgets.
- If a tag must be removed (e.g. the old tab bar), verify zero references remain
  in persistence schemas, tests, and other mixins.
- New containers may use new tags, but existing widget tags are immutable.
- Tooltips are new items — they get no tags (or new tags if needed).

## Tag Inventory — Containers Being Modified

| Current Tag | Current Role | Action |
|-------------|-------------|--------|
| `ui_sim_config_tab_bar` | Tab bar 1 (Simulation, Plot) | Replace with `ui_main_tab_bar` |
| `ui_controller_tab_bar` | Tab bar 2 (Controller, Optimization) | Remove (merge into `ui_main_tab_bar`) |
| `ui_sim_config_tab` | Simulation tab | Re-parent under `ui_main_tab_bar` |
| `ui_sim_plot_tab` | Plot tab | Re-parent under `ui_main_tab_bar` |
| `ui_controller_tab` | Controller tab | Label changed to "Manual", re-parent |
| `ui_optimization_tab` | Optimization tab | Re-parent under `ui_main_tab_bar` |
| `ui_debug_tree` | Debug tree_node in Advanced | Moved into floating `ui_debug_window` |
| `ui_opt_fitness_ref_tree` | Parameter Reference tree_node | Removed (content moved to tooltips) |

## Debug Panel Tags (preserved in floating window)

All `ui_dbg_*` tags must survive the extraction:
- `ui_dbg_group_overview`, `ui_dbg_overview_row_00`..`09`
- `ui_dbg_group_runtime`, `ui_dbg_runtime_row_00`..`23`
- `ui_dbg_group_force_sensors`, `ui_dbg_force_sensors_row_00`..`23`
- `ui_dbg_group_control`, `ui_dbg_control_row_00`..`19`
- `ui_dbg_group_compatibility`, `ui_dbg_compatibility_row_00`..`13`
- `ui_dbg_group_offsets`, `ui_dbg_offsets_row_00`..`23`

## File Ownership

| File | Mixin | Touched By |
|------|-------|-----------|
| `interaction/layout.py` | UILayoutMixin | Prompt 1, 2, 3, 4 |
| `interaction/controls.py` | UIControlsMixin | Prompt 4 (toggle callback) |
| `interaction/runtime.py` | UIRuntimeMixin | Not touched |
| `interaction/camera.py` | UICameraMixin | Not touched |
| `analysis/plotting.py` | UIPlottingMixin | Prompt 4 (visibility check update) |
| `analysis/persistence.py` | UIPersistenceMixin | Not touched |
| `analysis/optimization.py` | UIOptimizationMixin | Not touched |
| `helpers/layout_geometry.py` | N/A | Not touched |

## Test Commands

After any layout change, run:
```bash
python -m pytest src/tests/test_shared_state_controller_io.py src/tests/test_dashboard_helpers.py src/tests/test_dashboard_mixin_characterization.py -q
```

Then full suite:
```bash
python -m pytest src/tests -q
```

## Non-Negotiable Constraints

1. **No DPG from worker threads.** All `dpg.*` calls must be on the UI thread.
2. **Lock SharedState.** All cross-thread mutations require the lock.
3. **Preserve all existing DPG tags.** Move, don't rename.
4. **Deterministic callbacks.** Side-effects must be bounded.
5. **No print().** Use `log_event()` from `robot_grasp.config.runtime_logging`.
6. **No geometry changes.** Do not modify layout_geometry.py, panel widths, or responsive layout logic.
7. **Test-first verification.** Run UI tests after each prompt.
