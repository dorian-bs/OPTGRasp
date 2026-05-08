"""Scenario cross-validation for optimization generalization tracking.

Role in runtime architecture:
    Splits the scenario pool into disjoint train/validation sets and
    evaluates the best candidate on validation scenarios after each
    generation.  Reports a generalization gap metric that flags potential
    overfitting when training fitness diverges from validation fitness.
Key collaborators:
    - ``robot_grasp.optimization.core.engine.evaluation_scenario_sequence``
    - ``robot_grasp.optimization.core.fitness.compute_fitness_score``
    - ``robot_grasp.config.runtime_logging.log_event``
Invariants and safety constraints:
    - Train and validation sets are always disjoint.
    - When only one scenario is available, validation is skipped entirely.
    - Validation always uses the event-driven evaluation path.
    - No imports from ``robot_grasp.ui`` are allowed in this module.
"""

from __future__ import annotations

import logging
import math
from typing import Any, Sequence

from robot_grasp.config.runtime_logging import log_event

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Defaults
# ---------------------------------------------------------------------------

DEFAULT_VALIDATION_RATIO: float = 0.2
GENERALIZATION_GAP_WARNING_THRESHOLD: float = 0.2
_EPSILON: float = 1e-12


class ScenarioCrossValidator:
    """Split scenarios into train/validation and track generalization fitness.

    Parameters:
        val_ratio: Fraction of scenarios reserved for validation
            (default 0.2).  Clamped to ``[0.0, 1.0)``.
        gap_warning_threshold: Generalization gap above which a warning
            is emitted (default 0.2).
    """

    def __init__(
        self,
        *,
        val_ratio: float = DEFAULT_VALIDATION_RATIO,
        gap_warning_threshold: float = GENERALIZATION_GAP_WARNING_THRESHOLD,
    ) -> None:
        self._val_ratio = float(min(max(0.0, val_ratio), 1.0 - _EPSILON))
        self._gap_warning_threshold = float(max(0.0, gap_warning_threshold))

        self._train_scenarios: list[str] = []
        self._val_scenarios: list[str] = []
        self._validation_fitness_history: list[float] = []
        self._generalization_gap_history: list[float] = []
        self._use_event_driven: bool = True

    # -- public query properties -------------------------------------------

    @property
    def val_ratio(self) -> float:
        """Active validation ratio."""
        return self._val_ratio

    @property
    def gap_warning_threshold(self) -> float:
        """Generalization gap threshold for overfitting warnings."""
        return self._gap_warning_threshold

    @property
    def train_scenarios(self) -> list[str]:
        """Current training scenario IDs (read-only copy)."""
        return list(self._train_scenarios)

    @property
    def val_scenarios(self) -> list[str]:
        """Current validation scenario IDs (read-only copy)."""
        return list(self._val_scenarios)

    @property
    def validation_fitness_history(self) -> list[float]:
        """Per-generation validation fitness (read-only copy)."""
        return list(self._validation_fitness_history)

    @property
    def generalization_gap_history(self) -> list[float]:
        """Per-generation generalization gap (read-only copy)."""
        return list(self._generalization_gap_history)

    @property
    def validation_active(self) -> bool:
        """Whether validation is active (at least one validation scenario)."""
        return len(self._val_scenarios) > 0

    @property
    def uses_event_driven_path(self) -> bool:
        """Whether validation evaluation uses the event-driven path."""
        return self._use_event_driven

    # -- scenario splitting ------------------------------------------------

    def split_scenarios(
        self,
        scenario_ids: Sequence[str],
        val_ratio: float | None = None,
    ) -> tuple[list[str], list[str]]:
        """Split *scenario_ids* into disjoint train and validation sets.

        Args:
            scenario_ids: Ordered, de-duplicated pool of scenario IDs.
            val_ratio: Override for instance-level ``val_ratio``.  When
                ``None``, the constructor value is used.

        Returns:
            ``(train_ids, val_ids)`` tuple.  When only one scenario is
            available the validation set is empty.
        """
        ratio = float(val_ratio if val_ratio is not None else self._val_ratio)
        ratio = float(min(max(0.0, ratio), 1.0 - _EPSILON))

        ids = list(dict.fromkeys(str(s) for s in scenario_ids))

        if len(ids) <= 1:
            self._train_scenarios = list(ids)
            self._val_scenarios = []
            log_event(
                logger,
                logging.DEBUG,
                "cross_validation_skip",
                "Only one scenario available — validation skipped",
                scenario_count=len(ids),
            )
            return list(self._train_scenarios), list(self._val_scenarios)

        val_count = max(1, int(math.floor(len(ids) * ratio)))
        val_count = min(val_count, len(ids) - 1)

        self._val_scenarios = ids[-val_count:]
        self._train_scenarios = ids[:-val_count]

        log_event(
            logger,
            logging.INFO,
            "cross_validation_split",
            "Scenario pool split into train/validation",
            train_count=len(self._train_scenarios),
            val_count=len(self._val_scenarios),
            val_ratio=ratio,
            train_ids=self._train_scenarios,
            val_ids=self._val_scenarios,
        )
        return list(self._train_scenarios), list(self._val_scenarios)

    # -- generalization gap ------------------------------------------------

    @staticmethod
    def compute_gap(
        train_fitness: float,
        val_fitness: float,
    ) -> float:
        """Compute the generalization gap between train and validation fitness.

        ``gap = abs(train_fitness - val_fitness) / max(abs(train_fitness), epsilon)``
        """
        train_f = float(train_fitness)
        val_f = float(val_fitness)
        denominator = max(abs(train_f), _EPSILON)
        return float(abs(train_f - val_f) / denominator)

    # -- validation evaluation ---------------------------------------------

    def evaluate_validation(
        self,
        candidate: dict[str, Any],
        val_scenarios: Sequence[str] | None = None,
        *,
        evaluate_fn: Any | None = None,
    ) -> float | None:
        """Evaluate *candidate* on the validation scenario set.

        Args:
            candidate: The best candidate dictionary from the current
                generation.
            val_scenarios: Override validation scenario list.  Defaults
                to the internally stored ``val_scenarios``.
            evaluate_fn: Callable ``(candidate, scenario_pool) -> (fitness, metrics)``.
                When ``None``, returns ``None`` (dry-run / test stub).

        Returns:
            Validation fitness score, or ``None`` when validation is
            not active or *evaluate_fn* is ``None``.
        """
        scenarios = list(val_scenarios or self._val_scenarios)
        if not scenarios:
            return None
        if evaluate_fn is None:
            return None

        fitness, _metrics = evaluate_fn(candidate, scenarios)
        return float(fitness)

    # -- per-generation tracking -------------------------------------------

    def record_generation(
        self,
        generation: int,
        train_fitness: float,
        val_fitness: float | None,
    ) -> float | None:
        """Record train/validation fitness and return generalization gap.

        Emits a structured warning when the gap exceeds the configured
        threshold.

        Returns:
            Generalization gap float, or ``None`` when validation was
            skipped this generation.
        """
        if val_fitness is None:
            return None

        gap = self.compute_gap(train_fitness, val_fitness)
        self._validation_fitness_history.append(float(val_fitness))
        self._generalization_gap_history.append(float(gap))

        log_event(
            logger,
            logging.INFO,
            "cross_validation_generation",
            "Cross-validation generation recorded",
            generation=int(generation),
            train_fitness=float(train_fitness),
            val_fitness=float(val_fitness),
            generalization_gap=float(gap),
        )

        if gap > self._gap_warning_threshold:
            log_event(
                logger,
                logging.WARNING,
                "cross_validation_overfitting_warning",
                "Generalization gap exceeds threshold — potential overfitting",
                generation=int(generation),
                generalization_gap=float(gap),
                threshold=float(self._gap_warning_threshold),
                train_fitness=float(train_fitness),
                val_fitness=float(val_fitness),
            )

        return float(gap)

    # -- result summary ----------------------------------------------------

    def summary(self) -> dict[str, Any]:
        """Return cross-validation summary for optimization result/report."""
        result: dict[str, Any] = {
            "validation_active": bool(self.validation_active),
            "val_ratio": float(self._val_ratio),
            "train_scenario_count": int(len(self._train_scenarios)),
            "val_scenario_count": int(len(self._val_scenarios)),
            "train_scenarios": list(self._train_scenarios),
            "val_scenarios": list(self._val_scenarios),
        }
        if self._validation_fitness_history:
            result["validation_fitness_history"] = list(self._validation_fitness_history)
            result["generalization_gap_history"] = list(self._generalization_gap_history)
            result["final_validation_fitness"] = float(self._validation_fitness_history[-1])
            result["final_generalization_gap"] = float(self._generalization_gap_history[-1])
            result["mean_generalization_gap"] = float(
                sum(self._generalization_gap_history)
                / max(1, len(self._generalization_gap_history))
            )
        return result

    # -- reset -------------------------------------------------------------

    def reset(self) -> None:
        """Clear internal state for a new optimization run."""
        self._train_scenarios.clear()
        self._val_scenarios.clear()
        self._validation_fitness_history.clear()
        self._generalization_gap_history.clear()
