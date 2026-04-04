"""Public optimization facade exports used by runtime and entrypoints.

Role in runtime architecture:
	Re-exports optimization entry symbols so callers can depend on a stable
	package surface instead of deep internal module paths.
Key collaborators:
	- `robot_grasp.optimization.variables.registry.CONTROLLER_GENE_ORDER`
	- `robot_grasp.optimization.headless_runner.discover_optimizable_xmls`
	- `robot_grasp.optimization.core.evolution.clip_candidate`
Invariants and safety constraints:
	- Keep facade exports deterministic and explicit.
	- Preserve bounded candidate clipping behavior by delegating to
	  `robot_grasp.optimization.core.evolution.clip_candidate`.
"""

from .variables.registry import CONTROLLER_GENE_ORDER, CONTROLLER_GENE_LABELS


def discover_optimizable_xmls():
	"""Return XML asset paths supported by the headless optimization runner."""

	from .headless_runner import discover_optimizable_xmls as _discover_optimizable_xmls

	return _discover_optimizable_xmls()


def run_headless_optimization_batch(*args, **kwargs):
	"""Run a headless optimization batch through the canonical runner."""

	from .headless_runner import run_headless_optimization_batch as _run_headless_optimization_batch

	return _run_headless_optimization_batch(*args, **kwargs)


def clip_candidate(candidate):
	"""Clamp a candidate vector to configured optimization bounds."""

	from .core.evolution import clip_candidate as _clip_candidate

	return _clip_candidate(candidate)

__all__ = [
	"CONTROLLER_GENE_LABELS",
	"CONTROLLER_GENE_ORDER",
	"clip_candidate",
	"discover_optimizable_xmls",
	"run_headless_optimization_batch",
]
