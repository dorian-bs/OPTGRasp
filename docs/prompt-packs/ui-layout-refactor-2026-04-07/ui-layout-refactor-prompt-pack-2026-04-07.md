---
type: program-pack
status: active
created: 2026-04-07
updated: 2026-04-07
tags: [refactor, ui, layout, dashboard, ux, dearpygui]
scope: ui-dashboard-layout
---

# UI Layout Refactor — Prompt Pack 2026-04-07

## Goal

Redesign the OPT Control Tuning Dashboard from an organic-growth control panel into
a professional, coherent, task-oriented interface. Eliminate redundancy, reduce nesting
depth, surface key actions, and impose consistent visual rhythm.

**Product intent**: Transform a 420px left sidebar crammed with 4 tabs, 20+
collapsing headers, and 116 deeply-nested tree nodes into a clean, 3-tab
task-oriented layout where the 5 most-used actions are always one click away and
advanced tuning is discoverable but out of the way.

## Full Audit Report

### 1. Current State Inventory

| Metric | Count |
|--------|-------|
| Total DPG widgets | ~260 |
| Buttons | 24 |
| Sliders (float + int) | ~55 |
| Combos | ~30 |
| Checkboxes | ~40 |
| Input fields | ~50 |
| Collapsing headers | 12 |
| Tree nodes | 45+ |
| Tab bars | 2 (nested) |
| Tabs | 4 (Simulation, Plot, Controller, Optimization) |
| Maximum nesting depth | 7 levels (tab_bar > tab > collapsing_header > tree_node > tree_node > group > widget) |

### 2. Architecture (What Works)

- **Responsive layout** with `compute_responsive_layout_metrics()` — properly dynamic.
- **Plot slot system** — excellent pattern: 4 configurable slots with 8 plot types. Keep as-is.
- **State callback pipeline** — clean unidirectional flow through `_set_var` and `_apply_var_side_effects`. Well-designed.
- **Dynamic widget lifecycle** — sensor rows and XML control rows created/destroyed properly. Good DPG practice.
- **Tag contract discipline** — tags treated as API contracts with persistence. Correct.
- **Visibility switching** — `_sync_controller_ui_visibility()` and `_sync_optimization_section_visibility()` properly hide/show context-relevant groups.
- **Dark theme** — cohesive dark mode with proper DPG theming. Solid.

### 3. Critical UX Issues

#### 3.1 — Information Architecture Failure: Nested Tab Bars

**Problem**: Two tab bars are stacked vertically in the same scroll region:
```
[Simulation | Plot]            ← tab_bar_1
  ... Simulation content ...
[Controller | Optimization]    ← tab_bar_2
  ... Controller content ...
```

This breaks the standard tab metaphor. Users expect a single tab bar = one panel context.
Stacked tab bars create confusion about what content belongs where. A user looking for
"sensor noise" in the Simulation tab would never think to check the "Controller" tab
for related input filter settings.

**Severity**: HIGH — violates platform conventions.

#### 3.2 — Excessive Nesting Depth

**Problem**: Many workflows require expanding 3-4 levels of tree nodes to reach controls.
Example path to set MPC L_d precisely:
```
Controller tab > MPC Params header > find L_d slider > scroll down > L_d exact input
```
Example path to configure CMA-ES covariance learning rate:
```
Optimization tab > Execute header > Optimizer tree > Covariance-ES Params tree > Cov LR slider
```
7-level nesting is never appropriate in a 420px-wide panel.

**Severity**: HIGH — controls are undiscoverable.

#### 3.3 — Scattered Reset Buttons (Redundancy)

**Problem**: There are 8+ "Reset" buttons spread across different sections:
- Reset Gravity (Setup)
- Reset Sensor Noise (Setup)
- Reset Object Noise (Setup)
- Reset (Controller Configuration)
- Reset (Manual Commands)
- Reset (PID Gains)
- Reset (MPC Params)
- Reset Speed (Optimization)
- Reset to Defaults (Optimization)

Most use the generic label "Reset" with no secondary label or icon, making them
undifferentiated. A user who instinctively hits "Reset" in PID Gains may expect
it to also reset manual commands — or vice versa. The confusion cost outweighs
the per-section granularity.

