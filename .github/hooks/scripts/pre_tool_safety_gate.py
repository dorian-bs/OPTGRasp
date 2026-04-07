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
