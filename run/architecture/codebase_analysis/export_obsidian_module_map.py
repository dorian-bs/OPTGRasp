#!/usr/bin/env python3
"""Export Obsidian module relationship map from codebase graph.

Usage:
    python run/architecture/export_obsidian_module_map.py [--vault-root PATH] [--output-dir DIR]

Role in runtime architecture:
    Transforms codebase graph CSV artifacts into Obsidian-compatible markdown notes
    with wikilinks for module relationships and dependency visualization.
Key collaborators:
    - `robot_grasp.config.runtime_logging.configure_runtime_logging`
    - `robot_grasp.config.runtime_logging.log_event`
Invariants and safety constraints:
    - Keep behavior deterministic for fixed inputs and fixed scenario state.
    - Keep interfaces explicit and avoid hidden compatibility shims.
"""


from __future__ import annotations

import argparse
import csv
import datetime as dt
import fnmatch
import json
import os
import shutil
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Dict, List

DEFAULT_REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_ARCH_OUTPUT = Path(".artifacts/architecture")
DEFAULT_VAULT_ROOT = Path("docs/reference")
DEFAULT_NOTES_SUBDIR = Path("60_code-map/modules")
DEFAULT_INDEX_PATH = Path("60_code-map/app-development-code-map.md")
DEFAULT_INTENT_REGISTRY_PATH = Path("60_code-map/module-intent-registry.json")
DEFAULT_ROOTS = ["src/robot_grasp", "run"]


def parse_args() -> argparse.Namespace:
    """Parse args."""
    parser = argparse.ArgumentParser(description="Export Obsidian module relationship map")
    parser.add_argument(
        "--repo-root",
        type=Path,
        default=DEFAULT_REPO_ROOT,
        help="Repository root (default: auto-detected from script path)",
    )
    parser.add_argument(
        "--architecture-output-dir",
        type=Path,
        default=DEFAULT_ARCH_OUTPUT,
        help="Directory containing nodes.csv and edges.csv",
    )
    parser.add_argument(
        "--vault-root",
        type=Path,
        default=DEFAULT_VAULT_ROOT,
        help="Obsidian vault root for app-development notes",
    )
    parser.add_argument(
        "--notes-subdir",
        type=Path,
        default=DEFAULT_NOTES_SUBDIR,
        help="Subdirectory under vault root for per-module notes",
    )
    parser.add_argument(
        "--index-path",
        type=Path,
        default=DEFAULT_INDEX_PATH,
        help="Index note path under vault root",
    )
    parser.add_argument(
        "--intent-registry-path",
        type=Path,
        default=DEFAULT_INTENT_REGISTRY_PATH,
        help="Module-intent registry path under vault root (JSON format)",
    )
    parser.add_argument(
        "--roots",
        nargs="+",
        default=DEFAULT_ROOTS,
        help="Roots passed to architecture analyzer when --run-analysis is set",
    )
    parser.add_argument(
        "--run-analysis",
        action="store_true",
        help="Run analyze_codebase_graph.py before exporting notes",
    )
    parser.add_argument(
        "--clean",
        action="store_true",
        help="Delete existing generated module notes before writing new ones",
    )
    parser.add_argument(
        "--top-hotspots",
        type=int,
        default=30,
        help="Number of hotspot modules listed in index note",
    )
    parser.add_argument(
        "--include-package-inits",
        action="store_true",
        help="Include modules whose source path is */__init__.py (excluded by default)",
    )
    return parser.parse_args()


def run_analysis(repo_root: Path, arch_output_dir: Path, roots: List[str]) -> None:
    """Run analysis."""
    cmd = [
        sys.executable,
        "run/architecture/codebase_analysis/analyze_codebase_graph.py",
        "--repo-root",
        str(repo_root),
        "--roots",
        *roots,
        "--output-dir",
        str(arch_output_dir),
    ]
    subprocess.run(cmd, check=True, cwd=repo_root)


def load_csv(path: Path) -> List[Dict[str, str]]:
    """Load csv."""
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def module_note_path(notes_root: Path, module_name: str) -> Path:
    """Execute module note path."""
    return notes_root / (module_name.replace(".", "__") + ".md")


def rel_markdown_link(src_note: Path, dst_note: Path, label: str) -> str:
    """Execute rel markdown link."""
    rel = Path(os.path.relpath(dst_note, src_note.parent))
    return f"[{label}]({rel.as_posix()})"


def safe_float(raw: str) -> float:
    """Execute safe float."""
    try:
        return float(raw)
    except (TypeError, ValueError):
        return 0.0


def safe_int(raw: str) -> int:
    """Execute safe int."""
    try:
        return int(float(raw))
    except (TypeError, ValueError):
        return 0


