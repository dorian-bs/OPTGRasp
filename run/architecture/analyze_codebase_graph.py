#!/usr/bin/env python3
"""Analyze internal codebase graph and coupling metrics.

Usage:
    python run/architecture/analyze_codebase_graph.py [--repo-root PATH] [--output-dir DIR]

Role in runtime architecture:
    Parses Python files under specified roots, builds an import dependency graph,
    computes coupling metrics, and exports CSV and Mermaid artifacts.
Key collaborators:
    - `robot_grasp.config.runtime_logging.configure_runtime_logging`
    - `robot_grasp.config.runtime_logging.log_event`
Invariants and safety constraints:
    - Keep behavior deterministic for fixed inputs and fixed scenario state.
    - Keep interfaces explicit and avoid hidden compatibility shims.
"""


from __future__ import annotations

import argparse
import ast
import csv
import datetime as dt
import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Set, Tuple

import networkx as nx


DEFAULT_INPUT_ROOTS = ["src/robot_grasp", "run"]
DEFAULT_OUTPUT_DIR = ".artifacts/architecture"
DEFAULT_TOP_EDGE_COUNT = 140


def detect_repo_root() -> Path:
    """Best-effort repository root detection.

    Priority:
    1) Any parent of current working directory with project markers.
    2) Any parent of this script with project markers.
    3) Fallback to current working directory.
    """

    def has_project_markers(path: Path) -> bool:
        return (path / "pyproject.toml").exists() or (path / ".git").exists()

    seen: Set[Path] = set()
    cwd = Path.cwd().resolve()
    script_dir = Path(__file__).resolve().parent
    candidates = [cwd, *cwd.parents, script_dir, *script_dir.parents]

    for candidate in candidates:
        if candidate in seen:
            continue
        seen.add(candidate)
        if has_project_markers(candidate):
            return candidate

    return cwd


@dataclass
class CallRef:
    """Implement CallRef behavior."""
    module_hint: Optional[str]
    symbol_hint: Optional[str]


@dataclass
class FileInfo:
    """Implement FileInfo behavior."""
    path: Path
    module: str
    imported_modules: Counter = field(default_factory=Counter)
    imported_symbols: Dict[str, Tuple[str, str]] = field(default_factory=dict)
    imported_alias_modules: Dict[str, str] = field(default_factory=dict)
    local_functions: Set[str] = field(default_factory=set)
    calls: List[CallRef] = field(default_factory=list)


@dataclass
class EdgeStats:
    """Implement EdgeStats behavior."""
    import_count: int = 0
    call_count: int = 0
    called_symbols: Counter = field(default_factory=Counter)

    @property
    def weight(self) -> int:
        """Execute weight."""
        return self.import_count + self.call_count


def parse_args() -> argparse.Namespace:
    """Parse args."""
    parser = argparse.ArgumentParser(description="Analyze internal codebase graph and coupling metrics")
    parser.add_argument(
        "--repo-root",
        type=Path,
        default=detect_repo_root(),
        help="Repository root path (default: auto-detected from cwd/script parents)",
    )
    parser.add_argument(
        "--roots",
        nargs="+",
        default=DEFAULT_INPUT_ROOTS,
        help="Input roots to analyze (default: src/robot_grasp run)",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path(DEFAULT_OUTPUT_DIR),
        help="Output directory for generated graph artifacts",
    )
    parser.add_argument(
        "--top-edges",
        type=int,
        default=DEFAULT_TOP_EDGE_COUNT,
        help="Top weighted edges to include in Mermaid output",
    )
    return parser.parse_args()


def iter_python_files(repo_root: Path, roots: Iterable[str]) -> List[Path]:
    """Execute iter python files."""
    files: List[Path] = []
    for root_rel in roots:
        root = (repo_root / root_rel).resolve()
        if not root.exists():
            continue
        for path in root.rglob("*.py"):
            if any(part in {".venv", "__pycache__", ".git", ".mypy_cache", ".pytest_cache"} for part in path.parts):
                continue
            files.append(path)
    return sorted(set(files))


