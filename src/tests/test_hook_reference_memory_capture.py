"""Regression coverage for the active reference-memory capture hook.

Role in runtime architecture:
    Validates the hook-to-pipeline path that maintains generated active-memory
    ledgers, queues, and legacy import catalogs from edit-like events.
Key collaborators:
    - `.github/hooks/scripts/post_tool_reference_memory_capture.py`
    - `run/architecture/reference_memory_pipeline.py`
Invariants and safety constraints:
    - Non-edit events must fail open.
    - Active-memory self-edits must be ignored to avoid recursive noise.
    - Hook capture must refresh generated active-memory views deterministically.
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator


REPO_ROOT = Path(__file__).resolve().parents[2]
HOOK_SCRIPT = REPO_ROOT / ".github" / "hooks" / "scripts" / "post_tool_reference_memory_capture.py"
PIPELINE_SCRIPT = REPO_ROOT / "run" / "architecture" / "reference_memory_pipeline.py"


def _run_command(command: list[str], cwd: Path, input_text: str | None = None) -> subprocess.CompletedProcess[str]:
    """Run a subprocess command and capture its text output."""
    return subprocess.run(command, cwd=cwd, input=input_text, capture_output=True, text=True)


@contextmanager
def _temporary_git_repo() -> Iterator[Path]:
    """Yield an isolated temporary git repository path."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        repo = Path(tmp_dir)
        init_proc = _run_command(["git", "init"], cwd=repo)
        if init_proc.returncode != 0:
            raise RuntimeError(f"git init failed: {init_proc.stderr.strip()}")
        yield repo


def _write_file(repo_root: Path, rel_path: str, content: str) -> Path:
    """Write a UTF-8 text file inside the temporary repository."""
    path = repo_root / rel_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def _install_pipeline(repo_root: Path) -> tuple[Path, Path]:
    """Copy the hook wrapper and pipeline entrypoint into the temp repository."""
    hook_copy = _write_file(
        repo_root,
        ".github/hooks/scripts/post_tool_reference_memory_capture.py",
        HOOK_SCRIPT.read_text(encoding="utf-8"),
    )
    pipeline_copy = _write_file(
        repo_root,
        "run/architecture/reference_memory_pipeline.py",
        PIPELINE_SCRIPT.read_text(encoding="utf-8"),
    )
    return hook_copy, pipeline_copy


