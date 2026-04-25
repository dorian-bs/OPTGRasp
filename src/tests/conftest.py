"""Shared pytest fixtures and configuration for the OPT test suite.

Role in runtime architecture:
    Provides test infrastructure: shared fixtures, autouse cleanup for global
    state isolation, and pytest marker registration.
Key collaborators:
    - ``robot_grasp.ui.dashboard.analysis.optimization`` — global context cleanup
Invariants and safety constraints:
    - Autouse fixtures must restore module-level globals after each test.
    - Fixtures must not import heavy dependencies at module scope.
"""

import pytest


@pytest.fixture(autouse=True)
def _cleanup_parallel_worker_context():
    """Reset the module-level _PARALLEL_BATCH_WORKER_CONTEXT after every test.

    Prevents global state leakage between tests that mutate the worker context
    in ``robot_grasp.ui.dashboard.analysis.workers``.
    """
    yield
    try:
        import robot_grasp.ui.dashboard.analysis.workers as opt_mod

        opt_mod._PARALLEL_BATCH_WORKER_CONTEXT = None
    except (ImportError, AttributeError):
        pass
