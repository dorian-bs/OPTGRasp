---
type: prompt
status: active
updated: 2026-04-07
tags: [prompt, infrastructure, safety-hook, ci]
decision: 1B
---

# Prompt 1B — Add PreToolUse Safety Hook + Fix CI Python Version

## Prompt Text

You are executing agentic optimization batch 1B.

Objective:
- Create a PreToolUse hook that blocks destructive operations before execution.
- Fix the CI workflow to use Python 3.13 (matching project requirement).
- Rename/clarify the hook config file scope.
- Update the hook pipeline contract test to cover PreToolUse.

Mandatory context:
- Read `prompt-packs/agentic-optimization-2026-04-07/shared-context.md` first.
- Read `.github/hooks/python-documentation-quality.json` fully.
- Read `.github/hooks/scripts/post_tool_gate.py` lines 1-20 (for pattern reference).
- Read `.github/workflows/sanity.yml` fully.
- Read `src/tests/test_hook_pipeline_contract.py` fully.

Primary scope:
- `.github/hooks/scripts/pre_tool_safety_gate.py` (CREATE)
- `.github/hooks/python-documentation-quality.json` (MODIFY)
- `.github/workflows/sanity.yml` (MODIFY)
- `src/tests/test_hook_pipeline_contract.py` (MODIFY)

## Problem Analysis

### No PreToolUse hook
The post-tool gate catches bad edits *after* they happen. There is no prevention
layer for destructive operations like `rm -rf`, `git push --force`, or
`git reset --hard`. A PreToolUse hook can intercept and block these before
execution.

### CI Python version mismatch
`.github/workflows/sanity.yml` uses `python-version: '3.11'` in two places
(lines 17 and 40), but the project requires Python 3.13 (documented in CLAUDE.md
and used in `.venv/`).

## Implementation Plan

### Step 1: Create `pre_tool_safety_gate.py`

Create `.github/hooks/scripts/pre_tool_safety_gate.py` (~70 lines):

```python
#!/usr/bin/env python3
"""PreToolUse safety gate: block destructive operations before execution.

Role in runtime architecture:
    Intercepts tool invocations before they execute to prevent destructive
    operations that could damage the repository or lose uncommitted work.
Key collaborators:
    - `.github/hooks/python-documentation-quality.json` (pipeline config)
    - `.github/hooks/scripts/post_tool_gate.py` (sibling post-tool gate)
Invariants and safety constraints:
    - Must fail-open on internal errors (exit 0) to avoid blocking development.
    - Must exit 2 with diagnostic message to block dangerous commands.
    - Must only inspect Bash tool invocations (other tools pass through).
"""

from __future__ import annotations

import json
import re
import sys

DESTRUCTIVE_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"\brm\s+(-[a-zA-Z]*r[a-zA-Z]*f|--force\b.*--recursive|-[a-zA-Z]*f[a-zA-Z]*r)"),
    re.compile(r"\brm\s+-rf\b"),
    re.compile(r"\bgit\s+push\s+.*(-f|--force)\b"),
    re.compile(r"\bgit\s+reset\s+--hard\b"),
    re.compile(r"\bgit\s+clean\s+(-[a-zA-Z]*f)"),
    re.compile(r"\bgit\s+checkout\s+--\s+\."),
    re.compile(r"\bgit\s+branch\s+-D\b"),
]

BASH_TOOL_NAMES: set[str] = {"bash", "terminal", "shell", "execute_command"}


def main() -> None:
    """Read hook payload from stdin and block destructive operations."""
    raw = sys.stdin.read()
    if not raw.strip():
        return

    payload = json.loads(raw)
    tool_name = payload.get("tool_name", "").lower()

    if tool_name not in BASH_TOOL_NAMES:
        return  # Only inspect shell commands

    command = payload.get("input", {}).get("command", "")
    if not command:
        command = payload.get("command", "")
    if not command:
        return

    for pattern in DESTRUCTIVE_PATTERNS:
        if pattern.search(command):
            print(
                f"BLOCKED: Destructive command detected: {command!r}\n"
                f"Pattern: {pattern.pattern}\n"
                "If this operation is intentional, discuss with the user first.",
                file=sys.stderr,
            )
            sys.exit(2)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        sys.exit(0)  # fail-open
```

