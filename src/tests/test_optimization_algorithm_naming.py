"""Tests for the optimisation algorithm naming contract.

Role in runtime architecture:
    Locks the canonical short tokens ``cmaes`` / ``ga`` and the legacy
    migration shim that coerces ``cmaes_cov`` / ``ga_elite`` on load.
Key collaborators:
    - ``robot_grasp.optimization.core.defaults``
    - ``robot_grasp.ui.runtime.shared.constants``
Invariants and safety constraints:
    - Default algorithm token must be ``cmaes``.
    - Available items must contain exactly ``ga`` and ``cmaes``.
"""

import unittest

from robot_grasp.optimization.core import defaults as opt_defaults
from robot_grasp.ui.runtime.shared import constants as shared_constants


class TestOptimizationAlgorithmNaming(unittest.TestCase):
    def test_default_algorithm_token(self):
        self.assertEqual(opt_defaults.DEFAULT_OPTIMIZATION_ALGORITHM, "cmaes")
        self.assertEqual(shared_constants.DEFAULT_OPTIMIZATION_ALGORITHM, "cmaes")

    def test_available_algorithm_items(self):
        self.assertEqual(set(opt_defaults.OPTIMIZATION_ALGORITHM_ITEMS), {"ga", "cmaes"})
        self.assertEqual(
            set(shared_constants.OPTIMIZATION_ALGORITHM_ITEMS),
            {"ga", "cmaes"},
        )

    def test_legacy_token_migration(self):
        canon = opt_defaults.canonical_optimization_algorithm
        self.assertEqual(canon("cmaes_cov"), "cmaes")
        self.assertEqual(canon("ga_elite"), "ga")
        self.assertEqual(canon("CMAES_COV"), "cmaes")
        self.assertEqual(canon("GA_ELITE"), "ga")
        self.assertEqual(canon("cma-es"), "cmaes")
        self.assertEqual(canon("genetic"), "ga")

    def test_canonical_pass_through(self):
        canon = opt_defaults.canonical_optimization_algorithm
        self.assertEqual(canon("cmaes"), "cmaes")
        self.assertEqual(canon("ga"), "ga")
        self.assertEqual(canon("GA"), "ga")

    def test_unknown_token_falls_back_to_default(self):
        canon = opt_defaults.canonical_optimization_algorithm
        self.assertEqual(canon(""), opt_defaults.DEFAULT_OPTIMIZATION_ALGORITHM)
        self.assertEqual(canon(None), opt_defaults.DEFAULT_OPTIMIZATION_ALGORITHM)
        self.assertEqual(canon("nonsense"), opt_defaults.DEFAULT_OPTIMIZATION_ALGORITHM)


if __name__ == "__main__":
    unittest.main()
