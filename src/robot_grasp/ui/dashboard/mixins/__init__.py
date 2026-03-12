from .camera import UICameraMixin
from .controls import UIControlsMixin
from .layout import UILayoutMixin
from .persistence import UIPersistenceMixin
from .plotting import UIPlottingMixin
from .runtime import UIRuntimeMixin


class UIDashboardMixin(
    UIPlottingMixin,
    UIControlsMixin,
    UIPersistenceMixin,
    UICameraMixin,
    UILayoutMixin,
    UIRuntimeMixin,
):
    """Composite base class containing all dashboard behavior mixins."""

__all__ = [
    "UICameraMixin",
    "UIControlsMixin",
    "UILayoutMixin",
    "UIPersistenceMixin",
    "UIPlottingMixin",
    "UIRuntimeMixin",
    "UIDashboardMixin",
]
