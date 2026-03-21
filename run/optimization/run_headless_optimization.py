"""Run optimization outside the UI process (headless, no plotting/rendering)."""

import argparse
import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
SRC_DIR = ROOT_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from robot_grasp.optimization.headless_runner import discover_optimizable_xmls, run_headless_optimization_batch


def _load_config(path):
    cfg_path = Path(path).resolve()
    with cfg_path.open("r", encoding="utf-8") as f:
        return json.load(f)


def _parse_args():
    parser = argparse.ArgumentParser(description="Headless robot optimization runner")
    parser.add_argument("--config", required=True, help="Path to JSON config exported from UI optimization tab")
    parser.add_argument("--xml", action="append", default=[], help="Specific XML rel path(s) under data/assets to optimize")
    parser.add_argument("--all-xml", action="store_true", help="Optimize all supported robot XMLs")
    parser.add_argument("--result-prefix", default="", help="Optional prefix for generated result names")
    parser.add_argument("--progress-file", default="", help="Optional JSON progress file path updated during optimization")
    return parser.parse_args()


def main():
    args = _parse_args()
    config = _load_config(args.config)

    selected_xml = [str(x) for x in list(args.xml or []) if str(x).strip()]
    if args.all_xml:
        selected_xml = discover_optimizable_xmls()

    if not selected_xml:
        raise SystemExit("No XML provided. Use --xml or --all-xml.")

    results = run_headless_optimization_batch(
        config,
        selected_xml,
        result_prefix=str(args.result_prefix or ""),
        progress_file=str(args.progress_file or ""),
    )
    print(json.dumps({"results": results}, indent=2))


if __name__ == "__main__":
    main()
