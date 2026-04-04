---
type: memory
memory-class: fixed
specialization: ui
status: active
updated: 2026-04-05
stability: consolidated
backing-evidence: .github/agents/ui.agent.md,docs/reference/60_code-map/module-intent-registry.json
tags: [memory, fixed, ui, shared-state]
---

# UI Fixed Memory

## Canonical Guidance

- Keep shared-state lock boundaries explicit and deterministic.
- Treat DearPyGui item tags and callback naming as API contracts unless a migration is explicit.
- Keep persistence schema compatibility explicit; do not hide schema drift behind silent normalization.
- UI should remain a consumer and coordinator around runtime data, not an alternate runtime authority.

## Update Triggers

- callback side-effect semantics change
- persistence payload schema changes
- shared-state field ownership changes

## Validation Backing

- `src/tests/test_shared_state_controller_io.py`
- `src/tests/test_dashboard_helpers.py`
- `src/tests/test_dashboard_mixin_characterization.py`

## Data And Storage Implications

- Dynamic UI surface rules belong here once stable; transient layout experiments and control-surface exploration belong in evolving memory.