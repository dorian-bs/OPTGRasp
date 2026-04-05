---
type: prompt
status: active
updated: 2026-04-05
tags: [prompt, meta-optimization, cli, validation, integration, export]
decision: 6A
---

# Prompt 6A — CLI Runner + Result Export + Validation

## Prompt Text

You are executing meta-optimization auto-tuning batch 6A — the final integration
and validation prompt.

Objective:
- Build the end-to-end CLI entrypoint for meta-optimization.
- Implement result export in formats compatible with headless runner and UI.
- Run full integration validation across available robot XMLs.
- Add the Optuna dependency to project requirements.
- Update documentation and module intent registry.

Mandatory context:
- Read docs/reference/20_programs/meta-optimization-auto-tuning-pack-2026-04-05/shared-context.md first.
- Read the 1A-5A prompts and verify ALL their deliverables exist.
- Read run/optimization/run_headless_optimization.py for CLI pattern reference.
- Read pyproject.toml and requirements.txt for dependency management.

Primary scope:
- `run/optimization/run_meta_optimization.py` (NEW — CLI entrypoint)
- `src/robot_grasp/optimization/meta/export.py` (NEW)
- `pyproject.toml` and `requirements.txt` (add optuna dependency)
- `docs/reference/60_code-map/module-intent-registry.json` (add meta module)
- `docs/simulator-usage/optimization-and-validation.md` (add meta-optimization section)
- `src/tests/test_meta_optimization_determinism.py` (NEW)
- `src/tests/test_meta_optimization_integration.py` (NEW)

## Implementation Plan

### Step 1: Create `run/optimization/run_meta_optimization.py`