def _load_pipeline_module(script_path: Path):
    """Load the pipeline module directly for helper-level assertions."""
    spec = importlib.util.spec_from_file_location("reference_memory_pipeline_module", script_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Unable to load module from {script_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TestReferenceMemoryCaptureHook(unittest.TestCase):
    """Validate the non-blocking post-tool capture hook behavior."""

    def test_hook_skips_non_edit_events(self) -> None:
        """Return success and avoid state writes for read-only tool payloads."""
        with _temporary_git_repo() as repo:
            hook_path, _ = _install_pipeline(repo)
            payload = {"tool_name": "read_file", "path": str(repo / "src/robot_grasp/robotics/control/pid.py")}

            proc = _run_command([sys.executable, str(hook_path)], cwd=repo, input_text=json.dumps(payload))

            self.assertEqual(proc.returncode, 0)
            capture_state = repo / "docs/reference/50_memory/active-memory/state/captured-work-items.json"
            self.assertTrue(capture_state.exists())
            loaded = json.loads(capture_state.read_text(encoding="utf-8"))
            self.assertEqual(loaded.get("items", []), [])

    def test_hook_records_control_work_and_renders_generated_views(self) -> None:
        """Capture control edits into state, ledgers, and the control queue."""
        with _temporary_git_repo() as repo:
            hook_path, _ = _install_pipeline(repo)
            target = _write_file(
                repo,
                "src/robot_grasp/robotics/control/pid.py",
                '"""Minimal control module for hook tests."""\n',
            )
            payload = {
                "tool_name": "apply_patch",
                "path": str(target),
                "goal": "Harden PID guardrails",
            }

            proc = _run_command([sys.executable, str(hook_path)], cwd=repo, input_text=json.dumps(payload))

            self.assertEqual(proc.returncode, 0)
            state = json.loads(
                (repo / "docs/reference/50_memory/active-memory/state/captured-work-items.json").read_text(
                    encoding="utf-8"
                )
            )
            self.assertEqual(len(state.get("items", [])), 1)
            item = state["items"][0]
            self.assertEqual(item.get("domains"), ["control"])
            self.assertEqual(item.get("summary"), "Harden PID guardrails")

            queue_path = repo / "docs/reference/50_memory/active-memory/operational-queues/control-work-queue.md"
            ledger_path = repo / "docs/reference/50_memory/active-memory/capture-ledgers/2026-04-capture-ledger.md"
            self.assertTrue(queue_path.exists())
            self.assertTrue(ledger_path.exists())
            self.assertIn("Harden PID guardrails", queue_path.read_text(encoding="utf-8"))
            self.assertIn(item["work_id"], ledger_path.read_text(encoding="utf-8"))

    def test_hook_ignores_active_memory_self_paths(self) -> None:
        """Skip capture when the edited path lives under the generated active-memory tree."""
        with _temporary_git_repo() as repo:
            hook_path, _ = _install_pipeline(repo)
            generated_doc = _write_file(
                repo,
                "docs/reference/50_memory/active-memory/active-memory-index.md",
                "# generated\n",
            )
            payload = {"tool_name": "apply_patch", "path": str(generated_doc), "goal": "Refresh generated memory index"}

            proc = _run_command([sys.executable, str(hook_path)], cwd=repo, input_text=json.dumps(payload))

            self.assertEqual(proc.returncode, 0)
            state = json.loads(
                (repo / "docs/reference/50_memory/active-memory/state/captured-work-items.json").read_text(
                    encoding="utf-8"
                )
            )
            self.assertEqual(state.get("items", []), [])


class TestReferenceMemoryPipelineRender(unittest.TestCase):
    """Validate direct rendering behavior for the active-memory pipeline."""

    def test_render_legacy_manifest_generates_import_catalogs(self) -> None:
        """Render legacy import views from the manifest without a hook event."""
        with _temporary_git_repo() as repo:
            _, pipeline_path = _install_pipeline(repo)
            manifest_path = repo / "docs/reference/50_memory/active-memory/state/legacy-repo-memory-manifest.json"
            manifest_path.parent.mkdir(parents=True, exist_ok=True)
            manifest_path.write_text(
                json.dumps(
                    {
                        "schema_version": 1,
                        "updated": "2026-04-05",
                        "entries": [
                            {
                                "filename": "controller_input_filter_abg_spike_guard_2026_04_03.md",
                                "domain": "control",
                                "primary_target": "fixed-memory",
                                "canonical_target": "docs/reference/50_memory/fixed-memory/specialization/control-fixed-memory.md",
                                "classification": ["guard", "regression"],
                            },
                            {
                                "filename": "optimization_overrun_restart_handoff_2026_04_05.md",
                                "domain": "optimization",
                                "primary_target": "program-handoff",
                                "canonical_target": "docs/reference/20_programs/reference-memory-overhaul-pack-2026-04-05/reference-memory-overhaul-program-2026-04-05.md",
                                "classification": ["handoff", "restart"],
                            },
                        ],
                    },
                    indent=2,
                )
                + "\n",
                encoding="utf-8",
            )

            proc = _run_command([sys.executable, str(pipeline_path), "render"], cwd=repo)

            self.assertEqual(proc.returncode, 0)
            legacy_index = repo / "docs/reference/50_memory/active-memory/legacy-repo-memory/legacy-repo-memory-index.md"
            fixed_import = repo / "docs/reference/50_memory/active-memory/legacy-repo-memory/fixed-memory-import.md"
            self.assertTrue(legacy_index.exists())
            self.assertTrue(fixed_import.exists())
            self.assertIn("Fixed Memory Import", legacy_index.read_text(encoding="utf-8"))
            self.assertIn("controller_input_filter_abg_spike_guard_2026_04_03.md", fixed_import.read_text(encoding="utf-8"))

    def test_build_work_item_routes_multi_domain_events_to_cross_cutting_destination(self) -> None:
        """Recommend the cross-cutting evolving note when multiple domains are touched."""
        with _temporary_git_repo() as repo:
            _, pipeline_path = _install_pipeline(repo)
            module = _load_pipeline_module(pipeline_path)
            payload = {
                "tool_name": "apply_patch",
                "input": "*** Begin Patch\n*** Update File: src/robot_grasp/ui/dashboard/manager.py\n*** Update File: src/robot_grasp/ui/runtime/physics/thread.py\n*** End Patch",
                "goal": "Adjust dashboard and physics loop coordination",
            }

            work_item = module._build_work_item(repo, payload)

            self.assertIsNotNone(work_item)
            self.assertIn("ui", work_item["domains"])
            self.assertIn("runtime", work_item["domains"])
            self.assertEqual(
                work_item["recommended_destination"],
                "docs/reference/50_memory/evolving-memory/cross-cutting-process-understanding.md",
            )


class TestReferenceMemoryStateManagement(unittest.TestCase):
    """Validate dedup and rotation behavior for captured work items."""

    def test_full_history_dedup_rejects_non_consecutive_duplicate(self) -> None:
        """A duplicate signature is rejected even when other items separate it from the original."""
        with _temporary_git_repo() as repo:
            _, pipeline_path = _install_pipeline(repo)
            module = _load_pipeline_module(pipeline_path)

            item_a = {"signature": "aaa111", "work_id": "rm-a", "captured_at": "2026-04-05T10:00:00Z"}
            item_b = {"signature": "bbb222", "work_id": "rm-b", "captured_at": "2026-04-05T10:01:00Z"}
            item_a_dup = {"signature": "aaa111", "work_id": "rm-a-dup", "captured_at": "2026-04-05T10:02:00Z"}

            self.assertTrue(module._append_work_item(repo, item_a))
            self.assertTrue(module._append_work_item(repo, item_b))
            self.assertFalse(module._append_work_item(repo, item_a_dup))

            state = json.loads((repo / module.CAPTURE_STATE_PATH).read_text(encoding="utf-8"))
            self.assertEqual(len(state["items"]), 2)

    def test_rotation_archives_oldest_items_when_limit_exceeded(self) -> None:
        """Items beyond MAX_ACTIVE_ITEMS are moved to a dated archive file."""
        with _temporary_git_repo() as repo:
            _, pipeline_path = _install_pipeline(repo)
            module = _load_pipeline_module(pipeline_path)

            original_max = module.MAX_ACTIVE_ITEMS
            try:
                module.MAX_ACTIVE_ITEMS = 5

                for i in range(7):
                    item = {
                        "signature": f"sig-{i:03d}",
                        "work_id": f"rm-{i:03d}",
                        "captured_at": f"2026-04-05T10:{i:02d}:00Z",
                    }
                    module._append_work_item(repo, item)

                state = json.loads((repo / module.CAPTURE_STATE_PATH).read_text(encoding="utf-8"))
                self.assertEqual(len(state["items"]), 5)

                archive_dir = repo / module.ARCHIVE_DIR
                self.assertTrue(archive_dir.exists())
                archive_files = list(archive_dir.glob("*.json"))
                self.assertEqual(len(archive_files), 1)

                archive = json.loads(archive_files[0].read_text(encoding="utf-8"))
                self.assertEqual(len(archive["items"]), 2)
            finally:
                module.MAX_ACTIVE_ITEMS = original_max


if __name__ == "__main__":
    unittest.main()