def default_intent_entry() -> Dict[str, object]:
    """Execute default intent entry."""
    return {
        "role": "General supporting module",
        "reason": (
            "Supports OPT simulator workflows; changes should preserve deterministic behavior "
            "and maintain alignment with sim-to-real realism goals."
        ),
        "sim_to_real_impact": "supporting",
        "change_risk": "medium",
        "llm_guardrails": [
            "Preserve deterministic behavior for fixed seeds and fixed scenario inputs.",
            "Prefer explicit contracts over hidden compatibility fallbacks.",
        ],
        "primary_tests": [],
    }


def _normalized_intent_entry(raw: object, fallback: Dict[str, object]) -> Dict[str, object]:
    payload: Dict[str, object] = dict(fallback)
    if isinstance(raw, dict):
        payload.update(raw)

    role = str(payload.get("role", "") or fallback.get("role", "")).strip()
    reason = str(payload.get("reason", "") or fallback.get("reason", "")).strip()
    sim_to_real_impact = str(payload.get("sim_to_real_impact", "") or fallback.get("sim_to_real_impact", "supporting")).strip().lower()
    change_risk = str(payload.get("change_risk", "") or fallback.get("change_risk", "medium")).strip().lower()

    guardrails_raw = payload.get("llm_guardrails", [])
    tests_raw = payload.get("primary_tests", [])
    llm_guardrails = [str(item).strip() for item in list(guardrails_raw or []) if str(item).strip()]
    primary_tests = [str(item).strip() for item in list(tests_raw or []) if str(item).strip()]

    return {
        "role": role or str(fallback.get("role", "General supporting module")),
        "reason": reason or str(fallback.get("reason", "")),
        "sim_to_real_impact": sim_to_real_impact or "supporting",
        "change_risk": change_risk or "medium",
        "llm_guardrails": llm_guardrails,
        "primary_tests": primary_tests,
    }


def load_intent_registry(path: Path) -> Dict[str, object]:
    """Load intent registry."""
    fallback = default_intent_entry()
    registry: Dict[str, object] = {
        "loaded": False,
        "default_intent": dict(fallback),
        "namespace_intents": [],
        "module_overrides": {},
    }

    if not path.exists():
        return registry

    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return registry

    if not isinstance(payload, dict):
        return registry

    default_intent = _normalized_intent_entry(payload.get("default_intent", {}), fallback)

    namespace_intents: List[Dict[str, object]] = []
    for row in list(payload.get("namespace_intents", []) or []):
        if not isinstance(row, dict):
            continue
        pattern = str(row.get("pattern", "") or "").strip()
        if not pattern:
            continue
        namespace_intents.append({
            "pattern": pattern,
            "intent": _normalized_intent_entry(row, default_intent),
        })

    module_overrides: Dict[str, Dict[str, object]] = {}
    overrides_raw = payload.get("module_overrides", {})
    if isinstance(overrides_raw, dict):
        for module_name, row in overrides_raw.items():
            module_key = str(module_name or "").strip()
            if not module_key or not isinstance(row, dict):
                continue
            module_overrides[module_key] = _normalized_intent_entry(row, default_intent)

    return {
        "loaded": True,
        "default_intent": default_intent,
        "namespace_intents": namespace_intents,
        "module_overrides": module_overrides,
    }


def resolve_module_intent(module_name: str, registry: Dict[str, object]) -> Dict[str, object]:
    """Execute resolve module intent."""
    default_intent = dict(registry.get("default_intent", default_intent_entry()))
    resolved = dict(default_intent)
    source = "default"
    source_match = ""

    for row in list(registry.get("namespace_intents", []) or []):
        if not isinstance(row, dict):
            continue
        pattern = str(row.get("pattern", "") or "")
        if not pattern:
            continue
        if fnmatch.fnmatch(module_name, pattern):
            intent = row.get("intent", {})
            if isinstance(intent, dict):
                resolved.update(intent)
            source = "namespace"
            source_match = pattern
            break

    module_overrides = registry.get("module_overrides", {})
    if isinstance(module_overrides, dict):
        override = module_overrides.get(module_name)
        if isinstance(override, dict):
            resolved.update(override)
            source = "module"
            source_match = module_name

    resolved["intent_source"] = source
    resolved["intent_source_match"] = source_match
    return resolved


def is_package_init_node(node: Dict[str, str]) -> bool:
    """Check whether is package init node."""
    source_path = (node.get("path") or "").replace("\\", "/")
    return source_path.endswith("/__init__.py")


