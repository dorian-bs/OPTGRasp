from .camera import UICameraMixin
from .common import UICommonMixin
from .controls import UIControlsMixin
from .layout import UILayoutMixin
from .lifecycle import UILifecycleMixin
from .persistence import UIPersistenceMixin
from .plotting import UIPlottingMixin
from .runtime import UIRuntimeMixin


class UIDashboardMixin(
    UICommonMixin,
    UIPlottingMixin,
    UIControlsMixin,
    UILifecycleMixin,
    UIPersistenceMixin,
    UICameraMixin,
    UILayoutMixin,
    UIRuntimeMixin,
):
    """Composite base class containing all dashboard behavior mixins."""

__all__ = [
    "UICameraMixin",
    "UICommonMixin",
    "UIControlsMixin",
    "UILayoutMixin",
    "UILifecycleMixin",
    "UIPersistenceMixin",
    "UIPlottingMixin",
    "UIRuntimeMixin",
    "UIDashboardMixin",
]
