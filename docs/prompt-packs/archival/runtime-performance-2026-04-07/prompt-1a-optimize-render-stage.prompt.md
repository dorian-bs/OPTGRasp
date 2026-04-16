---
type: prompt
status: active
updated: 2026-04-07
tags: [prompt, performance, render, optimization]
decision: 1a
---

# Prompt 1A — Optimize Render Stage for Optimization Mode

## Prompt Text

You are executing runtime performance optimization batch 1A.

Objective:
- Eliminate unnecessary pixel readback (`mjr_readPixels`) during optimization mode.
- Skip or defer frame capture when the rendered frame is never consumed.

Mandatory context:
- Read `prompt-packs/runtime-performance-2026-04-07/shared-context.md` first.
- Read `src/robot_grasp/ui/runtime/physics/thread.py` fully (especially `_should_capture_frame` and the render stage at lines 1005-1015).
- Read `src/robot_grasp/ui/runtime/physics/mixins/loop.py` (especially `capture_frame`).

Primary scope:
- `src/robot_grasp/ui/runtime/physics/thread.py` (MODIFY)
- `src/robot_grasp/ui/runtime/physics/mixins/loop.py` (MODIFY)

## Problem Analysis

The `render` stage consumes 10.4% of loop time (1.09 ms per iteration).  The cProfile
shows `mjr_readPixels` alone takes 0.95s cumulative and `mjr_render` takes 0.21s.

During optimization mode (`optimization_running=True`), the rendered pixels are never
displayed to the user.  The frame is captured primarily for potential recording or
debug purposes, but optimization candidates do not need visual output.

The `_should_capture_frame()` method in `thread.py` currently returns True whenever
rendering is enabled, regardless of whether anyone consumes the frame.

## Implementation Plan

### Step 1: Enhance `_should_capture_frame` gating

In `thread.py`, modify `_should_capture_frame()` to return `False` when:
- `state.optimization_running == True` AND
- No explicit recording flag is set (e.g., `state.optimization_record_frames != True`)

This skips both `mjr_render` and `mjr_readPixels` entirely.

### Step 2: Add frame capture override flag

Add a `optimization_capture_frames` boolean to SharedState defaults (default `False`).
This allows explicit opt-in to frame capture during optimization for debugging.

### Step 3: Verify telemetry is unaffected

The render stage timing in `stage_times["render"]` should now report ~0 ms when
optimization mode skips capture.  Verify that other stage timings are not affected.

## Validation

```bash
# Tests must pass
python -m pytest src/tests/ -q --tb=short

# Quick profiling to verify render is skipped
python run/architecture/profilers/profile_unified.py --suite quick --duration 5 --warmup 2 --skip-dearpygui

# Verify render share dropped from 10.4% to near 0%
```

Expected outcome: render stage drops from 10.4% to <1%, saving ~1 ms per loop iteration.

## Deliverables

1. Modified `_should_capture_frame()` with optimization-mode gating
2. `optimization_capture_frames` flag in SharedState defaults
3. Unchanged physics/sensing behaviour

## Checkpoint Summary Format

Report:
- Files modified with line counts.
- Before/after render stage share percentage.
- Test results: total passed, failed.
