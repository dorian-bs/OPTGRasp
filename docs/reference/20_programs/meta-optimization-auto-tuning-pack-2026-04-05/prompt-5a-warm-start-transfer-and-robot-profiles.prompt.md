---
type: prompt
status: active
updated: 2026-04-05
tags: [prompt, meta-optimization, transfer-learning, warm-start, robot-profiles]
decision: 5A
---

# Prompt 5A — Warm-Start Transfer + Robot Profiles

## Prompt Text

You are executing meta-optimization auto-tuning batch 5A.

Objective:
- Implement cross-robot warm-start transfer so meta-optimization for a new robot
  benefits from prior runs on similar robots.
- Build a robot profile database that stores and retrieves tuned HP configurations.
- Implement similarity-based prior seeding for the Bayesian optimizer.
- Add fleet-level HP management utilities.

Mandatory context:
- Read docs/reference/20_programs/meta-optimization-auto-tuning-pack-2026-04-05/shared-context.md first.
- Read the 1A-4A prompts and verify their deliverables exist.
- Read data/assets/ directory structure to understand available robot XMLs.

Primary scope:
- `src/robot_grasp/optimization/meta/profiles.py` (NEW)
- `src/robot_grasp/optimization/meta/transfer.py` (NEW)
- Update `src/robot_grasp/optimization/meta/optimizer.py` (warm-start support)

## Problem Analysis

### Why Transfer Learning Matters

Running meta-optimization from scratch for each robot is expensive:
- 50 trials × 3 seeds × 40 generations × 8 candidates × 2s = ~6.7 hours per robot.
- With a fleet of 10 robot configurations, that is ~67 hours total.

Transfer learning can reduce this dramatically:
- If we already tuned HP for a similar compliant gripper, we can seed the new
  robot's meta-optimization with those results.
- The TPE sampler can be initialized with prior observations from related robots.
- Typically, warm-started meta-optimization converges in 15-25 trials vs 50+.

### Robot Similarity Features

To determine which prior runs are relevant, we need robot feature vectors:

| Feature | Source | Why It Matters |
|---------|--------|------------|
| Number of fingers | XML structure | More DOF → larger populations needed |
| Contact surface area | XML geometry | Larger surfaces → different material sensitivity |
| Tip compliance | Material properties | Soft tips need different CMA exploration |
| Sensor type | Sensor family | N1/A2/ideal have different noise landscapes |
| Controller type | Gene config | MPC vs PID have different HP sensitivities |
| Task type | Scenario | Squeeze-hold vs dynamic tasks need different weights |

### Profile Database Design

```
data/plots/optimization/meta_profiles/
├── profile_registry.json          # index of all tuned profiles
├── pincer_two_finger_scene.json   # per-robot tuned HP config
├── robotiq_2f85_scene.json
└── ...
```

Each profile contains:
```json
{
  "xml_path": "pincer/two_finger/scene.xml",
  "robot_features": {
    "n_fingers": 2,
    "tip_compliance": "soft",
    "sensor_families": ["ideal", "N1"],
    "controller_types": ["MPC", "PID"]
  },
  "best_hparams": { ... },
  "meta_score": -0.234,
  "n_trials": 50,
  "meta_optimization_date": "2026-04-05",
  "study_name": "meta_pincer_two_finger_20260405"
}
```

## Implementation Plan

### Step 1: Create `src/robot_grasp/optimization/meta/profiles.py`

```python
"""Robot HP profile database for meta-optimization results.

Stores and retrieves tuned HP configurations per robot XML.
Supports similarity-based lookup for warm-start transfer.

Collaborators:
    meta.transfer — uses profiles for warm-start seeding
    meta.optimizer — saves results as profiles
    config.paths — canonical profile storage location
"""

from dataclasses import dataclass, field
from pathlib import Path
import json


@dataclass
class RobotProfile:
    """Tuned HP profile for a specific robot configuration."""
    xml_path: str
    robot_features: dict
    best_hparams: dict
    meta_score: float
    n_trials: int
    study_name: str
    meta_optimization_date: str
    convergence_summary: dict | None = None


class ProfileDatabase:
    """Manages a collection of robot HP profiles.

    Storage: JSON files under data/plots/optimization/meta_profiles/.
    Thread safety: not required — used only by meta-optimization CLI.

    Lifecycle:
        1. Load existing profiles from disk.
        2. Query for similar robots.
        3. Save new profiles after meta-optimization.
    """

    def __init__(self, profile_dir: str | Path | None = None):
        ...

    def save_profile(self, profile: RobotProfile) -> Path:
        """Save a robot profile to the database."""
        ...

    def load_profile(self, xml_path: str) -> RobotProfile | None:
        """Load a profile by exact XML path match."""
        ...

    def find_similar(
        self,
        target_features: dict,
        top_k: int = 3,
    ) -> list[tuple[RobotProfile, float]]:
        """Find the most similar robot profiles by feature distance.

        Returns list of (profile, similarity_score) sorted by similarity.
        Similarity is based on weighted feature matching.
        """
        ...

    def list_profiles(self) -> list[RobotProfile]:
        """List all stored profiles."""
        ...
```

