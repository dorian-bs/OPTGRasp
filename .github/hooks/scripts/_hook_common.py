"""Shared utilities for post-tool hook scripts.

Extracted from duplicated code across the three governance gate scripts.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

EDIT_TOOL_NAMES = {
    "Write",
    "Edit",
    "MultiEdit",
    "NotebookEdit",
    "create_file",
    "insert",
    "str_replace_editor",
    "write_file",
    "edit_file",
    "patch",
}


def repo_root() -> Path:
    """Return the repository root directory."""
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            capture_output=True,
            text=True,
            check=True,
        )
        return Path(result.stdout.strip())
    except (subprocess.CalledProcessError, FileNotFoundError):
        return Path(__file__).resolve().parents[3]


def read_hook_payload() -> dict:
    """Read the JSON hook payload from stdin."""
    raw = sys.stdin.read()
    if not raw.strip():
        return {}
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return {}


def extract_tool_name_candidates(payload: dict) -> list[str]:
    """Extract tool name candidates from the hook payload."""
    candidates = []
    tool_name = payload.get("tool_name") or payload.get("toolName") or ""
    if tool_name:
        candidates.append(str(tool_name))
    tool_input = payload.get("tool_input") or payload.get("input") or {}
    if isinstance(tool_input, dict):
        for key in ("command", "tool", "name"):
            val = tool_input.get(key)
            if val:
                candidates.append(str(val))
    return candidates


def is_edit_event(payload: dict) -> bool:
    """Return True if the payload represents a file-editing tool invocation."""
    candidates = extract_tool_name_candidates(payload)
    return any(c in EDIT_TOOL_NAMES for c in candidates)


def normalize_path_to_repo(raw_path: str, root: Path, extension: str = "") -> Path | None:
    """Normalize a path string to a repo-relative Path, optionally filtering by extension."""
    text = str(raw_path or "").strip()
    if not text:
        return None
    p = Path(text)
    if extension and p.suffix != extension:
        return None
    try:
        if p.is_absolute():
            p = p.relative_to(root)
    except ValueError:
        return None
    return p


def extract_files_from_payload(payload: dict, root: Path, extension: str = "") -> set[Path]:
    """Extract file paths from a hook payload, optionally filtering by extension."""
    paths: set[Path] = set()
    path_like_keys = {"file_path", "path", "filePath", "old_file_path", "new_file_path"}

    def walk(obj):
        if isinstance(obj, dict):
            for key, val in obj.items():
                if key in path_like_keys and isinstance(val, str):
                    normalized = normalize_path_to_repo(val, root, extension)
                    if normalized is not None:
                        paths.add(normalized)
                else:
                    walk(val)
        elif isinstance(obj, list):
            for item in obj:
                walk(item)

    walk(payload)

    # Also scan for paths in patch text / content
    for key in ("content", "new_string", "old_string"):
        val = payload.get("tool_input", {}).get(key, "")
        if isinstance(val, str):
            for match in re.finditer(r"[\w./\\-]+\.(?:py|md|yml|yaml|json)", val):
                normalized = normalize_path_to_repo(match.group(), root, extension)
                if normalized is not None:
                    paths.add(normalized)

    return paths


def run_with_fail_open(main_func):
    """Wrap a hook main function with fail-open error handling."""
    try:
        sys.exit(main_func())
    except BrokenPipeError:
        sys.exit(0)
    except Exception:
        # Fail open: do not block the LLM agent on hook errors
        sys.exit(0)
