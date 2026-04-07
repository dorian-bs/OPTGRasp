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
