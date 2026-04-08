# UI Minimal Refactor — Prompt Pack

> **Date:** 2026-04-08
> **Branch:** alphaVersion
> **Scope:** Conservative layout reorganization + tooltip migration + floating debug window

## 1. Motivation

The current dashboard has two usability issues and two quality-of-life gaps:

1. **Dual stacked tab bars** — Tabs 1-2 (Simulation, Plot) and tabs 3-4
   (Controller, Optimization) live in separate tab bars. Users must mentally
   combine two independent selections. Merging into one tab bar eliminates this.

2. **"Controller" label is misleading** — The tab contains manual tuning
   commands, not controller configuration in the optimization sense. Renaming to
   "Manual" clarifies its role.

3. **Inline help text clutters the layout** — 25+ muted-color text blocks take
   vertical space and are always visible. Converting to DPG tooltips (hover info)
   recovers space while keeping information accessible on demand.

4. **Debug panel buried in Advanced** — The 116-row debug panel is hidden deep
   inside the Advanced collapsing header. Extracting it to a floating window
   with a toggle button makes it instantly accessible without scrolling.

## 2. What This Pack Does

| # | Change | Value | Risk |
|---|--------|-------|------|
| 1 | Merge dual tab bars into single 4-tab bar | HIGH | LOW |
| 2 | Rename "Controller" tab to "Manual" | LOW | LOW |
| 3 | Flatten Optimization Execute section nesting | MEDIUM | LOW |
| 4 | Convert inline help text to DPG tooltips | MEDIUM | LOW |
| 5 | Extract debug panel to floating window | MEDIUM | LOW |
| 6 | Validation sweep | -- | -- |

## 3. What This Pack Does NOT Do

- No camera panel changes (stays 500px fixed)
- No responsive layout / geometry changes
- No widget restyling, width changes, or theme changes
- No persistence changes (Setup Recipe + Profile I/O stay separate)
- No Plot tab changes
- No Optimization Parameters section changes
- No new UI paradigms (no status bar, no toolbar, no collapsible camera)

## 4. Files Touched

| File | Scope |
|------|-------|
| `interaction/layout.py` | MODERATE — tab merge, tooltip conversion, debug extraction, opt nesting |
| `interaction/controls.py` | MINOR — debug toggle callback |
| `analysis/plotting.py` | MINOR — debug visibility check update |
| `docs/design/ui-subsystem.md` | MINOR — documentation update |
| Test files | Verify only |

## 5. Execution Order

```
Prompt 1 (serial)  — Merge tab bars + rename Controller to Manual
Prompt 2 (serial)  — Optimization Execute section nesting cleanup
Prompt 3 (serial)  — Convert inline help text to DPG tooltips
Prompt 4 (serial)  — Extract debug panel to floating window
Prompt 5 (serial)  — Validation sweep
```

All prompts are serial — each builds on the previous.

## 6. Success Criteria

1. Single `ui_main_tab_bar` with 4 tabs: Simulation, Plot, Manual, Optimization
2. Old tab bars `ui_sim_config_tab_bar` and `ui_controller_tab_bar` removed
3. Tab label reads "Manual" (not "Controller")
4. Optimization Execute section: Optimizer wrapper removed, Fitness/Run/Results promoted
5. All inline muted-color help text replaced with `dpg.tooltip()` on parent widget
6. Parameter Reference tree removed, content moved to per-slider tooltips
7. Debug panel lives in `ui_debug_window` (floating), toggled via button
8. All `ui_dbg_*` tags preserved and functional
9. All existing DPG widget tags preserved (only parents changed)
10. All existing tests pass
11. No geometry or sizing changes

## 7. Risk Assessment

| Risk | Mitigation |
|------|-----------|
| Stale references to old tab bar tags | Grep entire codebase; update or remove |
| Tooltip wrapping differs from inline text | Use `wrap=` on tooltip text to match original width |
| Debug panel update loop breaks | Preserve `_debug_panel_is_visible()` logic; update to check `ui_debug_window` |
| Fitness reference tooltips hard to discover | Ensure slider labels hint at hover (or add "?" icon) |

## 8. Prompts

| Prompt | File | Description |
|--------|------|-------------|
| `prompt-1-merge-tab-bars.prompt.md` | layout.py | Merge dual tab bars, rename Controller to Manual |
| `prompt-2-optimization-nesting.prompt.md` | layout.py | Flatten Execute section nesting |
| `prompt-3-tooltip-migration.prompt.md` | layout.py | Convert inline help text to hover tooltips |
| `prompt-4-floating-debug-window.prompt.md` | layout.py, controls.py, plotting.py | Extract debug to floating window |
| `prompt-5-validation.prompt.md` | all | Run tests, verify tags and callbacks |
