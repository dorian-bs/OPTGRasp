"""Compatibility flamegraph entrypoint delegating to `profile_unified`.

Role in runtime architecture:
    Preserves the legacy `generate_flamegraph_report.py` command surface while
    using the canonical unified profiler implementation.
Key collaborators:
    - `run.architecture.profile_unified.main`
Invariants and safety constraints:
    - Generate deterministic artifact bundles under one output directory.
    - Keep cProfile/pyinstrument toggles explicit.
"""

from __future__ import annotations

import argparse
import sys

import profile_unified as unified


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate runtime flamegraph and stage-report artifacts via the unified profiler."
    )
    parser.add_argument("--xml", type=str, default="", help="XML relative path under data/assets.")
    parser.add_argument("--duration", type=float, default=10.0)
    parser.add_argument("--warmup", type=float, default=3.0)
    parser.add_argument("--controller", type=str, default="PID", help="PID or MPC")
    parser.add_argument("--controller-rate-hz", type=float, default=0.0)
    parser.add_argument("--fidelity-profile", type=str, default="")
    parser.add_argument("--output-dir", type=str, default="")
    parser.add_argument("--tag", type=str, default="")
    parser.add_argument("--skip-cprofile", action="store_true")
    parser.add_argument("--skip-pyinstrument", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = parse_args()

    forwarded = [
        "profile_unified.py",
        "--suite",
        "headless",
        "--duration",
        str(float(args.duration)),
        "--warmup",
        str(float(args.warmup)),
        "--controller",
        str(args.controller),
        "--controller-rate-hz",
        str(float(args.controller_rate_hz)),
    ]
    if str(args.xml or "").strip():
        forwarded.extend(["--xml", str(args.xml).strip()])
    if str(args.fidelity_profile or "").strip():
        forwarded.extend(["--fidelity-profile", str(args.fidelity_profile).strip()])
    if str(args.output_dir or "").strip():
        forwarded.extend(["--output-dir", str(args.output_dir).strip()])
    if str(args.tag or "").strip():
        forwarded.extend(["--tag", str(args.tag).strip()])
    if bool(args.skip_cprofile):
        forwarded.append("--skip-cprofile")
    if bool(args.skip_pyinstrument):
        forwarded.append("--skip-pyinstrument")

    print("[flamegraph] delegating to profile_unified.py --suite headless")

    old_argv = list(sys.argv)
    sys.argv = forwarded
    try:
        return int(unified.main())
    finally:
        sys.argv = old_argv


if __name__ == "__main__":
    raise SystemExit(main())