def module_from_path(repo_root: Path, path: Path) -> str:
    """Execute module from path."""
    rel = path.resolve().relative_to(repo_root.resolve())
    rel_no_suffix = rel.with_suffix("")
    module = rel_no_suffix.as_posix().replace("/", ".")
    if module.startswith("src."):
        module = module[len("src.") :]
    if module.endswith(".__init__"):
        module = module[: -len(".__init__")]
    return module


def resolve_relative_module(
    current_module: str,
    imported_module: Optional[str],
    level: int,
    *,
    is_package_module: bool = False,
) -> Optional[str]:
    """Execute resolve relative module."""
    if level == 0:
        return imported_module

    if not current_module:
        return imported_module

    parts = current_module.split(".")
    # For package __init__.py modules, a single leading dot refers to the
    # package itself (not its parent), so the effective trim depth is level-1.
    trim = max(0, level - 1) if is_package_module else level
    if len(parts) <= trim:
        base = []
    else:
        base = parts if trim == 0 else parts[:-trim]

    if imported_module:
        return ".".join(base + imported_module.split("."))
    return ".".join(base) if base else None


def attr_chain(node: ast.AST) -> Optional[List[str]]:
    """Execute attr chain."""
    chain: List[str] = []
    cur = node
    while isinstance(cur, ast.Attribute):
        chain.append(cur.attr)
        cur = cur.value

    if isinstance(cur, ast.Name):
        chain.append(cur.id)
        chain.reverse()
        return chain

    return None


def parse_file(repo_root: Path, path: Path) -> FileInfo:
    """Parse file."""
    module = module_from_path(repo_root, path)
    info = FileInfo(path=path, module=module)
    is_package_module = path.name == "__init__.py"

    try:
        source = path.read_text(encoding="utf-8")
        tree = ast.parse(source)
    except (OSError, SyntaxError, UnicodeDecodeError):
        return info

    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            info.local_functions.add(node.name)

        if isinstance(node, ast.Import):
            for alias in node.names:
                imported = alias.name
                bind_name = alias.asname or alias.name.split(".")[0]
                info.imported_alias_modules[bind_name] = imported
                info.imported_modules[imported] += 1

        if isinstance(node, ast.ImportFrom):
            base_module = resolve_relative_module(
                module,
                node.module,
                node.level,
                is_package_module=is_package_module,
            )
            if not base_module:
                continue
            for alias in node.names:
                if alias.name == "*":
                    continue
                bind_name = alias.asname or alias.name
                info.imported_symbols[bind_name] = (base_module, alias.name)
                info.imported_modules[base_module] += 1

    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue

        call_mod: Optional[str] = None
        call_symbol: Optional[str] = None

        if isinstance(node.func, ast.Name):
            name = node.func.id
            if name in info.imported_symbols:
                call_mod, call_symbol = info.imported_symbols[name]
            elif name in info.imported_alias_modules:
                call_mod = info.imported_alias_modules[name]
                call_symbol = None
            else:
                continue

        elif isinstance(node.func, ast.Attribute):
            chain = attr_chain(node.func)
            if not chain:
                continue
            root = chain[0]
            if root in info.imported_alias_modules:
                call_mod = info.imported_alias_modules[root]
                if len(chain) > 2:
                    call_mod = f"{call_mod}.{'.'.join(chain[1:-1])}"
                call_symbol = chain[-1]
            elif root in info.imported_symbols:
                # Best effort for imported class/module aliases with member access.
                base_mod, imported_name = info.imported_symbols[root]
                call_mod = f"{base_mod}.{imported_name}"
                call_symbol = chain[-1]
            else:
                continue

        if call_mod:
            info.calls.append(CallRef(module_hint=call_mod, symbol_hint=call_symbol))

    return info