**Severity**: MEDIUM — friction and confusion.

#### 3.4 — Dual Save/Load Patterns Without Context

**Problem**: There are TWO independent save/load/delete patterns:
1. **Setup Recipe** (Simulation > Setup): saves env config, noise, gravity, sensors
2. **Profile I/O** (Controller tab): saves controller gains only

Both use identical `[Save] [Load] [Delete]` button groups with a combo+text input above.
There's no visual indication that they save/load different things. Users will confuse them.

**Severity**: HIGH — data loss risk from wrong save target.

#### 3.5 — Optimization Tab Bloat

**Problem**: The Optimization tab is a 650+ widget mega-panel containing:
- Algorithm configuration (GA, CMA-ES params)
- Fitness weight tuning (7 sliders + reference text)
- Run controls (Start/Stop/Speed/Fidelity)
- Result management (Apply/Import/Save)
- Parameter search space definitions (Sensor/Controller/Material/Scenario)
- Advanced settings (Coevolution toggles, strict mode)
- Parameter reference documentation

This is 3 logically distinct workflows (Configure → Run → Analyze) jammed into one
scrollable region. The cognitive load is severe.

**Severity**: HIGH — the most complex feature has the worst organization.

#### 3.6 — Misplaced Controls

Several controls are in unintuitive locations:

| Control | Current Location | Expected Location |
|---------|-----------------|-------------------|
| Sensor Sign Mode | Advanced (bottom) | Sensors section |
| Topology Model (prox/dist/bal/cross) | Advanced (bottom) | Controller or its own section |
| Camera settings | Advanced (bottom) | Near camera preview |
| Debug panel (116 rows) | Advanced (bottom) | Should be a separate floating panel or tab |
| Plot settings | Separate "Plot" tab | Should be accessible near the plots |
| Smooth Evo Plot / Star History | Optimization > Run > Settings tree | Should be in Plot tab or near plots |

**Severity**: MEDIUM — discoverability loss.

#### 3.7 — Camera Panel Takes Too Much Space

**Problem**: The camera panel is fixed at ~500px height with a 400x400 image. That's
over half the left panel's 900px viewport. The control scroll area gets only ~400px
of usable height — clearly insufficient for 4 tabs of content.

**Severity**: MEDIUM — screen real estate misallocation.

#### 3.8 — Inconsistent Widget Sizing

**Problem**: Multiple hardcoded widths compete:
- `compact_slider_w=220`
- `compact_combo_w=220`
- `compact_action_btn_w=170`
- `icon_btn_w=50`
- Buttons at `width=190`, `width=195`, `width=198`, `width=120`, `width=100`, `width=80`
- Input widths at `150`, `200`, `260`, `350`

No grid discipline. Widgets within the same section have different widths.

**Severity**: LOW — visual polish issue.

#### 3.9 — Help Text Overload

**Problem**: The layout includes 25+ inline help text blocks (`dpg.add_text` with
muted colors). These are helpful for first-time users but create permanent visual
noise. Static documentation should be available on hover (tooltips) rather than
consuming vertical space.

**Severity**: LOW — visual noise.

#### 3.10 — Status Text in Wrong Place

**Problem**: Optimization status (`ui_opt_status`, `ui_opt_generation`, `ui_opt_best`)
is buried inside the Optimization tab's "Run" tree node. When an optimization is
running, the user wants to see this at a glance without navigating to the right tab.

**Severity**: MEDIUM — critical feedback hidden.

### 4. Proposed Redesign

#### 4.1 — New Tab Architecture (Single Tab Bar)

Replace the two stacked tab bars with a single 3-tab system:

```
[Simulate | Tune | Optimize]
```

| New Tab | Content (Merged From) |
|---------|----------------------|
| **Simulate** | Environment (XML, Scenario, Material), Setup Recipes, Sensors, Noise, Camera config |
| **Tune** | Manual Commands, Controller Config, PID/MPC Gains, Profile I/O, Input Filter, Topology |
| **Optimize** | Algorithm, Fitness, Run, Results, Search Space Params |

**Key change**: Plot settings become an inline popover/toolbar above the plot area
(right panel), not a separate tab. Debug becomes a collapsible footer or optional overlay.

