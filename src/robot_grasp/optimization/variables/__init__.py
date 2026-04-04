"""Runtime module for robot_grasp.optimization.variables.

Role in runtime architecture:
    Orchestrates optimization variables, scoring, and batch evaluation workflows.
Key collaborators:
    - `robot_grasp.optimization.variables.registry.CONTROLLER_GENE_ORDER`
    - `robot_grasp.optimization.variables.registry.CONTROLLER_GENE_LABELS`
    - `robot_grasp.optimization.variables.registry.CONTROLLER_INTEGER_GENES`
    - `robot_grasp.optimization.variables.registry.CONTROLLER_NUMERIC_GENES`
Invariants and safety constraints:
    - Keep behavior deterministic for fixed inputs and fixed scenario state.
    - Keep interfaces explicit and avoid hidden compatibility shims.
"""


from .registry import (
    CONTROLLER_GENE_ORDER,
    CONTROLLER_GENE_LABELS,
    CONTROLLER_INTEGER_GENES,
    CONTROLLER_NUMERIC_GENES,
    controller_default_fixed_values,
    controller_gene_items,
    controller_gene_search_bounds,
    normalize_controller_fixed_defaults,
)

__all__ = [
    "CONTROLLER_GENE_ORDER",
    "CONTROLLER_GENE_LABELS",
    "CONTROLLER_INTEGER_GENES",
    "CONTROLLER_NUMERIC_GENES",
    "controller_default_fixed_values",
    "controller_gene_items",
    "controller_gene_search_bounds",
    "normalize_controller_fixed_defaults",
]
