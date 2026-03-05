"""Optimization protocol definitions used by search backends."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Protocol


@dataclass(frozen=True)
class OptimizationResult:
    """Final optimization record for a candidate and its scalar score."""

    candidate_id: str
    objective_score: float
    metadata: Dict[str, object]


class Optimizer(Protocol):
    """Protocol for optimizer implementations consumed by experiment runners."""

    def suggest(self, step: int) -> Dict[str, object]:
        """Return a new candidate configuration proposal for the given step."""

        ...

    def observe(self, candidate: Dict[str, object], score: float) -> None:
        """Report evaluated candidate score back to optimizer state."""

        ...