def resolve_internal_module(candidate: str, module_to_file: Dict[str, Path]) -> Optional[str]:
    """Execute resolve internal module."""
    if not candidate:
        return None
    mod = candidate
    while mod:
        if mod in module_to_file:
            return mod
        if "." not in mod:
            break
        mod = mod.rsplit(".", 1)[0]
    return None


def safe_norm(value: float, max_value: float) -> float:
    """Execute safe norm."""
    if max_value <= 0.0:
        return 0.0
    return value / max_value


def mermaid_id(module_name: str) -> str:
    """Execute mermaid id."""
    return re.sub(r"[^a-zA-Z0-9_]", "_", module_name)


def compact_label(module_name: str, max_len: int = 42) -> str:
    """Execute compact label."""
    if len(module_name) <= max_len:
        return module_name
    return "..." + module_name[-(max_len - 3) :]


def write_csv_rows(path: Path, rows: List[Dict[str, object]], fieldnames: List[str]) -> None:
    """Execute write csv rows."""
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def format_ratio(value: float) -> str:
    """Execute format ratio."""
    return f"{value:.3f}"


def main() -> int:
    """Run the module entrypoint."""
    args = parse_args()
    repo_root = args.repo_root.resolve()
    output_dir = (repo_root / args.output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    py_files = iter_python_files(repo_root, args.roots)
    if not py_files:
        print("No Python files found under selected roots.")
        return 1

    infos = [parse_file(repo_root, path) for path in py_files]
    module_to_file: Dict[str, Path] = {info.module: info.path for info in infos}

    edges: Dict[Tuple[str, str], EdgeStats] = defaultdict(EdgeStats)

    for info in infos:
        src = info.module

        for imported_module, count in info.imported_modules.items():
            target = resolve_internal_module(imported_module, module_to_file)
            if target and target != src:
                edges[(src, target)].import_count += count

        for call in info.calls:
            if not call.module_hint:
                continue
            target = resolve_internal_module(call.module_hint, module_to_file)
            if target and target != src:
                edge = edges[(src, target)]
                edge.call_count += 1
                if call.symbol_hint:
                    edge.called_symbols[call.symbol_hint] += 1

    g = nx.DiGraph()
    for info in infos:
        rel_path = info.path.resolve().relative_to(repo_root)
        g.add_node(info.module, path=rel_path.as_posix())

    for (src, dst), stats in edges.items():
        if stats.weight <= 0:
            continue
        g.add_edge(
            src,
            dst,
            import_count=stats.import_count,
            call_count=stats.call_count,
            weight=stats.weight,
            top_symbols=";".join(sym for sym, _ in stats.called_symbols.most_common(8)),
        )

    n_nodes = g.number_of_nodes()
    n_edges = g.number_of_edges()

    if n_nodes:
        betweenness = nx.betweenness_centrality(g, weight="weight", normalized=True)
        pagerank = nx.pagerank(g, weight="weight")
    else:
        betweenness = {}
        pagerank = {}

    sccs = [sorted(component) for component in nx.strongly_connected_components(g) if len(component) > 1]
    sccs.sort(key=len, reverse=True)
    cycle_nodes: Set[str] = {node for component in sccs for node in component}

    in_degrees = dict(g.in_degree())
    out_degrees = dict(g.out_degree())
    in_weighted = dict(g.in_degree(weight="weight"))
    out_weighted = dict(g.out_degree(weight="weight"))

    max_in = max(in_degrees.values(), default=0)
    max_out = max(out_degrees.values(), default=0)
    max_bet = max(betweenness.values(), default=0.0)

    node_rows: List[Dict[str, object]] = []
    node_payload: List[Dict[str, object]] = []

    for node in sorted(g.nodes()):
        in_d = in_degrees.get(node, 0)
        out_d = out_degrees.get(node, 0)
        in_w = in_weighted.get(node, 0.0)
        out_w = out_weighted.get(node, 0.0)
        bet = betweenness.get(node, 0.0)
        pr = pagerank.get(node, 0.0)

        ca = float(in_d)
        ce = float(out_d)
        instability = ce / (ca + ce) if (ca + ce) > 0 else 0.0

        hotspot_score = (
            0.45 * safe_norm(bet, max_bet)
            + 0.25 * safe_norm(float(out_d), float(max_out))
            + 0.20 * safe_norm(float(in_d), float(max_in))
            + 0.10 * instability
        )
        if node in cycle_nodes:
            hotspot_score += 0.05

        path = g.nodes[node].get("path", "")

        row = {
            "module": node,
            "path": path,
            "in_degree": in_d,
            "out_degree": out_d,
            "in_weighted": f"{in_w:.3f}",
            "out_weighted": f"{out_w:.3f}",
            "betweenness": f"{bet:.6f}",
            "pagerank": f"{pr:.6f}",
            "instability": f"{instability:.6f}",
            "in_cycle": int(node in cycle_nodes),
            "hotspot_score": f"{hotspot_score:.6f}",
        }
        node_rows.append(row)

        node_payload.append(
            {
                "module": node,
                "path": path,
                "in_degree": in_d,
                "out_degree": out_d,
                "in_weighted": in_w,
                "out_weighted": out_w,
                "betweenness": bet,
                "pagerank": pr,
                "instability": instability,
                "in_cycle": node in cycle_nodes,
                "hotspot_score": hotspot_score,
            }
        )

    edge_rows: List[Dict[str, object]] = []
    edge_payload: List[Dict[str, object]] = []
    for (src, dst), stats in sorted(edges.items(), key=lambda item: item[1].weight, reverse=True):
        top_symbols = ";".join(symbol for symbol, _ in stats.called_symbols.most_common(8))
        row = {
            "source": src,
            "target": dst,
            "import_count": stats.import_count,
            "call_count": stats.call_count,
            "weight": stats.weight,
            "top_symbols": top_symbols,
        }
        edge_rows.append(row)
        edge_payload.append(row)

    node_rows.sort(key=lambda row: float(row["hotspot_score"]), reverse=True)

    community_payload: List[Dict[str, object]] = []
    inter_community_edges = 0
    modularity = None

    if n_edges > 0:
        ug = g.to_undirected()
        communities = list(nx.algorithms.community.greedy_modularity_communities(ug, weight="weight"))

        comm_by_node: Dict[str, int] = {}
        for idx, community in enumerate(communities):
            for node in community:
                comm_by_node[node] = idx

        for src, dst in g.edges():
            if comm_by_node.get(src) != comm_by_node.get(dst):
                inter_community_edges += 1

        modularity = nx.algorithms.community.modularity(ug, communities, weight="weight")

        for idx, community in enumerate(sorted(communities, key=lambda c: len(c), reverse=True), start=1):
            modules = sorted(community)
            community_payload.append(
                {
                    "community_id": idx,
                    "size": len(modules),
                    "modules": modules,
                }
            )

    write_csv_rows(
        output_dir / "nodes.csv",
        node_rows,
        [
            "module",
            "path",
            "in_degree",
            "out_degree",
            "in_weighted",
            "out_weighted",
            "betweenness",
            "pagerank",
            "instability",
            "in_cycle",
            "hotspot_score",
        ],
    )

    write_csv_rows(
        output_dir / "edges.csv",
        edge_rows,
        ["source", "target", "import_count", "call_count", "weight", "top_symbols"],
    )

    graphml_path = output_dir / "codebase_graph.graphml"
    nx.write_graphml(g, graphml_path)

    top_edges = sorted(g.edges(data=True), key=lambda e: e[2].get("weight", 1), reverse=True)[: max(1, args.top_edges)]
    mermaid_lines = ["graph LR"]
    for src, dst, data in top_edges:
        src_id = mermaid_id(src)
        dst_id = mermaid_id(dst)
        src_label = compact_label(src)
        dst_label = compact_label(dst)
        edge_label = f"i:{data.get('import_count', 0)} c:{data.get('call_count', 0)}"
        mermaid_lines.append(f"    {src_id}[\"{src_label}\"] -->|\"{edge_label}\"| {dst_id}[\"{dst_label}\"]")

    (output_dir / "codebase_graph.mmd").write_text("\n".join(mermaid_lines) + "\n", encoding="utf-8")

    now = dt.datetime.now(dt.timezone.utc).isoformat()
    payload = {
        "generated_at_utc": now,
        "repo_root": str(repo_root),
        "input_roots": list(args.roots),
        "summary": {
            "node_count": n_nodes,
            "edge_count": n_edges,
            "cycle_count": len(sccs),
            "cycle_node_count": len(cycle_nodes),
            "inter_community_edges": inter_community_edges,
            "modularity": modularity,
        },
        "nodes": node_payload,
        "edges": edge_payload,
        "strongly_connected_components": sccs,
        "communities": community_payload,
    }
    (output_dir / "analysis_payload.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")

    hotspots = node_rows[:12]
    largest_cycles = sccs[:8]

    report_lines = [
        "# Codebase Interconnection Report",
        "",
        f"Generated (UTC): {now}",
        "",
        "## Scope",
        "",
        f"- Repository root: `{repo_root}`",
        f"- Input roots: `{', '.join(args.roots)}`",
        "",
        "## Summary",
        "",
        f"- Modules analyzed: **{n_nodes}**",
        f"- Internal directed edges: **{n_edges}**",
        f"- Cyclic components (size > 1): **{len(sccs)}**",
        f"- Modules in cycles: **{len(cycle_nodes)}**",
        f"- Inter-community edges: **{inter_community_edges}**",
        f"- Community modularity: **{format_ratio(modularity)}**" if modularity is not None else "- Community modularity: **n/a**",
        "",
        "## Hotspot Modules (Highest Change-Amplification Risk)",
        "",
        "| Rank | Module | In | Out | Betweenness | Instability | In Cycle | Hotspot Score |",
        "|---:|---|---:|---:|---:|---:|---:|---:|",
    ]

    for idx, row in enumerate(hotspots, start=1):
        report_lines.append(
            "| "
            f"{idx} | {row['module']} | {row['in_degree']} | {row['out_degree']} | "
            f"{float(row['betweenness']):.4f} | {float(row['instability']):.3f} | "
            f"{row['in_cycle']} | {float(row['hotspot_score']):.4f} |"
        )

    report_lines.extend(
        [
            "",
            "## Strongly Connected Components (Cycles)",
            "",
        ]
    )

    if largest_cycles:
        for idx, cycle in enumerate(largest_cycles, start=1):
            preview = ", ".join(cycle[:10])
            suffix = " ..." if len(cycle) > 10 else ""
            report_lines.append(f"- Cycle {idx} (size {len(cycle)}): {preview}{suffix}")
    else:
        report_lines.append("- No multi-module cycles detected.")

    report_lines.extend(
        [
            "",
            "## Suggested Refactor Priorities",
            "",
            "1. Start with modules that are both high-betweenness and high out-degree; these propagate changes across the graph.",
            "2. Break cycles before reorganizing APIs so dependency direction becomes enforceable.",
            "3. Move cross-domain orchestration into thin integration layers, leaving domain modules inward-facing.",
            "4. Re-run this analysis after each refactor batch and track hotspot score reduction.",
            "",
            "## Generated Artifacts",
            "",
            "- `nodes.csv`: Node metrics table",
            "- `edges.csv`: Edge weights and call symbol hints",
            "- `codebase_graph.graphml`: Import into Gephi/Cytoscape",
            "- `codebase_graph.mmd`: Mermaid graph for markdown rendering",
            "- `analysis_payload.json`: Full machine-readable graph + metrics",
        ]
    )

    (output_dir / "architecture_report.md").write_text("\n".join(report_lines) + "\n", encoding="utf-8")

    print("Architecture graph analysis completed.")
    print(f"Modules: {n_nodes}, edges: {n_edges}, cycles: {len(sccs)}")
    print(f"Outputs written to: {output_dir}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
