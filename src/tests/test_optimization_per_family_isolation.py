"""Per-fingertip-sensor independent CMA-ES isolation contract.

Role in runtime architecture:
    Verifies that controller and material genes evolve independently per
    sensor family — each family's CMA-ES (mean/cov) is updated *only* by
    runs whose candidate ``family`` matches it.

Key collaborators:
    - ``robot_grasp.optimization.core.engine.cmaes_next_generation_multi_family``
    - ``robot_grasp.optimization.core.engine.cmaes_next_population_for_family``
    - ``robot_grasp.optimization.core.engine.split_population_across_families``
    - ``robot_grasp.optimization.core.evolution.build_optimization_evolution_spec``

Invariants and safety constraints:
    - Split-population mode keeps family as a partition key.
    - Genome mode exposes family as a categorical gene in one shared population.
    - Fitness from family A must never alter family B's CMA-ES state in split mode.
"""

from __future__ import annotations

import copy
import random
import unittest

import numpy as np

from robot_grasp.optimization.core.engine import (
    cmaes_next_generation_with_family_gene,
    cmaes_next_generation_multi_family,
    cmaes_next_population_for_family,
    mutate_candidate,
    random_candidate,
    resolve_cma_params,
    split_population_across_families,
)
from robot_grasp.optimization.core.evolution import (
    build_optimization_evolution_spec,
    material_presets_for_family,
)


def _make_default_cfgs() -> tuple[dict, dict, tuple, tuple, tuple]:
    material_cfg = {
        "enabled": True,
        "mode": "continuous",
        "tip_body": "default",
        "presets": ["default"],
        "object_presets": ["default"],
        "fixed_profile": "default",
        "fixed_object_preset": "default",
        "fixed_young": 1.0e6,
        "fixed_damping": 1.0,
        "fixed_poisson": 0.3,
    }
    controller_cfg = {
        "enabled": True,
        "opt_genes": {"pid_kp", "pid_ki", "pid_kd"},
        "types": ["pid"],
        "pid_kp": (0.0, 10.0),
        "pid_ki": (0.0, 1.0),
        "pid_kd": (0.0, 1.0),
        "fixed": {},
        "fixed_manual": {},
    }
    young_range = (1.0e5, 1.0e7)
    damping_range = (0.1, 5.0)
    poisson_range = (0.1, 0.49)
    return material_cfg, controller_cfg, young_range, damping_range, poisson_range


def _with_specific_material_ranges(material_cfg: dict) -> dict:
    """Return material config with two distinct hard-bounded family ranges."""
    cfg = dict(material_cfg)
    cfg["range_scope"] = "specific"
    cfg["family_ranges"] = {
        "P1": {
            "young": [1.0e5, 2.0e5],
            "damping": [0.1, 0.2],
            "poisson": [0.1, 0.2],
        },
        "N1": {
            "young": [1.5e5, 2.0e5],
            "damping": [0.25, 0.35],
            "poisson": [0.3, 0.4],
        },
    }
    return cfg


class _FakeFitnessSource:
    """Deterministic scored-list generator for a single family."""

    def __init__(self, family: str, base_fitness: float = -1.0) -> None:
        self.family = family
        self.base = base_fitness

    def make(self, candidates: list[dict]) -> list[dict]:
        scored = []
        for idx, cand in enumerate(candidates):
            scored.append({
                "candidate": cand,
                "fitness": float(self.base - 0.01 * idx),
            })
        return scored