#### 4.2 — Flatten Nesting to Max 3 Levels

Target: `tab > section > widget` (3 levels max). Eliminate all `tree_node`-within-`tree_node` patterns.

| Before | After |
|--------|-------|
| `Optimization > Execute > Optimizer > CMA-ES Params > Cov LR` | `Optimize > CMA-ES > Cov LR` |
| `Simulation > Setup > Sensor Noise Components > White > Scale` | `Simulate > Noise > White Noise Scale` |
| `Controller > Configuration > Controller Input Filter > Alpha` | `Tune > Input Filter > Alpha` |

Technique: Use `collapsing_header` as the primary grouping mechanism (always 1 level).
Inside headers, use flat horizontal groups, not tree nodes. Reserve `tree_node` for
genuinely optional advanced content.

#### 4.3 — Unified Persistence Panel

Merge the two save/load systems into one section at the top of the Simulate tab:

```
[Session Management]
  combo "Active Profile"      ← merged: controller + recipe
  input_text "Save As"
  [Save All] [Load] [Delete]  ← saves/loads BOTH controller and env setup
```

Mark the combo items with type indicators: `"pid_default (controller)"`,
`"noisy_setup (recipe)"`, or better — introduce a unified "Session" concept that
bundles both.

#### 4.4 — Optimization: 3-Phase Collapsible Flow

Restructure the Optimization tab as a vertical workflow:

```
[1. Search Space]     ← collapsing_header, default_open=True
  Sensor families, Controller type/ranges, Material mode/ranges, Scenarios

[2. Algorithm]        ← collapsing_header
  Algorithm selection, GA/CMA params, Fitness weights

[3. Run & Results]    ← collapsing_header, default_open=True
  Start/Stop, Speed, Fidelity, Status, Best Candidates, Import/Export
```

Move "Additional Settings" (coevolution toggles) into the Search Space section.
Move Fitness Tuning into Algorithm section.

#### 4.5 — Floating Status Bar

Add a persistent 1-line status bar at the bottom of the left panel (outside scroll):

```
[status icon] Optimization: Gen 12/50 | Best: -0.0234 | Speed: 2.0x
```

Or when idle:
```
[status icon] Ready | Force: 0.50N | Controller: MPC | Sensor: P1
```

This replaces the buried `ui_opt_status`/`ui_opt_generation`/`ui_opt_best` texts.

#### 4.6 — Collapsible Camera

Make the camera panel collapsible with a toggle button, defaulting to a smaller
height (300px) and offering a "maximized" mode. Use the freed space for controls.

#### 4.7 — Plot Toolbar

Move plot settings (time window, Y scaling, overlays, curve visibility) to a compact
toolbar rendered at the top of the right panel, inline with the plots. This eliminates
the "Plot" tab entirely.

#### 4.8 — Widget Width Standardization

Define 3 width tiers:
- `w_full = panel_w - 2*pad` (for sliders, combos that benefit from full width)
- `w_half = (w_full - gap) / 2` (for paired min/max inputs)
- `w_action = 80` (for action buttons: Save, Load, Delete, Reset)

All widgets within a section use the same tier. No more per-widget hardcoded widths.

#### 4.9 — Tooltip Migration

Replace all static help text blocks with DPG tooltips (`with dpg.tooltip(parent=tag)`).
Keep only section-header-level descriptions as inline text.

#### 4.10 — Debug Panel Extraction

Move the 116-row debug panel to a dedicated modal/floating window toggled by a
"Debug" button in the status bar or a keyboard shortcut. This removes massive DOM
weight from the main layout.

### 5. Risk Assessment

| Change | Risk | Mitigation |
|--------|------|-----------|
| Tab restructure | Tag renames break persistence | Keep all existing tags; only change parent containers |
| Merged persistence | Profile format change | Add migration layer in `parse_setup_recipe_pieces()` |
| Flattened nesting | Different scroll behavior | Test with all XML maps + scenarios |
| Plot toolbar | Right panel layout change | Responsive layout metrics already handle dynamic sizing |
| Debug extraction | DPG modal API | Use `dpg.window()` with modal flag |
| Status bar | New always-visible widget | Fixed-height child_window at bottom of left panel |

