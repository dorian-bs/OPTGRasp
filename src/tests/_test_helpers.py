"""Shared test fixtures for OPT test suite."""

import threading


class DummyState:
    """Configurable mock SharedState for tests.

    Accepts any keyword arguments and sets them as attributes.
    Always provides a threading.Lock at self.lock unless overridden
    via the ``lock`` keyword argument.
    """

    def __init__(self, **kwargs):
        self.lock = threading.Lock()
        for key, value in kwargs.items():
            setattr(self, key, value)
