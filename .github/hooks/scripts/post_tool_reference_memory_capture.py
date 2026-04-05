#!/usr/bin/env python3
"""Post-tool active-memory capture hook for OPT.

Role in runtime architecture:
    Delegates edit-like post-tool events into the reference-memory pipeline so
    active-memory ledgers and queues stay synchronized with hook-visible work.
Key collaborators:
    - `run/architecture/reference_memory_pipeline.py` owns capture logic and
      generated active-memory projections.
    - `.github/hooks/python-documentation-quality.json` wires this hook into
      the post-tool chain after structural quality gates pass.
Invariants and safety constraints:
    - This hook is observational and must fail open.
    - It must not block edits when capture refresh fails internally.
    - Capture stays downstream of structural/doc gates so invalid edits are not
      promoted into memory automatically.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path


def _repo_root() -> Path:
    proc = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"],
        capture_output=True,
        text=True,
        cwd=Path.cwd(),
    )
    if proc.returncode != 0:
        return Path.cwd()
    return Path(proc.stdout.strip())


def main() -> int:
    """Forward the post-tool payload into the reference-memory pipeline."""
    repo_root = _repo_root()
    payload = sys.stdin.read()
    proc = subprocess.run(
        [sys.executable, str(repo_root / "run" / "architecture" / "reference_memory_pipeline.py"), "capture-hook-payload"],
        cwd=repo_root,
        input=payload,
        text=True,
        capture_output=True,
    )
    if proc.stdout:
        sys.stdout.write(proc.stdout)
    if proc.stderr:
        sys.stderr.write(proc.stderr)
    return 0


def _run_with_fail_open() -> int:
    try:
        return main()
    except Exception as exc:  # pragma: no cover - defensive fail-open path
        print(f"Reference memory capture hook internal error (fail-open): {exc}", file=sys.stderr)
        return 0


if __name__ == "__main__":
    raise SystemExit(_run_with_fail_open())