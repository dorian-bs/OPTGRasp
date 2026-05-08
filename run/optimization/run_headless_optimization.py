"""Run headless robot grasp optimization from exported configuration.

Usage:
    python run/optimization/run_headless_optimization.py --config config.json [--xml path.xml]

Role in runtime architecture:
    Executes CMA-ES optimization batches without the UI, using configuration
    exported from the dashboard optimization tab.
Key collaborators:
    - `robot_grasp.optimization.headless_runner.discover_optimizable_xmls`
    - `robot_grasp.optimization.headless_runner.run_headless_optimization_batch`
    - `robot_grasp.config.runtime_logging.configure_runtime_logging`
    - `robot_grasp.config.runtime_logging.log_event`
Invariants and safety constraints:
    - Keep behavior deterministic for fixed inputs and fixed scenario state.
    - Keep interfaces explicit and avoid hidden compatibility shims.
"""


import argparse
import json
import logging
import sys
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
SRC_DIR = ROOT_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from robot_grasp.optimization.headless_runner import discover_optimizable_xmls, run_headless_optimization_batch
from robot_grasp.config.paths import ensure_dirs
from robot_grasp.config.runtime_logging import configure_runtime_logging, log_event


logger = logging.getLogger(__name__)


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
    """Run the module entrypoint."""
    ensure_dirs()
    configure_runtime_logging(component="headless_optimization")
    args = _parse_args()
    log_event(
        logger,
        logging.INFO,
        "headless_optimization_entrypoint_start",
        "Starting headless optimization runner",
        config_path=str(args.config),
        requested_xml_count=int(len(args.xml or [])),
        all_xml=bool(args.all_xml),
    )
    config = _load_config(args.config)

    selected_xml = [str(x) for x in list(args.xml or []) if str(x).strip()]
    if args.all_xml:
        selected_xml = discover_optimizable_xmls()

    if not selected_xml:
        log_event(
            logger,
            logging.ERROR,
            "headless_optimization_no_xml_selected",
            "No XML selected for headless optimization run",
        )
        raise SystemExit("No XML provided. Use --xml or --all-xml.")

    results = run_headless_optimization_batch(
        config,
        selected_xml,
        result_prefix=str(args.result_prefix or ""),
        progress_file=str(args.progress_file or ""),
    )
    log_event(
        logger,
        logging.INFO,
        "headless_optimization_entrypoint_done",
        "Headless optimization run finished",
        xml_count=int(len(selected_xml)),
        result_count=int(len(results)),
    )
    sys.stdout.write(json.dumps({"results": results}, indent=2) + "\n")


if __name__ == "__main__":
    main()
