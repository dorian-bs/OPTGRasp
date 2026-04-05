#!/usr/bin/env python3
"""Reference-memory operational pipeline for OPT.

Role in runtime architecture:
    Maintains the active-memory layer that captures hook-visible LLM work,
    projects it into queue and ledger notes, and imports legacy repo-memory
    metadata into canonical reference-vault views.
Key collaborators:
    - `.github/hooks/scripts/post_tool_reference_memory_capture.py` delegates
      post-tool capture events into this pipeline.
    - `docs/reference/50_memory/active-memory/` stores generated ledgers,
      queues, consolidation views, and legacy import catalogs.
    - `/memories/repo` remains the external legacy source whose contents are
      represented through the manifest under active-memory state.
Invariants and safety constraints:
    - Generated outputs must be deterministic and idempotent.
    - Hook capture must not write directly into fixed-memory or evolving-memory.
    - Legacy repo-memory is treated as source evidence, not mutable workspace
      state.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable


EDIT_TOOL_NAMES = {
    "apply_patch",
    "create_file",
    "create_new_jupyter_notebook",
    "edit",
    "edit_notebook_file",
    "insert",
    "multi_edit",
    "rename",
    "vscode_renamesymbol",
    "write",
}

ACTIVE_MEMORY_ROOT = Path("docs/reference/50_memory/active-memory")
STATE_DIR = ACTIVE_MEMORY_ROOT / "state"
ARCHIVE_DIR = STATE_DIR / "archive"
CAPTURE_STATE_PATH = STATE_DIR / "captured-work-items.json"
LEGACY_MANIFEST_PATH = STATE_DIR / "legacy-repo-memory-manifest.json"
CAPTURE_LEDGER_DIR = ACTIVE_MEMORY_ROOT / "capture-ledgers"
QUEUE_DIR = ACTIVE_MEMORY_ROOT / "operational-queues"
CONSOLIDATION_DIR = ACTIVE_MEMORY_ROOT / "consolidation"
LEGACY_DIR = ACTIVE_MEMORY_ROOT / "legacy-repo-memory"

MAX_ACTIVE_ITEMS = 200

IGNORED_CAPTURE_PATH_PREFIXES = (
    "docs/reference/50_memory/active-memory/",
    "docs/reference/60_code-map/",
    "zarchival/",
)

DOMAIN_ORDER = (
    "aopt",
    "control",
    "runtime",
    "sensor",
    "ui",
    "optimization",
)

DOMAIN_LABELS = {
    "aopt": "AOPT",
    "control": "Control",
    "runtime": "Runtime",
    "sensor": "Sensor",
    "ui": "UI",
    "optimization": "Optimization",
}

DOMAIN_PATH_PREFIXES = {
    "aopt": (
        ".github/",
        "docs/reference/",
        "docs/simulator-usage/",
        "run/architecture/",
        "src/scripts/",
        "src/tests/test_agentic_",
        "src/tests/test_hook_",
    ),
    "control": (
        "src/robot_grasp/robotics/control/",
        "src/tests/test_mpc_controller.py",
        "src/tests/test_pid_controller.py",
        "src/tests/test_controller_lifecycle_mpc_horizon_refresh.py",
        "src/tests/test_force_intent_policy.py",
    ),
    "runtime": (
        "src/robot_grasp/simulator/",
        "src/robot_grasp/ui/runtime/physics/",
        "run/testing_ui/",
        "src/tests/test_runtime_",
        "src/tests/test_physics_thread_",
    ),
    "sensor": (
        "src/robot_grasp/robotics/sensing/",
        "data/sensor_models/",
        "src/tests/test_sensor_",
        "src/tests/test_pinch_task_xml_paths.py",
    ),
    "ui": (
        "src/robot_grasp/ui/dashboard/",
        "src/robot_grasp/ui/runtime/shared/",
        "src/tests/test_dashboard_",
        "src/tests/test_shared_state_",
    ),
    "optimization": (
        "src/robot_grasp/optimization/",
        "run/optimization/",
        "run/model_validation/",
        "src/tests/test_optimization_",
    ),
}

DOMAIN_EVOLVING_DESTINATIONS = {
    "aopt": "docs/reference/50_memory/evolving-memory/specialization/aopt-evolving-memory.md",
    "control": "docs/reference/50_memory/evolving-memory/specialization/control-evolving-memory.md",
    "runtime": "docs/reference/50_memory/evolving-memory/specialization/runtime-evolving-memory.md",
    "sensor": "docs/reference/50_memory/evolving-memory/specialization/sensor-evolving-memory.md",
    "ui": "docs/reference/50_memory/evolving-memory/specialization/ui-evolving-memory.md",
    "optimization": "docs/reference/50_memory/evolving-memory/specialization/optimization-evolving-memory.md",
}

PRIMARY_TARGET_TITLES = {
    "fixed-memory": "Fixed Memory Import",
    "evolving-memory": "Evolving Memory Import",
    "dated-review": "Dated Review Import",
    "program-handoff": "Program And Handoff Import",
    "reference": "Reference Import",
    "archive": "Archive Import",
    "machine-ledger": "Machine Ledger Import",
}

PRIMARY_TARGET_FILE_NAMES = {
    "fixed-memory": "fixed-memory-import.md",
    "evolving-memory": "evolving-memory-import.md",
    "dated-review": "dated-review-import.md",
    "program-handoff": "program-handoff-import.md",
    "reference": "reference-import.md",
    "archive": "archive-import.md",
    "machine-ledger": "machine-ledger-import.md",
}

TITLE_TOKEN_OVERRIDES = {
    "a2": "A2",
    "abg": "ABG",
    "adc": "ADC",
    "api": "API",
    "aopt": "AOPT",
    "ci": "CI",
    "cma": "CMA",
    "dpg": "DPG",
    "llm": "LLM",
    "md": "MD",
    "mpc": "MPC",
    "mujoco": "MuJoCo",
    "n1": "N1",
    "obsidian": "Obsidian",
    "opt": "OPT",
    "pid": "PID",
    "pwm": "PWM",
    "qr": "QR",
    "ui": "UI",
    "xml": "XML",
}


def _run(command: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(command, cwd=cwd, capture_output=True, text=True)


def _repo_root() -> Path:
    proc = _run(["git", "rev-parse", "--show-toplevel"], Path.cwd())
    if proc.returncode != 0:
        return Path.cwd()
    return Path(proc.stdout.strip())


def _today_iso() -> str:
    return datetime.now(timezone.utc).date().isoformat()


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _normalize_tool_name(raw_value: str) -> str:
    normalized = raw_value.strip().lower().replace("-", "_")
    return normalized.split(".")[-1]


def _read_json(path: Path, fallback: dict[str, object]) -> dict[str, object]:
    if not path.exists():
        return dict(fallback)
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return dict(fallback)
    return loaded if isinstance(loaded, dict) else dict(fallback)


def _write_json(path: Path, payload: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _bootstrap_state(repo_root: Path) -> None:
    _write_json(
        repo_root / CAPTURE_STATE_PATH,
        _read_json(
            repo_root / CAPTURE_STATE_PATH,
            {"items": [], "schema_version": 1, "updated": _today_iso()},
        ),
    )
    _write_json(
        repo_root / LEGACY_MANIFEST_PATH,
        _read_json(
            repo_root / LEGACY_MANIFEST_PATH,
            {"entries": [], "schema_version": 1, "updated": _today_iso()},
        ),
    )


def _read_hook_payload(raw_payload: str) -> dict[str, object]:
    text = raw_payload.strip()
    if not text:
        return {}
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        return {}
    return payload if isinstance(payload, dict) else {}


def _extract_tool_name_candidates(payload: dict[str, object]) -> set[str]:
    candidates: set[str] = set()
    priority_keys = ("tool_name", "toolName", "tool", "name")

    def walk(obj: object) -> None:
        if isinstance(obj, dict):
            for key, value in obj.items():
                key_lower = key.lower()
                if isinstance(value, str):
                    if key in priority_keys or "tool" in key_lower:
                        candidates.add(value)
                else:
                    walk(value)
        elif isinstance(obj, list):
            for item in obj:
                walk(item)

    walk(payload)
    return candidates


def _primary_tool_name(payload: dict[str, object]) -> str:
    for key in ("tool_name", "toolName", "tool", "name"):
        raw_value = payload.get(key)
        if isinstance(raw_value, str) and raw_value.strip():
            return _normalize_tool_name(raw_value)
    for candidate in sorted(_extract_tool_name_candidates(payload)):
        return _normalize_tool_name(candidate)
    return "unknown"


def _is_edit_event(payload: dict[str, object]) -> bool:
    return _primary_tool_name(payload) in EDIT_TOOL_NAMES


def _normalize_path_to_repo(repo_root: Path, candidate: str) -> str | None:
    text = candidate.strip().replace("\\", "/")
    if not text or text.startswith("vscode://"):
        return None

    as_path = Path(text)
    if as_path.is_absolute():
        try:
            rel = as_path.resolve().relative_to(repo_root.resolve())
        except (OSError, ValueError):
            return None
        return str(rel).replace("\\", "/")

    rel = text[2:] if text.startswith("./") else text
    return rel if rel else None


def _extract_repo_files_from_payload(payload: dict[str, object], repo_root: Path) -> list[str]:
    candidates: set[str] = set()
    path_like_keys = {
        "file",
        "filepath",
        "file_path",
        "path",
        "target",
        "targetfile",
        "target_file",
        "uri",
    }

    def walk(obj: object) -> None:
        if isinstance(obj, dict):
            for key, value in obj.items():
                key_lower = key.lower()
                if isinstance(value, str):
                    if key_lower in path_like_keys or "file" in key_lower or "path" in key_lower:
                        normalized = _normalize_path_to_repo(repo_root, value)
                        if normalized:
                            candidates.add(normalized)

                    if "***" in value and "File:" in value:
                        matches = re.findall(r"\*\*\*\s+(?:Add|Update|Delete)\s+File:\s+(.+)", value)
                        for match in matches:
                            normalized = _normalize_path_to_repo(repo_root, match)
                            if normalized:
                                candidates.add(normalized)
                else:
                    walk(value)
        elif isinstance(obj, list):
            for item in obj:
                walk(item)

    walk(payload)
    return sorted(candidates)


def _git_status_paths(repo_root: Path) -> list[str]:
    proc = _run(["git", "status", "--porcelain", "--untracked-files=all"], repo_root)
    if proc.returncode != 0:
        return []

    paths: list[str] = []
    for line in proc.stdout.splitlines():
        if len(line) < 4:
            continue
        candidate = line[3:]
        if " -> " in candidate:
            candidate = candidate.split(" -> ")[-1]
        normalized = _normalize_path_to_repo(repo_root, candidate)
        if normalized:
            paths.append(normalized)
    return sorted(set(paths))


def _filter_capture_paths(paths: Iterable[str]) -> list[str]:
    filtered: list[str] = []
    for path in paths:
        normalized = path.replace("\\", "/")
        if any(normalized.startswith(prefix) for prefix in IGNORED_CAPTURE_PATH_PREFIXES):
            continue
        filtered.append(normalized)
    return sorted(set(filtered))


def _diff_scope(repo_root: Path, paths: list[str]) -> dict[str, int]:
    added = 0
    deleted = 0
    diff_paths: set[str] = set()

    if paths:
        proc = _run(["git", "diff", "--numstat", "--", *paths], repo_root)
        if proc.returncode == 0:
            for line in proc.stdout.splitlines():
                parts = line.split("\t")
                if len(parts) != 3:
                    continue
                add_text, delete_text, rel_path = parts
                if add_text.isdigit():
                    added += int(add_text)
                if delete_text.isdigit():
                    deleted += int(delete_text)
                diff_paths.add(rel_path.replace("\\", "/"))

    for rel_path in paths:
        if rel_path in diff_paths:
            continue
        abs_path = repo_root / rel_path
        if abs_path.exists() and abs_path.is_file():
            try:
                added += len(abs_path.read_text(encoding="utf-8", errors="ignore").splitlines())
            except OSError:
                continue

    return {"added": added, "deleted": deleted, "files": len(paths)}


def _extract_context_label(payload: dict[str, object]) -> str:
    for key in ("goal", "explanation", "reason", "query", "description"):
        raw_value = payload.get(key)
        if isinstance(raw_value, str) and raw_value.strip():
            return " ".join(raw_value.split())[:180]
    return ""


def _classify_domains(paths: list[str]) -> list[str]:
    scores: dict[str, int] = defaultdict(int)
    for path in paths:
        for domain, prefixes in DOMAIN_PATH_PREFIXES.items():
            if any(path.startswith(prefix) for prefix in prefixes):
                scores[domain] += 1

    if not scores:
        return ["aopt"]

    ordered = [domain for domain in DOMAIN_ORDER if scores.get(domain, 0) > 0]
    if ordered and ordered != ["aopt"] and "aopt" in ordered:
        ordered = [domain for domain in ordered if domain != "aopt"] + ["aopt"]
    return ordered or ["aopt"]


def _recommended_destination(domains: list[str]) -> str:
    if len(domains) == 1:
        return DOMAIN_EVOLVING_DESTINATIONS[domains[0]]
    return "docs/reference/50_memory/evolving-memory/cross-cutting-process-understanding.md"


def _default_legacy_summary(entry: dict[str, object]) -> str:
    domain = DOMAIN_LABELS.get(str(entry.get("domain", "aopt")), "AOPT")
    primary_target = str(entry.get("primary_target", "reference"))
    target_label = PRIMARY_TARGET_TITLES.get(primary_target, "Reference Import").lower()
    return f"Legacy {domain.lower()} note proposed for {target_label}."


def _derive_title_from_filename(filename: str) -> str:
    stem = filename.removesuffix(".md")
    stem = re.sub(r"_\d{4}_\d{2}_\d{2}$", "", stem)
    tokens = [token for token in stem.split("_") if token]
    cooked: list[str] = []
    for token in tokens:
        cooked.append(TITLE_TOKEN_OVERRIDES.get(token.lower(), token.capitalize()))
    return " ".join(cooked)


def _work_item_signature(tool_name: str, paths: list[str], context_label: str) -> str:
    joined = "|".join([tool_name, context_label, *paths])
    return hashlib.sha1(joined.encode("utf-8")).hexdigest()[:12]


def _build_work_item(repo_root: Path, payload: dict[str, object]) -> dict[str, object] | None:
    if not _is_edit_event(payload):
        return None

    paths = _extract_repo_files_from_payload(payload, repo_root)
    if not paths:
        paths = _git_status_paths(repo_root)
    paths = _filter_capture_paths(paths)
    if not paths:
        return None

    tool_name = _primary_tool_name(payload)
    context_label = _extract_context_label(payload)
    domains = _classify_domains(paths)
    captured_at = _utc_now_iso()
    signature = _work_item_signature(tool_name, paths, context_label)
    diff_scope = _diff_scope(repo_root, paths)
    summary = context_label or (
        f"Captured {diff_scope['files']} files touching {'/'.join(DOMAIN_LABELS[domain] for domain in domains)}."
    )

    return {
        "captured_at": captured_at,
        "consolidation_state": "pending-review",
        "diff_scope": diff_scope,
        "domains": domains,
        "files": paths,
        "recommended_destination": _recommended_destination(domains),
        "signature": signature,
        "source": "post-tool-hook",
        "summary": summary,
        "tool_name": tool_name,
        "validation_state": "not-validated",
        "work_id": f"rm-{captured_at[:10].replace('-', '')}-{signature}",
    }


def _append_work_item(repo_root: Path, item: dict[str, object]) -> bool:
    state = _read_json(repo_root / CAPTURE_STATE_PATH, {"items": [], "schema_version": 1, "updated": _today_iso()})
    items = list(state.get("items", []))
    new_signature = item.get("signature")
    if any(isinstance(existing, dict) and existing.get("signature") == new_signature for existing in items):
        return False
    items.append(item)
    if len(items) > MAX_ACTIVE_ITEMS:
        items = _rotate_items(repo_root, items)
    state["items"] = items
    state["updated"] = _today_iso()
    _write_json(repo_root / CAPTURE_STATE_PATH, state)
    return True


def _rotate_items(repo_root: Path, items: list[dict[str, object]]) -> list[dict[str, object]]:
    """Archive older items to keep active state bounded.

    Keeps the newest MAX_ACTIVE_ITEMS items in the active list and
    writes the rest into a dated JSON archive file.
    """
    sorted_items = _sort_items_desc(items)
    keep = sorted_items[:MAX_ACTIVE_ITEMS]
    archive = sorted_items[MAX_ACTIVE_ITEMS:]
    if not archive:
        return keep

    archive_dir = repo_root / ARCHIVE_DIR
    archive_dir.mkdir(parents=True, exist_ok=True)
    archive_path = archive_dir / f"{_today_iso()}-archived-items.json"

    existing_archive = _read_json(archive_path, {"items": [], "schema_version": 1, "archived_at": _today_iso()})
    existing_items = list(existing_archive.get("items", []))
    existing_items.extend(archive)
    existing_archive["items"] = existing_items
    existing_archive["archived_at"] = _today_iso()
    _write_json(archive_path, existing_archive)

    return keep


def _escape_cell(value: object) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ").strip()


def _sort_items_desc(items: list[dict[str, object]]) -> list[dict[str, object]]:
    return sorted(items, key=lambda item: (str(item.get("captured_at", "")), str(item.get("work_id", ""))), reverse=True)


def _render_active_memory_index(repo_root: Path, items: list[dict[str, object]], manifest_entries: list[dict[str, object]]) -> None:
    current_month = _today_iso()[:7]
    ledger_rel = f"./capture-ledgers/{current_month}-capture-ledger.md"
    counts_by_target: dict[str, int] = defaultdict(int)
    for entry in manifest_entries:
        counts_by_target[str(entry.get("primary_target", "reference"))] += 1

    lines = [
        "---",
        "type: moc",
        "memory-class: active",
        "specialization: cross-cutting",
        "status: active",
        f"updated: {_today_iso()}",
        "tags: [memory, active, capture, governance, generated]",
        "generated-by: run/architecture/reference_memory_pipeline.py",
        "---",
        "",
        "# Active Memory Index",
        "",
        "This layer captures hook-visible LLM work, tracks pending consolidation, and catalogs legacy repo-memory sources without promoting them directly into evolving or fixed memory.",
        "",
        "## Start Here",
        "",
        "- [Capture Routing Contract](./capture-routing-contract.md)",
        f"- [Current Capture Ledger]({ledger_rel})",
        "- [Pending Promotions](./consolidation/pending-promotions.md)",
        "- [Demotion Backlog](./consolidation/demotion-backlog.md)",
        "- [Legacy Repo Memory Index](./legacy-repo-memory/legacy-repo-memory-index.md)",
        "",
        "## Latest Stats",
        "",
        f"- Hook-captured work items: {len(items)}",
        f"- Legacy repo-memory entries cataloged: {len(manifest_entries)}",
        f"- Fixed-memory promotion candidates from legacy import: {counts_by_target.get('fixed-memory', 0)}",
        "",
        "## Operational Queues",
        "",
    ]

    for domain in DOMAIN_ORDER:
        lines.append(f"- [{DOMAIN_LABELS[domain]} Work Queue](./operational-queues/{domain}-work-queue.md)")

    lines.extend(
        [
            "",
            "## Operating Rule",
            "",
            "Hook capture is an ingestion layer only. Promote insights into evolving memory and fixed memory through explicit review, validation, and consolidation.",
            "",
        ]
    )
    _write_text(repo_root / ACTIVE_MEMORY_ROOT / "active-memory-index.md", "\n".join(lines))


def _render_capture_ledgers(repo_root: Path, items: list[dict[str, object]]) -> None:
    month_map: dict[str, list[dict[str, object]]] = defaultdict(list)
    for item in items:
        month_map[str(item.get("captured_at", _today_iso()))[:7]].append(item)
    month_map.setdefault(_today_iso()[:7], [])

    for month, month_items in sorted(month_map.items(), reverse=True):
        lines = [
            "---",
            "type: ledger",
            "memory-class: active",
            "specialization: cross-cutting",
            "status: active",
            f"updated: {_today_iso()}",
            "tags: [memory, active, capture, generated]",
            "generated-by: run/architecture/reference_memory_pipeline.py",
            "---",
            "",
            f"# {month} Capture Ledger",
            "",
            "This generated ledger records hook-captured edit events that may deserve later consolidation into evolving memory, fixed memory, or dated review notes.",
            "",
            "## Captured Work",
            "",
            "| Captured At | Work ID | Domains | Tool | Scope | Validation | Summary |",
            "|---|---|---|---|---|---|---|",
        ]

        for item in _sort_items_desc(month_items):
            diff_scope = dict(item.get("diff_scope", {}))
            scope = f"{int(diff_scope.get('files', 0))} files / +{int(diff_scope.get('added', 0))} -{int(diff_scope.get('deleted', 0))}"
            domains = ", ".join(DOMAIN_LABELS[domain] for domain in item.get("domains", []))
            lines.append(
                "| "
                + " | ".join(
                    [
                        _escape_cell(item.get("captured_at", "")),
                        _escape_cell(item.get("work_id", "")),
                        _escape_cell(domains),
                        _escape_cell(item.get("tool_name", "")),
                        _escape_cell(scope),
                        _escape_cell(item.get("validation_state", "")),
                        _escape_cell(item.get("summary", "")),
                    ]
                )
                + " |"
            )

        if not month_items:
            lines.append("| - | - | - | - | - | - | No hook-captured work items yet. |")

        _write_text(repo_root / CAPTURE_LEDGER_DIR / f"{month}-capture-ledger.md", "\n".join(lines) + "\n")


def _render_domain_queues(repo_root: Path, items: list[dict[str, object]]) -> None:
    sorted_items = _sort_items_desc(items)
    for domain in DOMAIN_ORDER:
        lines = [
            "---",
            "type: queue",
            "memory-class: active",
            f"specialization: {domain}",
            "status: active",
            f"updated: {_today_iso()}",
            f"tags: [memory, active, queue, {domain}, generated]",
            "generated-by: run/architecture/reference_memory_pipeline.py",
            "---",
            "",
            f"# {DOMAIN_LABELS[domain]} Work Queue",
            "",
            f"This generated queue lists hook-captured {DOMAIN_LABELS[domain].lower()} work that still needs manual consolidation into evolving memory, fixed memory, programs, or dated reviews.",
            "",
            "## Pending Consolidation",
            "",
            "| Captured At | Work ID | Scope | Recommended Destination | Summary |",
            "|---|---|---|---|---|",
        ]

        domain_items = [item for item in sorted_items if domain in item.get("domains", [])]
        for item in domain_items:
            diff_scope = dict(item.get("diff_scope", {}))
            scope = f"{int(diff_scope.get('files', 0))} files / +{int(diff_scope.get('added', 0))} -{int(diff_scope.get('deleted', 0))}"
            lines.append(
                "| "
                + " | ".join(
                    [
                        _escape_cell(item.get("captured_at", "")),
                        _escape_cell(item.get("work_id", "")),
                        _escape_cell(scope),
                        _escape_cell(item.get("recommended_destination", "")),
                        _escape_cell(item.get("summary", "")),
                    ]
                )
                + " |"
            )

        if not domain_items:
            lines.append("| - | - | - | - | No pending work items. |")

        lines.extend(
            [
                "",
                "## Review Rule",
                "",
                "Promote queue items only after validation or repeated successful use. Archive dated evidence under `docs/reference/30_reviews/` rather than leaving it in the queue.",
                "",
            ]
        )
        _write_text(repo_root / QUEUE_DIR / f"{domain}-work-queue.md", "\n".join(lines))


def _render_pending_promotions(repo_root: Path, manifest_entries: list[dict[str, object]]) -> None:
    candidates = [entry for entry in manifest_entries if str(entry.get("primary_target", "")) == "fixed-memory"]
    lines = [
        "---",
        "type: backlog",
        "memory-class: active",
        "specialization: cross-cutting",
        "status: active",
        f"updated: {_today_iso()}",
        "tags: [memory, active, consolidation, promotion, generated]",
        "generated-by: run/architecture/reference_memory_pipeline.py",
        "source-manifest: ../state/legacy-repo-memory-manifest.json",
        "---",
        "",
        "# Pending Promotions",
        "",
        "This generated backlog tracks legacy repo-memory entries that look durable enough to inform fixed-memory consolidation, but still require explicit human review before promotion.",
        "",
        "## Legacy Candidates",
        "",
        "| Legacy Source | Domain | Proposed Canonical Destination | Summary |",
        "|---|---|---|---|",
    ]

    for entry in sorted(candidates, key=lambda item: str(item.get("filename", ""))):
        lines.append(
            "| "
            + " | ".join(
                [
                    _escape_cell(entry.get("filename", "")),
                    _escape_cell(DOMAIN_LABELS.get(str(entry.get("domain", "aopt")), "AOPT")),
                    _escape_cell(entry.get("canonical_target", "")),
                    _escape_cell(entry.get("notes") or _default_legacy_summary(entry)),
                ]
            )
            + " |"
        )

    if not candidates:
        lines.append("| - | - | - | No legacy fixed-memory promotion candidates yet. |")

    _write_text(repo_root / CONSOLIDATION_DIR / "pending-promotions.md", "\n".join(lines) + "\n")


def _render_demotion_backlog(repo_root: Path) -> None:
    lines = [
        "---",
        "type: backlog",
        "memory-class: active",
        "specialization: cross-cutting",
        "status: active",
        f"updated: {_today_iso()}",
        "tags: [memory, active, consolidation, demotion]",
        "---",
        "",
        "# Demotion Backlog",
        "",
        "Use this note when a fixed-memory rule stops matching the codebase and needs to be demoted back into evolving memory for reconsolidation.",
        "",
        "## Active Items",
        "",
        "- No demotion candidates are tracked automatically yet.",
        "",
    ]
    _write_text(repo_root / CONSOLIDATION_DIR / "demotion-backlog.md", "\n".join(lines))


def _render_legacy_repo_memory_views(repo_root: Path, manifest_entries: list[dict[str, object]]) -> None:
    counts_by_target: dict[str, int] = defaultdict(int)
    grouped_entries: dict[str, list[dict[str, object]]] = defaultdict(list)
    for entry in manifest_entries:
        primary_target = str(entry.get("primary_target", "reference"))
        counts_by_target[primary_target] += 1
        grouped_entries[primary_target].append(entry)

    index_lines = [
        "---",
        "type: index",
        "memory-class: active",
        "specialization: cross-cutting",
        "status: active",
        f"updated: {_today_iso()}",
        "tags: [memory, active, legacy-import, generated]",
        "generated-by: run/architecture/reference_memory_pipeline.py",
        "source-manifest: ../state/legacy-repo-memory-manifest.json",
        "---",
        "",
        "# Legacy Repo Memory Index",
        "",
        "This generated catalog imports the legacy `/memories/repo` corpus into the reference vault without pretending that the external memory store is part of the workspace tree.",
        "",
        "## Imported Views",
        "",
    ]

    for primary_target, title in PRIMARY_TARGET_TITLES.items():
        file_name = PRIMARY_TARGET_FILE_NAMES[primary_target]
        index_lines.append(f"- [{title}](./{file_name})")

    index_lines.extend(
        [
            "",
            "## Counts",
            "",
            "| View | Entries |",
            "|---|---:|",
        ]
    )
    for primary_target, title in PRIMARY_TARGET_TITLES.items():
        index_lines.append(f"| {title} | {counts_by_target.get(primary_target, 0)} |")

    index_lines.extend(
        [
            "",
            "## Import Rule",
            "",
            "Treat these notes as legacy source evidence. Consolidate durable guidance into fixed memory or evolving memory instead of extending the legacy repo-memory store.",
            "",
        ]
    )
    _write_text(repo_root / LEGACY_DIR / "legacy-repo-memory-index.md", "\n".join(index_lines))

    for primary_target, title in PRIMARY_TARGET_TITLES.items():
        entries = sorted(grouped_entries.get(primary_target, []), key=lambda item: str(item.get("filename", "")))
        lines = [
            "---",
            "type: catalog",
            "memory-class: active",
            "specialization: cross-cutting",
            "status: active",
            f"updated: {_today_iso()}",
            f"tags: [memory, active, legacy-import, {primary_target}, generated]",
            "generated-by: run/architecture/reference_memory_pipeline.py",
            "source-manifest: ../state/legacy-repo-memory-manifest.json",
            "---",
            "",
            f"# {title}",
            "",
            f"This generated view groups legacy repo-memory entries whose primary migration target is `{primary_target}`.",
            "",
            "## Entries",
            "",
            "| Legacy Source | Title | Domain | Canonical Target | Classifications | Summary |",
            "|---|---|---|---|---|---|",
        ]

        for entry in entries:
            title_text = str(entry.get("title") or _derive_title_from_filename(str(entry.get("filename", ""))))
            classifications = ", ".join(str(label) for label in entry.get("classification", [])) or "legacy-import"
            lines.append(
                "| "
                + " | ".join(
                    [
                        _escape_cell(entry.get("filename", "")),
                        _escape_cell(title_text),
                        _escape_cell(DOMAIN_LABELS.get(str(entry.get("domain", "aopt")), "AOPT")),
                        _escape_cell(entry.get("canonical_target", "")),
                        _escape_cell(classifications),
                        _escape_cell(entry.get("notes") or _default_legacy_summary(entry)),
                    ]
                )
                + " |"
            )

        if not entries:
            lines.append("| - | - | - | - | - | No entries currently routed to this view. |")

        _write_text(repo_root / LEGACY_DIR / PRIMARY_TARGET_FILE_NAMES[primary_target], "\n".join(lines) + "\n")


def render_generated_docs(repo_root: Path) -> None:
    """Render the generated active-memory surfaces from state and manifest."""
    _bootstrap_state(repo_root)
    state = _read_json(repo_root / CAPTURE_STATE_PATH, {"items": [], "schema_version": 1, "updated": _today_iso()})
    manifest = _read_json(
        repo_root / LEGACY_MANIFEST_PATH,
        {"entries": [], "schema_version": 1, "updated": _today_iso()},
    )
    items = [item for item in state.get("items", []) if isinstance(item, dict)]
    manifest_entries = [entry for entry in manifest.get("entries", []) if isinstance(entry, dict)]

    _render_active_memory_index(repo_root, items, manifest_entries)
    _render_capture_ledgers(repo_root, items)
    _render_domain_queues(repo_root, items)
    _render_pending_promotions(repo_root, manifest_entries)
    _render_demotion_backlog(repo_root)
    _render_legacy_repo_memory_views(repo_root, manifest_entries)


def handle_post_tool_capture(repo_root: Path, raw_payload: str) -> int:
    """Record a hook-visible edit event and refresh generated active-memory docs."""
    _bootstrap_state(repo_root)
    payload = _read_hook_payload(raw_payload)
    work_item = _build_work_item(repo_root, payload)

    if work_item is None:
        print("Reference memory capture skipped.")
    else:
        created = _append_work_item(repo_root, work_item)
        if created:
            print(f"Reference memory capture recorded {work_item['work_id']}.")
        else:
            print("Reference memory capture skipped duplicate payload.")

    render_generated_docs(repo_root)
    return 0


def _build_argument_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Manage OPT active reference-memory artifacts.")
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("render", help="Render generated active-memory markdown views from current state.")
    subparsers.add_parser(
        "capture-hook-payload",
        help="Read a post-tool JSON payload from stdin, capture it, and refresh generated views.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run the reference-memory pipeline CLI."""
    parser = _build_argument_parser()
    args = parser.parse_args(argv)
    repo_root = _repo_root()

    if args.command == "render":
        render_generated_docs(repo_root)
        print("Reference memory views rendered.")
        return 0

    if args.command == "capture-hook-payload":
        return handle_post_tool_capture(repo_root, sys.stdin.read())

    parser.error(f"Unsupported command: {args.command}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())