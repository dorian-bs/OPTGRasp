---
type: prompt
status: active
updated: 2026-04-07
tags: [prompt, refactor, hooks, deduplication]
decision: 1D
---

# Prompt 1D — Wire Hook Scripts to Shared `_hook_common.py`

## Prompt Text

You are executing LLM debt refactor batch 1D.

Objective:
- Wire all 3 hook scripts to use the existing shared
  `.github/hooks/scripts/_hook_common.py` module instead of their duplicated
  inline helper functions.
- Delete the duplicated functions from each script after wiring.

Mandatory context:
- Read `docs/reference/20_programs/llm-debt-manual-refactor-pack-2026-04-07/shared-context.md` first.
- Read `.github/hooks/scripts/_hook_common.py` fully.
- Read each hook script, focusing on their duplicated utility code.

Primary scope:
- `.github/hooks/scripts/post_tool_agentic_asset_integrity_gate.py` (MODIFY)
- `.github/hooks/scripts/post_tool_markdown_governance_gate.py` (MODIFY)
- `.github/hooks/scripts/post_tool_python_doc_gate.py` (MODIFY)
- `.github/hooks/scripts/_hook_common.py` (MODIFY if gaps found)

## Problem Analysis

`_hook_common.py` already exists and provides:
- `EDIT_TOOL_NAMES` constant
- `repo_root()` function
- `read_hook_payload()` function
- `extract_tool_name_candidates()` function
- `is_edit_event()` function
- `normalize_path_to_repo()` function
- `extract_files_from_payload()` function
- `run_with_fail_open()` context manager

**None of the three hook scripts import it.** Each defines its own copies of
these utilities (~100 lines per script), totaling ~300 lines of duplicated code.

## Implementation Plan

### For each hook script:

1. **Read the script** and map each locally defined function to its
   `_hook_common.py` equivalent.

2. **Add an import** at the top:
   ```python
   from _hook_common import (
       EDIT_TOOL_NAMES,
       repo_root,
       read_hook_payload,
       extract_tool_name_candidates,
       is_edit_event,
       normalize_path_to_repo,
       extract_files_from_payload,
       run_with_fail_open,
   )
   ```

3. **Delete all duplicated local definitions.** This is the `EDIT_TOOL_NAMES`
   constant, helper functions, and any identical `Path`/`json`/`re` import
   boilerplate that is only used by the removed helpers.

4. **Preserve hook-specific logic.** Each hook has its own domain-specific
   validation logic (e.g., asset integrity checks, markdown governance rules,
   Python doc conventions). Only remove the shared utility duplicates.

### Gap check

If any hook script has a utility function that is NOT yet in
`_hook_common.py`, add it to the shared module rather than leaving it
duplicated.

## Validation

```bash
# Verify all hooks can be imported
python -c "import importlib, sys; sys.path.insert(0, '.github/hooks/scripts'); importlib.import_module('post_tool_agentic_asset_integrity_gate')"
python -c "import importlib, sys; sys.path.insert(0, '.github/hooks/scripts'); importlib.import_module('post_tool_markdown_governance_gate')"
python -c "import importlib, sys; sys.path.insert(0, '.github/hooks/scripts'); importlib.import_module('post_tool_python_doc_gate')"
```

## Deliverables

1. `.github/hooks/scripts/post_tool_agentic_asset_integrity_gate.py` — imports shared utils
2. `.github/hooks/scripts/post_tool_markdown_governance_gate.py` — same
3. `.github/hooks/scripts/post_tool_python_doc_gate.py` — same
4. `.github/hooks/scripts/_hook_common.py` — any gap functions added

## Checkpoint Summary Format

Report:
- Per-script: functions removed, lines saved.
- Any hook-specific variations encountered and how resolved.
- Import verification results.