### Step 2: Add PreToolUse to hook config

Modify `.github/hooks/python-documentation-quality.json` to add a PreToolUse entry:

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "type": "command",
        "command": "PAYLOAD=\"$(cat)\"; REPO_ROOT=\"$(git rev-parse --show-toplevel)\"; PY_BIN=\"$REPO_ROOT/.venv/bin/python\"; if [ ! -x \"$PY_BIN\" ]; then PY_BIN=\"python3\"; fi; printf '%s' \"$PAYLOAD\" | \"$PY_BIN\" \"$REPO_ROOT/.github/hooks/scripts/pre_tool_safety_gate.py\"",
        "timeout": 10
      }
    ],
    "PostToolUse": [
      ... (existing entry unchanged)
    ]
  }
}
```

Note: PreToolUse timeout is 10 seconds (much shorter than post-tool's 300)
because it only does pattern matching.

### Step 3: Fix CI Python version

In `.github/workflows/sanity.yml`, change both occurrences:
- Line 17: `python-version: '3.11'` → `python-version: '3.13'`
- Line 40: `python-version: '3.11'` → `python-version: '3.13'`

### Step 4: Update pipeline contract test

Add to `src/tests/test_hook_pipeline_contract.py`:

```python
def test_pre_tool_use_pipeline_contains_single_command(self) -> None:
    """Require one canonical PreToolUse command entry with bounded timeout."""
    data = json.loads(HOOK_CONFIG_PATH.read_text(encoding="utf-8"))
    pre_tool_use = data.get("hooks", {}).get("PreToolUse", [])
    self.assertEqual(len(pre_tool_use), 1)

    entry = pre_tool_use[0]
    self.assertEqual(entry.get("type"), "command")
    self.assertEqual(entry.get("timeout"), 10)
    self.assertIsInstance(entry.get("command"), str)

def test_pre_tool_pipeline_references_safety_gate_script(self) -> None:
    """Require PreToolUse pipeline command to invoke the safety gate script."""
    data = json.loads(HOOK_CONFIG_PATH.read_text(encoding="utf-8"))
    command = data["hooks"]["PreToolUse"][0]["command"]
    self.assertIn("pre_tool_safety_gate.py", command)

def test_pre_tool_gate_script_exists(self) -> None:
    """Ensure the pre-tool safety gate script referenced by pipeline exists."""
    gate_script = REPO_ROOT / ".github" / "hooks" / "scripts" / "pre_tool_safety_gate.py"
    self.assertTrue(gate_script.exists(), f"Missing hook script: {gate_script}")
```

Also update the class docstring to reference both hooks:
```python
"""Validate static wiring for the pre-tool and post-tool hook pipeline."""
```

And update the module docstring Key collaborators to include:
```
    - `.github/hooks/scripts/pre_tool_safety_gate.py`
```

## Validation

```bash
python -m pytest src/tests/test_hook_pipeline_contract.py -q
python -c "import json; d = json.load(open('.github/hooks/python-documentation-quality.json')); assert 'PreToolUse' in d['hooks']; print('PreToolUse hook configured')"
```

## Deliverables

1. `.github/hooks/scripts/pre_tool_safety_gate.py` — PreToolUse destructive-operation blocker
2. `.github/hooks/python-documentation-quality.json` — updated with PreToolUse entry
3. `.github/workflows/sanity.yml` — Python 3.13
4. `src/tests/test_hook_pipeline_contract.py` — 3 new PreToolUse tests

## Checkpoint Summary Format

Report:
- Files created/modified with line counts.
- Test results for hook pipeline contract.
- Confirm PreToolUse blocks at least `rm -rf` and `git push --force`.
- Confirm CI workflow uses Python 3.13.