```python
"""Meta-optimization CLI: automatically tune evolution strategy hyperparameters.

Usage:
    # Tune HPs for a single robot XML
    python run/optimization/run_meta_optimization.py \
        --xml pincer/two_finger/scene.xml \
        --trials 50 \
        --seeds 3 \
        --tier 1

    # Tune with warm-start from profile database
    python run/optimization/run_meta_optimization.py \
        --xml robotiq_2f85/scene.xml \
        --trials 50 \
        --warm-start \
        --profile-dir data/plots/optimization/meta_profiles

    # Tune all supported XMLs and save profiles
    python run/optimization/run_meta_optimization.py \
        --all-xml \
        --trials 30 \
        --warm-start \
        --save-profiles

    # Resume an interrupted study
    python run/optimization/run_meta_optimization.py \
        --xml pincer/two_finger/scene.xml \
        --resume \
        --study-db data/plots/optimization/meta_studies/study.db

    # Quick mode: fewer trials, reduced inner-loop generations
    python run/optimization/run_meta_optimization.py \
        --xml pincer/two_finger/scene.xml \
        --quick
"""

import argparse
import sys
from pathlib import Path

# Add project root to path
_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(_ROOT / "src"))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Meta-optimize evolution strategy hyperparameters for robot configurations.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    # Robot selection
    robot_group = parser.add_mutually_exclusive_group(required=True)
    robot_group.add_argument(
        "--xml", type=str, action="append", default=[],
        help="Robot XML path(s) relative to data/assets/. Can be repeated.",
    )
    robot_group.add_argument(
        "--all-xml", action="store_true",
        help="Meta-optimize all supported robot XMLs.",
    )

    # Meta-optimization budget
    parser.add_argument(
        "--trials", type=int, default=50,
        help="Number of meta-optimization trials per XML (default: 50).",
    )
    parser.add_argument(
        "--seeds", type=int, default=3,
        help="Number of inner-loop seeds per trial (default: 3).",
    )
    parser.add_argument(
        "--inner-generations", type=int, default=40,
        help="Inner-loop generation budget (default: 40).",
    )
    parser.add_argument(
        "--tier", type=int, choices=[1, 2, 3], default=1,
        help="Search space tier: 1=high-impact, 2=+medium, 3=all (default: 1).",
    )
    parser.add_argument(
        "--quick", action="store_true",
        help="Quick mode: 15 trials, 2 seeds, 20 inner generations, tier 1.",
    )

    # Meta-optimization control
    parser.add_argument(
        "--meta-seed", type=int, default=42,
        help="Meta-optimization random seed for reproducibility (default: 42).",
    )
    parser.add_argument(
        "--timeout", type=float, default=None,
        help="Wall-time budget in seconds. None = no limit.",
    )

    # Transfer learning
    parser.add_argument(
        "--warm-start", action="store_true",
        help="Use prior profiles for warm-start transfer.",
    )
    parser.add_argument(
        "--profile-dir", type=str,
        default="data/plots/optimization/meta_profiles",
        help="Directory for robot HP profiles.",
    )
    parser.add_argument(
        "--save-profiles", action="store_true",
        help="Save tuned HP profiles to profile database.",
    )

    # Resume support
    parser.add_argument(
        "--resume", action="store_true",
        help="Resume from existing study database.",
    )
    parser.add_argument(
        "--study-db", type=str,
        default="data/plots/optimization/meta_studies/meta_study.db",
        help="SQLite study database path.",
    )

    # Output
    parser.add_argument(
        "--output-dir", type=str,
        default="data/plots/optimization/meta_results",
        help="Output directory for results and reports.",
    )
    parser.add_argument(
        "--result-prefix", type=str, default="",
        help="Prefix for result file names.",
    )

    # Scenarios
    parser.add_argument(
        "--scenarios", type=str, default=None,
        help="Comma-separated scenario IDs for inner-loop evaluation.",
    )

    return parser.parse_args()


def main() -> None:
    args = parse_args()

    # Apply quick mode defaults
    if args.quick:
        args.trials = min(args.trials, 15)
        args.seeds = min(args.seeds, 2)
        args.inner_generations = min(args.inner_generations, 20)
        args.tier = 1

    from robot_grasp.optimization.meta import MetaOptimizer, MetaConfig, ProfileDatabase
    from robot_grasp.config.runtime_logging import configure_runtime_logging, log_event

    configure_runtime_logging()

    # Build meta config
    meta_config = MetaConfig(
        n_trials=args.trials,
        n_seeds=args.seeds,
        base_seed=args.meta_seed,
        meta_seed=args.meta_seed,
        inner_generations=args.inner_generations,
        timeout_s=args.timeout,
        search_tier=args.tier,
        inner_scenarios=(
            args.scenarios.split(",") if args.scenarios else None
        ),
    )

    # Resolve XML list
    xml_list = resolve_xml_list(args)

    # Load profile database if warm-starting
    profile_db = None
    if args.warm_start or args.save_profiles:
        profile_db = ProfileDatabase(args.profile_dir)

    # Run meta-optimization for each XML
    results = []
    for xml_path in xml_list:
        log_event("meta_optimization_start", xml=xml_path, trials=args.trials)

        study_name = f"meta_{Path(xml_path).stem}_{args.meta_seed}"
        optimizer = MetaOptimizer(
            xml_path=xml_path,
            meta_config=meta_config,
            study_name=study_name,
            storage_path=args.study_db,
            profile_db=profile_db if args.warm_start else None,
        )

        result = optimizer.optimize(
            n_trials=args.trials,
            timeout_s=args.timeout,
        )

        # Export results
        export_result(result, xml_path, args)

        # Save profile
        if args.save_profiles and profile_db is not None:
            save_profile_from_result(profile_db, result, xml_path)

        results.append({"xml": xml_path, "best_score": result.best_meta_score})
        log_event("meta_optimization_complete", xml=xml_path, **results[-1])

    # Print summary
    print("\n=== Meta-Optimization Summary ===")
    for r in results:
        print(f"  {r['xml']}: best_meta_score = {r['best_score']:.4f}")


def resolve_xml_list(args) -> list[str]:
    """Resolve XML paths from CLI arguments."""
    if args.all_xml:
        from robot_grasp.config.paths import ASSETS_DIR
        return sorted(
            str(p.relative_to(ASSETS_DIR))
            for p in Path(ASSETS_DIR).rglob("scene.xml")
        )
    return args.xml


def export_result(result, xml_path: str, args) -> None:
    """Export meta-optimization result to JSON config file."""
    from robot_grasp.optimization.meta.export import export_as_config
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    prefix = f"{args.result_prefix}_" if args.result_prefix else ""
    stem = Path(xml_path).stem
    config_path = output_dir / f"{prefix}{stem}_optimized_hparams.json"
    export_as_config(result, xml_path, config_path)
    print(f"  Exported config: {config_path}")


def save_profile_from_result(profile_db, result, xml_path: str) -> None:
    """Save result as a robot profile for future warm-start."""
    from robot_grasp.optimization.meta.profiles import RobotProfile
    from robot_grasp.optimization.meta.transfer import extract_robot_features
    import datetime

    features = extract_robot_features(xml_path)
    profile = RobotProfile(
        xml_path=xml_path,
        robot_features=features,
        best_hparams=result.best_hparams,
        meta_score=result.best_meta_score,
        n_trials=result.n_trials_completed,
        study_name=result.study_name,
        meta_optimization_date=datetime.date.today().isoformat(),
    )
    path = profile_db.save_profile(profile)
    print(f"  Saved profile: {path}")


if __name__ == "__main__":
    main()
```

### Step 2: Create `src/robot_grasp/optimization/meta/export.py`

```python
"""Export utilities for meta-optimization results.

Converts meta-optimization results into formats compatible with
the headless runner and UI optimization preferences.

Collaborators:
    meta.optimizer — provides MetaOptimizationResult
    optimization.headless_runner — consumes exported configs
    ui.dashboard.analysis.optimization — consumes optimization preferences
"""

import json
from pathlib import Path


def export_as_config(
    result: "MetaOptimizationResult",
    xml_path: str,
    output_path: str | Path,
) -> None:
    """Export best HP configuration as a headless runner config JSON.

    The output file can be used directly with:
        python run/optimization/run_headless_optimization.py --config <output_path>

    Includes meta-optimization metadata in a separate key that the
    headless runner ignores but is useful for traceability.
    """
    config = {
        "_meta_optimization_metadata": {
            "xml_path": xml_path,
            "best_meta_score": result.best_meta_score,
            "n_trials": result.n_trials_completed,
            "study_name": result.study_name,
        },
        **result.best_hparams,
    }
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(config, indent=2, default=str))


def export_study_report(
    result: "MetaOptimizationResult",
    output_dir: str | Path,
) -> Path:
    """Export a comprehensive study report as JSON.

    Includes:
    - Best parameters and meta-score
    - All trial summaries
    - Parameter importance rankings
    - Convergence analysis
    """
    ...
```