class TestPerFamilyIsolation(unittest.TestCase):
    """Validate split-family isolation and genome-mode family categoricals."""

    def test_family_not_in_categorical_values_by_default(self) -> None:
        material_cfg, controller_cfg, young_range, damping_range, poisson_range = _make_default_cfgs()
        spec = build_optimization_evolution_spec(
            sensor_groups=[["tip0"], ["tip1"]],
            families=["P1", "N1", "A2"],
            young_range=young_range,
            damping_range=damping_range,
            poisson_range=poisson_range,
            material_cfg=material_cfg,
            controller_cfg=controller_cfg,
        )
        self.assertNotIn("family", spec.get("categorical_values", {}))

    def test_family_is_categorical_when_genome_mode_enabled(self) -> None:
        material_cfg, controller_cfg, young_range, damping_range, poisson_range = _make_default_cfgs()
        spec = build_optimization_evolution_spec(
            sensor_groups=[["tip0"], ["tip1"]],
            families=["P1", "N1", "A2"],
            young_range=young_range,
            damping_range=damping_range,
            poisson_range=poisson_range,
            material_cfg=material_cfg,
            controller_cfg=controller_cfg,
            evolve_family=True,
        )
        self.assertEqual(spec.get("categorical_values", {}).get("family"), ["P1", "N1", "A2"])

    def test_population_split_equal_with_remainder(self) -> None:
        """Distribute 32 candidates across 3 families as 11/11/10."""
        splits = split_population_across_families(32, ["P1", "N1", "A2"])
        self.assertEqual(splits, {"P1": 11, "N1": 11, "A2": 10})
        self.assertEqual(sum(splits.values()), 32)

    def test_population_split_requires_at_least_one_family(self) -> None:
        """Empty family list is a hard error — there's nothing to evolve."""
        with self.assertRaises(ValueError):
            split_population_across_families(16, [])

    def test_random_candidate_with_family_kw_pins_family(self) -> None:
        """``random_candidate(family=F)`` must produce candidates with ``family == F``."""
        rng = random.Random(42)
        material_cfg, controller_cfg, young_range, damping_range, poisson_range = _make_default_cfgs()
        for fam in ("P1", "N1", "A2"):
            cand = random_candidate(
                rng,
                sensor_groups=[["tip0"]],
                families=["unused"],
                scenarios=["manual_hold"],
                young_range=young_range,
                damping_range=damping_range,
                poisson_range=poisson_range,
                material_cfg=material_cfg,
                controller_cfg=controller_cfg,
                family=fam,
            )
            self.assertEqual(cand["family"], fam)

    def test_random_candidate_uses_family_specific_material_ranges(self) -> None:
        """Generated tip material values must use the candidate family's range."""
        rng = random.Random(43)
        material_cfg, controller_cfg, young_range, damping_range, poisson_range = _make_default_cfgs()
        material_cfg = _with_specific_material_ranges(material_cfg)

        for family_name, expected_ranges in material_cfg["family_ranges"].items():
            candidate = random_candidate(
                rng,
                sensor_groups=[["tip0"]],
                families=[family_name],
                scenarios=["manual_hold"],
                young_range=young_range,
                damping_range=damping_range,
                poisson_range=poisson_range,
                material_cfg=material_cfg,
                controller_cfg=controller_cfg,
                family=family_name,
            )
            for key in ("young", "damping", "poisson"):
                lower_bound, upper_bound = expected_ranges[key]
                self.assertGreaterEqual(float(candidate[key]), float(lower_bound))
                self.assertLessEqual(float(candidate[key]), float(upper_bound))

    def test_material_presets_resolve_by_family(self) -> None:
        material_cfg, _, _, _, _ = _make_default_cfgs()
        material_cfg.update({
            "mode": "preset_subset",
            "preset_scope": "specific",
            "presets": ["balanced", "human_touch"],
            "family_presets": {
                "P1": ["passive_structural"],
                "N1": ["force_tracking", "human_touch"],
            },
        })

        self.assertEqual(material_presets_for_family("P1", material_cfg), ["passive_structural"])
        self.assertEqual(material_presets_for_family("N1", material_cfg), ["force_tracking", "human_touch"])
        self.assertEqual(material_presets_for_family("A2", material_cfg), ["balanced", "human_touch"])

    def test_random_candidate_uses_family_specific_material_presets(self) -> None:
        rng = random.Random(45)
        material_cfg, controller_cfg, young_range, damping_range, poisson_range = _make_default_cfgs()
        material_cfg.update({
            "mode": "preset_subset",
            "preset_scope": "specific",
            "presets": ["balanced", "human_touch"],
            "family_presets": {
                "P1": ["passive_structural"],
                "N1": ["force_tracking", "human_touch"],
            },
        })

        expected_by_family = {
            "P1": {"passive_structural"},
            "N1": {"force_tracking", "human_touch"},
            "A2": {"balanced", "human_touch"},
        }
        for family_name, expected_profiles in expected_by_family.items():
            candidate = random_candidate(
                rng,
                sensor_groups=[["tip0"]],
                families=[family_name],
                scenarios=["manual_hold"],
                young_range=young_range,
                damping_range=damping_range,
                poisson_range=poisson_range,
                material_cfg=material_cfg,
                controller_cfg=controller_cfg,
                family=family_name,
            )
            self.assertIn(candidate["tip_material_profile"], expected_profiles)

    def test_mutate_candidate_clips_to_family_specific_material_ranges(self) -> None:
        """Mutated tip material values must be clipped by the candidate family."""
        rng = random.Random(44)
        material_cfg, controller_cfg, young_range, damping_range, poisson_range = _make_default_cfgs()
        material_cfg = _with_specific_material_ranges(material_cfg)
        base = {
            "sensor_group": ["tip0"],
            "family": "N1",
            "scenario_id": "manual_hold",
            "young": young_range[1],
            "damping": damping_range[1],
            "poisson": poisson_range[1],
        }

        candidate = mutate_candidate(
            rng,
            base,
            sensor_groups=[["tip0"]],
            families=["N1"],
            scenarios=["manual_hold"],
            young_range=young_range,
            damping_range=damping_range,
            poisson_range=poisson_range,
            material_cfg=material_cfg,
            controller_cfg=controller_cfg,
            mutation_ratio=0.0,
        )

        for key in ("young", "damping", "poisson"):
            lower_bound, upper_bound = material_cfg["family_ranges"]["N1"][key]
            self.assertGreaterEqual(float(candidate[key]), float(lower_bound))
            self.assertLessEqual(float(candidate[key]), float(upper_bound))

    def test_mutate_candidate_can_evolve_family_gene(self) -> None:
        rng = random.Random(44)
        material_cfg, controller_cfg, young_range, damping_range, poisson_range = _make_default_cfgs()
        base = {
            "sensor_group": ["tip0"],
            "family": "P1",
            "scenario_id": "manual_hold",
            "young": young_range[0],
            "damping": damping_range[0],
            "poisson": poisson_range[0],
        }

        candidate = mutate_candidate(
            rng,
            base,
            sensor_groups=[["tip0"]],
            families=["N1"],
            scenarios=["manual_hold"],
            young_range=young_range,
            damping_range=damping_range,
            poisson_range=poisson_range,
            material_cfg=material_cfg,
            controller_cfg=controller_cfg,
            mutation_ratio=0.0,
            evolve_family=True,
        )

        self.assertEqual(candidate["family"], "N1")

    def test_cmaes_next_population_for_family_emits_only_that_family(self) -> None:
        """Every child returned must carry the requested family token."""
        rng = random.Random(7)
        material_cfg, controller_cfg, young_range, damping_range, poisson_range = _make_default_cfgs()
        elites = [
            random_candidate(
                rng, [["tip0"]], ["unused"], ["manual_hold"],
                young_range, damping_range, poisson_range,
                material_cfg, controller_cfg, family="P1",
            )
            for _ in range(6)
        ]
        scored = _FakeFitnessSource("P1").make(elites)
        cma_state: dict = {}
        cma_params = {
            "elite_frac": 0.5, "mean_lr": 0.6, "cov_lr": 0.3,
            "step_scale": 0.35, "cov_reg": 1e-5, "category_mut_prob": 0.0,
        }
        children = cmaes_next_population_for_family(
            rng, "P1", scored, pop_size=8, elite_count=3,
            sensor_groups=[["tip0"]], scenarios=["manual_hold"],
            young_range=young_range, damping_range=damping_range, poisson_range=poisson_range,
            material_cfg=material_cfg, controller_cfg=controller_cfg,
            cma_state=cma_state, cma_params=cma_params, mutation_ratio=0.05,
        )
        self.assertEqual(len(children), 8)
        for child in children:
            self.assertEqual(child["family"], "P1")
        # State was updated with mean/cov vectors of the gene-vector dimension.
        self.assertIn("mean", cma_state)
        self.assertIn("cov", cma_state)

    def test_family_a_fitness_does_not_alter_family_b_state(self) -> None:
        """Scoring only family A must leave family B's mean/cov bit-identical."""
        rng = random.Random(123)
        material_cfg, controller_cfg, young_range, damping_range, poisson_range = _make_default_cfgs()

        # Seed both families' CMA states with non-trivial mean/cov so we can
        # detect any drift caused by the other family's evidence.
        seed_state_b_mean = np.array([0.42, 0.17, 0.91, 0.55, 0.08, 0.62, 0.33, 0.71, 0.04], dtype=np.float64)
        seed_state_b_cov = np.eye(9, dtype=np.float64) * 0.05
        cma_states = {
            "P1": {},
            "N1": {
                "mean": seed_state_b_mean.copy(),
                "cov": seed_state_b_cov.copy(),
            },
        }
        before_b = {
            "mean": cma_states["N1"]["mean"].copy(),
            "cov": cma_states["N1"]["cov"].copy(),
        }

        elites_p1 = [
            random_candidate(
                rng, [["tip0"]], ["unused"], ["manual_hold"],
                young_range, damping_range, poisson_range,
                material_cfg, controller_cfg, family="P1",
            )
            for _ in range(6)
        ]
        scored_by_family = {
            "P1": _FakeFitnessSource("P1").make(elites_p1),
            "N1": [],
        }

        cmaes_next_generation_multi_family(
            rng,
            scored_by_family,
            pop_size=12,
            elite_count=4,
            active_families=["P1", "N1"],
            sensor_groups=[["tip0"]],
            scenarios=["manual_hold"],
            young_range=young_range,
            damping_range=damping_range,
            poisson_range=poisson_range,
            material_cfg=material_cfg,
            controller_cfg=controller_cfg,
            cma_states=cma_states,
            cma_params={
                "elite_frac": 0.5, "mean_lr": 0.6, "cov_lr": 0.3,
                "step_scale": 0.35, "cov_reg": 1e-5, "category_mut_prob": 0.0,
            },
            mutation_ratio=0.05,
        )

        # N1 had no scored candidates -> its state is untouched.
        np.testing.assert_array_equal(cma_states["N1"]["mean"], before_b["mean"])
        np.testing.assert_array_equal(cma_states["N1"]["cov"], before_b["cov"])
        # P1 was updated.
        self.assertIn("mean", cma_states["P1"])
        self.assertIn("cov", cma_states["P1"])

    def test_multi_family_breeder_partitions_population_by_family(self) -> None:
        """The concatenated next-gen must be exactly the per-family splits."""
        rng = random.Random(99)
        material_cfg, controller_cfg, young_range, damping_range, poisson_range = _make_default_cfgs()
        elites = {
            fam: [
                random_candidate(
                    rng, [["tip0"]], ["unused"], ["manual_hold"],
                    young_range, damping_range, poisson_range,
                    material_cfg, controller_cfg, family=fam,
                )
                for _ in range(5)
            ]
            for fam in ("P1", "N1", "A2")
        }
        scored_by_family = {
            fam: _FakeFitnessSource(fam).make(cands) for fam, cands in elites.items()
        }

        cma_states = {fam: {} for fam in elites}
        next_pop = cmaes_next_generation_multi_family(
            rng,
            scored_by_family,
            pop_size=11,
            elite_count=3,
            active_families=["P1", "N1", "A2"],
            sensor_groups=[["tip0"]],
            scenarios=["manual_hold"],
            young_range=young_range,
            damping_range=damping_range,
            poisson_range=poisson_range,
            material_cfg=material_cfg,
            controller_cfg=controller_cfg,
            cma_states=cma_states,
            cma_params={
                "elite_frac": 0.5, "mean_lr": 0.6, "cov_lr": 0.3,
                "step_scale": 0.35, "cov_reg": 1e-5, "category_mut_prob": 0.0,
            },
            mutation_ratio=0.05,
        )
        self.assertEqual(len(next_pop), 11)
        counts = {fam: 0 for fam in elites}
        for child in next_pop:
            counts[child["family"]] += 1
        # Splits for 11 across 3 families are 4/4/3.
        self.assertEqual(sorted(counts.values(), reverse=True), [4, 4, 3])

    def test_cmaes_family_gene_breeder_uses_one_population(self) -> None:
        rng = random.Random(100)
        material_cfg, controller_cfg, young_range, damping_range, poisson_range = _make_default_cfgs()
        families = ["P1", "N1", "A2"]
        candidates = [
            random_candidate(
                rng, [["tip0"]], families, ["manual_hold"],
                young_range, damping_range, poisson_range,
                material_cfg, controller_cfg,
            )
            for _ in range(9)
        ]
        scored = _FakeFitnessSource("mixed").make(candidates)
        cma_state: dict = {}

        next_pop = cmaes_next_generation_with_family_gene(
            rng,
            scored,
            pop_size=9,
            elite_count=3,
            active_families=families,
            sensor_groups=[["tip0"]],
            scenarios=["manual_hold"],
            young_range=young_range,
            damping_range=damping_range,
            poisson_range=poisson_range,
            material_cfg=material_cfg,
            controller_cfg=controller_cfg,
            cma_state=cma_state,
            cma_params={
                "elite_frac": 0.5, "mean_lr": 0.6, "cov_lr": 0.3,
                "step_scale": 0.35, "cov_reg": 1e-5, "category_mut_prob": 1.0,
            },
            mutation_ratio=0.05,
        )

        self.assertEqual(len(next_pop), 9)
        self.assertIn("mean", cma_state)
        self.assertIn("cov", cma_state)
        self.assertTrue({child["family"] for child in next_pop}.issubset(set(families)))


if __name__ == "__main__":
    unittest.main()