### 6. Files Touched

| File | Change Type | Scope |
|------|------------|-------|
| `layout.py` (1763 lines) | MAJOR REWRITE | All widget creation |
| `controls.py` (1803 lines) | MODERATE | Callback routing, visibility sync |
| `optimization.py` (4593 lines) | MODERATE | Section reorg, status bar sync |
| `plotting.py` (1696 lines) | MODERATE | Plot toolbar migration |
| `persistence.py` (539 lines) | MODERATE | Unified session persistence |
| `manager.py` (149 lines) | MINOR | New tag definitions |
| `layout_geometry.py` (94 lines) | MINOR | Camera collapse, status bar, plot toolbar metrics |
| `runtime.py` (916 lines) | MINOR | Status bar update in render loop |
| `constants.py` (748 lines) | MINOR | New defaults for toolbar, status bar |
| `defaults.py` | MINOR | New default exports |

## Execution Order

**Prompts 1A-1C are serial (layout foundation must exist before controls and optimization
can be restructured). Prompts 2A-2C are parallel. Prompt 3A runs last.**

```
1A (tab restructure + camera + status bar)
  |
  +-- 1B (flatten nesting + widget sizing)
        |
        +-- 1C (plot toolbar migration)
              |
              +-- 2A (persistence merge)  --+
              |                              |
              +-- 2B (optimization reorg)   +-- 3A (polish + validation)
              |                              |
              +-- 2C (tooltips + debug)    --+
```

| Order | Prompt | Parallel | Title | Key Deliverable |
|-------|--------|----------|-------|-----------------|
| 1 | [1A](prompt-1a-tab-restructure-and-foundation.prompt.md) | Serial | Tab Restructure + Camera + Status Bar | Single tab bar, collapsible camera, status bar |
| 2 | [1B](prompt-1b-flatten-nesting-and-sizing.prompt.md) | Serial (after 1A) | Flatten Nesting + Widget Standardization | Max 3-level depth, 3 width tiers |
| 3 | [1C](prompt-1c-plot-toolbar-migration.prompt.md) | Serial (after 1B) | Plot Toolbar Migration | Plot tab eliminated, toolbar in right panel |
| 4 | [2A](prompt-2a-persistence-merge.prompt.md) | **Group 2** (after 1C) | Unified Session Persistence | Single save/load for all config |
| 4 | [2B](prompt-2b-optimization-reorg.prompt.md) | **Group 2** (after 1C) | Optimization 3-Phase Layout | Search Space → Algorithm → Run/Results |
| 4 | [2C](prompt-2c-tooltips-and-debug-extraction.prompt.md) | **Group 2** (after 1C) | Tooltips + Debug Panel Extraction | Help text → tooltips, debug → modal |
| 5 | [3A](prompt-3a-validation-and-polish.prompt.md) | Serial (after all) | Validation Sweep + Visual Polish | Full test pass, consistency checks |

### Optimal Agent Execution Plan

```
Phase 1 — Serial foundation (3 prompts, sequential):
  Agent A: prompt-1a → prompt-1b → prompt-1c (each depends on previous)

Phase 2 — Parallel content reorganization (3 agents simultaneously):
  Agent B: prompt-2a (persistence merge)
  Agent C: prompt-2b (optimization reorg)
  Agent D: prompt-2c (tooltips + debug)

Phase 3 — Validation (1 agent):
  Agent E: prompt-3a (full test suite + visual audit)
```

## Shared Context

See [shared-context.md](shared-context.md) for tag contract rules, invariants, and
file-reading instructions common to all prompts.

## Success Criteria

1. Single tab bar with 3 tabs (Simulate, Tune, Optimize)
2. Maximum nesting depth ≤ 3 levels everywhere
3. All existing DPG tags preserved (no persistence breakage)
4. Optimization status visible at all times (status bar)
5. Plot settings accessible near plots (toolbar)
6. Debug panel in separate floating window
7. No inline help text blocks — all converted to tooltips
8. All 430+ tests pass (except known 4 failures)
9. Camera panel collapsible
10. Unified save/load for controller + recipe