### Step 3: Add Optuna dependency

Update `requirements.txt`:
```
optuna>=3.5
```

Update `pyproject.toml` to add `optuna>=3.5` to the appropriate dependency list.

### Step 4: Update module intent registry

Add to `docs/reference/60_code-map/module-intent-registry.json`:

```json
{
    "pattern": "robot_grasp.optimization.meta.*",
    "role": "Meta-optimization for automatic ES hyperparameter tuning",
    "reason": "Wraps inner-loop optimization with Bayesian outer loop to discover robot-specific HP configurations.",
    "sim_to_real_impact": "high",
    "change_risk": "low",
    "llm_guardrails": [
        "Do not modify inner-loop optimization behavior from this module.",
        "Keep meta-optimization deterministic under fixed meta-seed.",
        "Preserve compatibility with headless runner config format."
    ],
    "primary_tests": [
        "src/tests/test_meta_optimization_harness.py",
        "src/tests/test_meta_optimization_scoring.py",
        "src/tests/test_meta_optimization_determinism.py"
    ]
}
```

### Step 5: Update optimization documentation

Add a "Meta-Optimization" section to `docs/simulator-usage/optimization-and-validation.md`:

```markdown
## Meta-Optimization (Automatic HP Tuning)

Entrypoint: `run/optimization/run_meta_optimization.py`

Purpose:
- Automatically discover optimal evolution strategy hyperparameters
  for a specific robot configuration.
- Eliminate manual HP tuning workflow.
- Build a profile database for cross-robot HP transfer.

### Quick Start

```bash
# Basic: tune HPs for one robot (takes ~3-7 hours with defaults)
python run/optimization/run_meta_optimization.py \
  --xml pincer/two_finger/scene.xml

# Quick validation mode (~30-60 minutes)
python run/optimization/run_meta_optimization.py \
  --xml pincer/two_finger/scene.xml --quick

# Use tuned HPs in a regular optimization run
python run/optimization/run_headless_optimization.py \
  --config data/plots/optimization/meta_results/scene_optimized_hparams.json \
  --xml pincer/two_finger/scene.xml
```

### How It Works

The meta-optimizer runs a Bayesian optimization loop (Optuna/TPE) where each
trial evaluates a candidate HP configuration by running the full inner-loop
evolution strategy and measuring convergence quality.

See `docs/reference/20_programs/meta-optimization-auto-tuning-pack-2026-04-05/`
for the full technical specification.
```

### Step 6: Integration Tests

`src/tests/test_meta_optimization_determinism.py`:
1. `test_meta_seed_reproducibility` — same meta-seed produces identical HP recommendations (mocked inner loop)
2. `test_resume_from_sqlite` — interrupted study resumes correctly
3. `test_export_config_loadable` — exported config passes headless runner validation

`src/tests/test_meta_optimization_integration.py`:
1. `test_cli_help_exits_cleanly` — `--help` exits 0
2. `test_cli_quick_mode_defaults` — quick mode sets correct defaults
3. `test_end_to_end_mocked` — full pipeline with mocked inner loop produces output

## Full Validation Gate

Run ALL meta-optimization tests:
```bash
python -m pytest src/tests/test_meta_optimization_*.py -v
```

Run inner-loop correctness (must be unchanged):
```bash
python -m pytest \
  src/tests/test_optimization_event_driven_eval.py \
  src/tests/test_optimization_fitness_components.py \
  src/tests/test_optimization_scale_normalization.py \
  src/tests/test_optimization_scenario_sampling.py -q
```

Run controller safety (must be unchanged):
```bash
python -m pytest \
  src/tests/test_mpc_controller.py \
  src/tests/test_pid_controller.py \
  src/tests/test_controller_lifecycle_mpc_horizon_refresh.py \
  src/tests/test_runtime_sample_queue.py -q
```

## Deliverables

1. `run/optimization/run_meta_optimization.py`
2. `src/robot_grasp/optimization/meta/export.py`
3. Updated `requirements.txt` and `pyproject.toml`
4. Updated `docs/reference/60_code-map/module-intent-registry.json`
5. Updated `docs/simulator-usage/optimization-and-validation.md`
6. `src/tests/test_meta_optimization_determinism.py`
7. `src/tests/test_meta_optimization_integration.py`

## Final Checkpoint Summary Format

Report:
- Complete file inventory with line counts.
- Full test results across all test suites.
- Meta-optimization module structure diagram.
- Any known limitations or future work items.
- Confirmation that inner-loop behavior is unmodified.