def write_module_note(
    note_path: Path,
    module_name: str,
    node: Dict[str, str],
    outgoing: List[Dict[str, str]],
    incoming: List[Dict[str, str]],
    notes_root: Path,
    generated_at: str,
    intent: Dict[str, object],
) -> None:
    """Execute write module note."""
    note_path.parent.mkdir(parents=True, exist_ok=True)

    intent_source = str(intent.get("intent_source", "default") or "default")
    intent_source_match = str(intent.get("intent_source_match", "") or "")
    intent_source_label = intent_source if not intent_source_match else f"{intent_source} ({intent_source_match})"

    lines = [
        "---",
        "type: code-map-module",
        f"module: {module_name}",
        f"source_path: {node.get('path', '')}",
        f"generated_at: {generated_at}",
        f"hotspot_score: {node.get('hotspot_score', '0')}",
        f"instability: {node.get('instability', '0')}",
        f"in_cycle: {node.get('in_cycle', '0')}",
        f"intent_source: {intent_source}",
        f"sim_to_real_impact: {intent.get('sim_to_real_impact', 'supporting')}",
        f"change_risk: {intent.get('change_risk', 'medium')}",
        "---",
        "",
        f"# {module_name}",
        "",
        f"- Source file: `{node.get('path', '')}`",
        f"- In degree: {node.get('in_degree', '0')}",
        f"- Out degree: {node.get('out_degree', '0')}",
        f"- Hotspot score: {node.get('hotspot_score', '0')}",
        f"- Instability: {node.get('instability', '0')}",
        "",
        "## Module Intent",
        "",
        f"- Role: {intent.get('role', '')}",
        f"- Why this module exists: {intent.get('reason', '')}",
        f"- Sim-to-real impact: {intent.get('sim_to_real_impact', 'supporting')}",
        f"- Change risk: {intent.get('change_risk', 'medium')}",
        f"- Intent source: {intent_source_label}",
        "",
        "### LLM Guardrails",
        "",
    ]

    guardrails = list(intent.get("llm_guardrails", []) or [])
    if guardrails:
        for guardrail in guardrails:
            lines.append(f"- {guardrail}")
    else:
        lines.append("- None")

    lines.extend(["", "### Primary Tests", ""])
    primary_tests = list(intent.get("primary_tests", []) or [])
    if primary_tests:
        for test_name in primary_tests:
            lines.append(f"- {test_name}")
    else:
        lines.append("- None")

    lines.extend(["", "## Imports", ""])

    if outgoing:
        for edge in sorted(outgoing, key=lambda e: safe_int(e.get("weight", "0")), reverse=True):
            target = edge["target"]
            target_note = module_note_path(notes_root, target)
            link = rel_markdown_link(note_path, target_note, target)
            symbols = edge.get("top_symbols", "")
            symbol_suffix = f"; symbols: {symbols}" if symbols else ""
            lines.append(
                "- "
                f"{link} "
                f"(weight {edge.get('weight', '0')}; imports {edge.get('import_count', '0')}; "
                f"calls {edge.get('call_count', '0')}{symbol_suffix})"
            )
    else:
        lines.append("- None")

    lines.extend(["", "## Imported By", ""])

    if incoming:
        for edge in sorted(incoming, key=lambda e: safe_int(e.get("weight", "0")), reverse=True):
            source = edge["source"]
            source_note = module_note_path(notes_root, source)
            link = rel_markdown_link(note_path, source_note, source)
            symbols = edge.get("top_symbols", "")
            symbol_suffix = f"; symbols: {symbols}" if symbols else ""
            lines.append(
                "- "
                f"{link} "
                f"(weight {edge.get('weight', '0')}; imports {edge.get('import_count', '0')}; "
                f"calls {edge.get('call_count', '0')}{symbol_suffix})"
            )
    else:
        lines.append("- None")

    note_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_index_note(
    index_path: Path,
    nodes: List[Dict[str, str]],
    edges: List[Dict[str, str]],
    notes_root: Path,
    generated_at: str,
    top_hotspots: int,
    intent_coverage: Dict[str, int],
    intent_registry_path: Path,
    intent_registry_loaded: bool,
) -> None:
    """Execute write index note."""
    index_path.parent.mkdir(parents=True, exist_ok=True)
    intent_registry_rel = Path(os.path.relpath(intent_registry_path, index_path.parent)).as_posix()

    total_nodes = len(nodes)
    total_edges = len(edges)
    cycle_nodes = sum(1 for n in nodes if safe_int(n.get("in_cycle", "0")) == 1)

    ranked = sorted(nodes, key=lambda n: safe_float(n.get("hotspot_score", "0")), reverse=True)

    lines = [
        "---",
        "type: code-map-index",
        "status: generated",
        f"updated: {generated_at[:10]}",
        "tags: [architecture, code-map, obsidian, generated]",
        "---",
        "",
        "# App Development Code Map",
        "",
        "Auto-generated module relationship notes for Obsidian graph exploration.",
        "",
        "## Snapshot",
        "",
        f"- Generated at: {generated_at}",
        f"- Modules: {total_nodes}",
        f"- Directed edges: {total_edges}",
        f"- Modules in cycles: {cycle_nodes}",
        f"- Intent registry loaded: {'yes' if intent_registry_loaded else 'no'}",
        f"- Modules with module-level intent: {intent_coverage.get('module', 0)}",
        f"- Modules with namespace-level intent: {intent_coverage.get('namespace', 0)}",
        f"- Modules using default intent: {intent_coverage.get('default', 0)}",
        "",
        "## Top Hotspots",
        "",
        "| Rank | Module | Hotspot | In | Out | Cycle |",
        "|---:|---|---:|---:|---:|---:|",
    ]

    for index, node in enumerate(ranked[: max(1, top_hotspots)], start=1):
        module_name = node["module"]
        note_path = module_note_path(notes_root, module_name)
        rel_link = note_path.relative_to(index_path.parent)
        link = f"[{module_name}]({rel_link.as_posix()})"
        lines.append(
            f"| {index} | {link} | {node.get('hotspot_score', '0')} | "
            f"{node.get('in_degree', '0')} | {node.get('out_degree', '0')} | {node.get('in_cycle', '0')} |"
        )

    lines.extend(
        [
            "",
            "## Notes",
            "",
            "- Per-module notes are generated under `60_code-map/modules/`.",
            f"- Intent registry: `{intent_registry_rel}`.",
            "- Regenerate with: `bash src/scripts/generate_obsidian_map.sh`.",
            "- Re-run after meaningful architecture changes or large refactors.",
        ]
    )

    index_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    """Run the module entrypoint."""
    args = parse_args()
    repo_root = args.repo_root.resolve()
    arch_output_dir = (repo_root / args.architecture_output_dir).resolve()
    vault_root = (repo_root / args.vault_root).resolve()
    notes_root = (vault_root / args.notes_subdir).resolve()
    index_path = (vault_root / args.index_path).resolve()
    intent_registry_path = (vault_root / args.intent_registry_path).resolve()

    if args.run_analysis:
        run_analysis(repo_root, arch_output_dir, args.roots)

    nodes_path = arch_output_dir / "nodes.csv"
    edges_path = arch_output_dir / "edges.csv"
    if not nodes_path.exists() or not edges_path.exists():
        raise FileNotFoundError(
            "Missing architecture artifacts. Run with --run-analysis or run "
            "run/architecture/codebase_analysis/analyze_codebase_graph.py first."
        )

    nodes = load_csv(nodes_path)
    edges = load_csv(edges_path)

    if not args.include_package_inits:
        nodes = [row for row in nodes if not is_package_init_node(row)]

    kept_modules = {row["module"] for row in nodes}
    edges = [
        row
        for row in edges
        if row.get("source") in kept_modules and row.get("target") in kept_modules
    ]

    if args.clean and notes_root.exists():
        shutil.rmtree(notes_root)

    notes_root.mkdir(parents=True, exist_ok=True)

    node_by_module: Dict[str, Dict[str, str]] = {row["module"]: row for row in nodes}

    outgoing_edges: Dict[str, List[Dict[str, str]]] = defaultdict(list)
    incoming_edges: Dict[str, List[Dict[str, str]]] = defaultdict(list)
    for edge in edges:
        outgoing_edges[edge["source"]].append(edge)
        incoming_edges[edge["target"]].append(edge)

    generated_at = dt.datetime.now(dt.timezone.utc).isoformat()
    intent_registry = load_intent_registry(intent_registry_path)
    intent_coverage: Counter[str] = Counter()

    for module_name, node in sorted(node_by_module.items()):
        note_path = module_note_path(notes_root, module_name)
        intent = resolve_module_intent(module_name, intent_registry)
        intent_source = str(intent.get("intent_source", "default") or "default")
        intent_coverage[intent_source] += 1
        write_module_note(
            note_path=note_path,
            module_name=module_name,
            node=node,
            outgoing=outgoing_edges.get(module_name, []),
            incoming=incoming_edges.get(module_name, []),
            notes_root=notes_root,
            generated_at=generated_at,
            intent=intent,
        )

    write_index_note(
        index_path=index_path,
        nodes=nodes,
        edges=edges,
        notes_root=notes_root,
        generated_at=generated_at,
        top_hotspots=args.top_hotspots,
        intent_coverage=dict(intent_coverage),
        intent_registry_path=intent_registry_path,
        intent_registry_loaded=bool(intent_registry.get("loaded", False)),
    )

    print("Obsidian module relationship map generated.")
    print(f"Index: {index_path}")
    print(f"Module notes root: {notes_root}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
