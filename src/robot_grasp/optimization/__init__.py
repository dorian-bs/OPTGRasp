"""Optimization package namespace for robot_grasp.

Role in runtime architecture:
	Provides the package namespace for optimization sub-modules.
	No public symbols are re-exported; import from sub-modules directly.
Key collaborators:
	- `robot_grasp.optimization.core.evolution`
	- `robot_grasp.optimization.headless_runner`
	- `robot_grasp.optimization.variables.registry`
Invariants and safety constraints:
	- Keep facade exports deterministic and explicit.
"""