### Step 2: Robot Feature Extraction

```python
def extract_robot_features(xml_path: str) -> dict:
    """Extract similarity-relevant features from a robot XML.

    Reads the XML structure to determine:
    - Number of kinematic chains (fingers)
    - Tip material properties (if specified)
    - Contact geometry characteristics
    - Available sensor sites

    These features are used for cross-robot similarity matching,
    not for optimization itself.
    """
    ...
```

### Step 3: Create `src/robot_grasp/optimization/meta/transfer.py`

```python
"""Cross-robot warm-start transfer for meta-optimization.

Seeds new meta-optimization studies with prior observations from
similar robot configurations, reducing the trial budget needed.

Collaborators:
    meta.profiles — source of prior HP configurations
    meta.optimizer — receives seed trials
"""

def seed_study_from_profiles(
    study: "optuna.Study",
    profiles: list[tuple["RobotProfile", float]],
    max_seed_trials: int = 10,
) -> int:
    """Add prior HP configurations as seed trials to an Optuna study.

    Uses optuna.study.enqueue_trial() to add known-good HP configs
    from similar robots. These are evaluated first, giving the TPE
    model initial observations that focus the search.

    Args:
        study: Target Optuna study.
        profiles: List of (profile, similarity_score) from ProfileDatabase.
        max_seed_trials: Maximum number of seed trials to add.

    Returns:
        Number of seed trials added.
    """
    n_added = 0
    for profile, similarity in profiles:
        if n_added >= max_seed_trials:
            break
        # Only seed from profiles with reasonable similarity
        if similarity < 0.3:
            continue
        study.enqueue_trial(profile.best_hparams)
        n_added += 1
    return n_added


def estimate_reduced_budget(
    base_budget: int,
    n_seed_trials: int,
    best_similarity: float,
) -> int:
    """Estimate reduced trial budget when warm-starting.

    With good warm-start data, we can converge faster:
    - High similarity (>0.8): reduce budget by 50%
    - Medium similarity (0.5-0.8): reduce budget by 30%
    - Low similarity (0.3-0.5): reduce budget by 15%
    - No match (<0.3): no reduction
    """
    if best_similarity > 0.8:
        factor = 0.5
    elif best_similarity > 0.5:
        factor = 0.7
    elif best_similarity > 0.3:
        factor = 0.85
    else:
        factor = 1.0
    return max(n_seed_trials + 10, int(base_budget * factor))
```

### Step 4: Feature Similarity Computation

```python
def compute_feature_similarity(
    features_a: dict,
    features_b: dict,
) -> float:
    """Compute similarity between two robot feature vectors.

    Returns a value in [0, 1] where 1 = identical features.

    Feature weights:
    - n_fingers: 0.3 (structural similarity is most important)
    - tip_compliance: 0.25 (material dynamics strongly affect HP sensitivity)
    - sensor_families: 0.2 (noise landscape affects fitness weights)
    - controller_types: 0.15 (MPC/PID have different HP profiles)
    - task_type: 0.1 (scenario type has moderate effect)
    """
    ...
```

### Step 5: Wire warm-start into MetaOptimizer

Update `MetaOptimizer.__init__()` to accept an optional `ProfileDatabase`:

```python
def __init__(
    self,
    xml_path: str,
    meta_config: MetaConfig | None = None,
    profile_db: ProfileDatabase | None = None,
    ...
):
    ...
    if profile_db is not None:
        features = extract_robot_features(xml_path)
        similar = profile_db.find_similar(features, top_k=3)
        if similar:
            n_seeded = seed_study_from_profiles(self._study, similar)
            if n_seeded > 0 and meta_config.auto_budget_reduction:
                self._effective_budget = estimate_reduced_budget(
                    meta_config.n_trials, n_seeded, similar[0][1]
                )
```

### Step 6: Tests

Test cases:
1. `test_profile_save_load_roundtrip` — save and reload preserves all fields
2. `test_similarity_identical_features` — same features → similarity 1.0
3. `test_similarity_different_fingers` — different finger count → lower similarity
4. `test_seed_study_from_profiles` — enqueued trials appear in study
5. `test_reduced_budget_high_similarity` — high similarity cuts budget 50%
6. `test_no_transfer_low_similarity` — low similarity keeps full budget
7. `test_profile_database_list` — list returns all saved profiles

## Validation

```bash
python -m pytest src/tests/test_meta_optimization_profiles.py -v
python -m pytest src/tests/test_meta_optimization_transfer.py -v
```

## Deliverables

1. `src/robot_grasp/optimization/meta/profiles.py`
2. `src/robot_grasp/optimization/meta/transfer.py`
3. Updated `src/robot_grasp/optimization/meta/optimizer.py`
4. `src/tests/test_meta_optimization_profiles.py`
5. `src/tests/test_meta_optimization_transfer.py`
