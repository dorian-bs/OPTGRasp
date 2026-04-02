"""Headless optimization utilities."""

from .variables.registry import CONTROLLER_GENE_ORDER, CONTROLLER_GENE_LABELS


def discover_optimizable_xmls():
	from .headless_runner import discover_optimizable_xmls as _discover_optimizable_xmls

	return _discover_optimizable_xmls()


def run_headless_optimization_batch(*args, **kwargs):
	from .headless_runner import run_headless_optimization_batch as _run_headless_optimization_batch

	return _run_headless_optimization_batch(*args, **kwargs)


def clip_candidate(candidate):
	from .core.evolution import clip_candidate as _clip_candidate

	return _clip_candidate(candidate)

__all__ = [
	"CONTROLLER_GENE_LABELS",
	"CONTROLLER_GENE_ORDER",
	"clip_candidate",
	"discover_optimizable_xmls",
	"run_headless_optimization_batch",
]
