"""XML fragment templates for swappable grasped objects.

Role in runtime architecture:
    Render parametric MuJoCo geom fragments for the target object body so the
    pincer scenes can swap shape, size, mass, and material at build time.
Key collaborators:
    - ``robot_grasp.simulator.object_injection`` (consumes the rendered fragments)
    - ``data/assets/mesh/`` (source directory for optional OBJ/STL meshes)
Invariants and safety constraints:
    - Pure rendering: no SharedState reads, no DearPyGui calls, no I/O beyond
      mesh discovery.
    - All shape names canonicalized via ``canonical_object_shape``.
"""

from __future__ import annotations

from pathlib import Path

from robot_grasp.config.paths import ASSETS_DIR


OBJECT_SHAPE_CUBE = "cube"
OBJECT_SHAPE_SPHERE = "sphere"
OBJECT_SHAPE_CYLINDER = "cylinder"
OBJECT_SHAPE_CAPSULE = "capsule"
OBJECT_SHAPE_MESH = "obj_mesh"

OBJECT_SHAPES: tuple[str, ...] = (
    OBJECT_SHAPE_CUBE,
    OBJECT_SHAPE_SPHERE,
    OBJECT_SHAPE_CYLINDER,
    OBJECT_SHAPE_CAPSULE,
    OBJECT_SHAPE_MESH,
)

OBJECT_SIZE_PRESETS: tuple[str, ...] = ("small", "medium", "large")

DEFAULT_OBJECT_SHAPE = OBJECT_SHAPE_CUBE
DEFAULT_OBJECT_SIZE_PRESET = "medium"
DEFAULT_OBJECT_MASS_KG = 0.01
OBJECT_MASS_MIN_KG = 0.001
OBJECT_MASS_MAX_KG = 2.0
OBJECT_MATERIAL_PRESET_BALANCED = "balanced"
OBJECT_MATERIAL_PRESET_GRIPPY_SOFT = "grippy_soft"
OBJECT_MATERIAL_PRESET_SLIPPERY_HARD = "slippery_hard"
OBJECT_MATERIAL_PRESET_HUMAN_TOUCH = "human_touch"
OBJECT_MATERIAL_PRESET_OPTIONS = (
    OBJECT_MATERIAL_PRESET_BALANCED,
    OBJECT_MATERIAL_PRESET_GRIPPY_SOFT,
    OBJECT_MATERIAL_PRESET_SLIPPERY_HARD,
    OBJECT_MATERIAL_PRESET_HUMAN_TOUCH,
)
DEFAULT_OBJECT_MATERIAL_PRESET = OBJECT_MATERIAL_PRESET_BALANCED
OBJECT_MATERIAL_PRESET_PARAMS = {
    OBJECT_MATERIAL_PRESET_BALANCED: {
        "friction": "0.10 0.05 0.001",
        "solref": "0.025 1",
        "solimp": "0.93 0.97 0.0015 0.5 2",
    },
    OBJECT_MATERIAL_PRESET_GRIPPY_SOFT: {
        "friction": "0.55 0.08 0.003",
        "solref": "0.040 0.95",
        "solimp": "0.90 0.96 0.0020 0.5 2",
    },
    OBJECT_MATERIAL_PRESET_SLIPPERY_HARD: {
        "friction": "0.04 0.01 0.0002",
        "solref": "0.012 1.20",
        "solimp": "0.95 0.99 0.0010 0.5 2",
    },
    OBJECT_MATERIAL_PRESET_HUMAN_TOUCH: {
        "friction": "0.28 0.06 0.002",
        "solref": "0.030 1.00",
        "solimp": "0.92 0.98 0.0015 0.5 2",
    },
}
DEFAULT_OBJECT_RGBA = "0.2 0.6 0.8 1"
DEFAULT_OBJECT_MESH_SCALE_PRESETS: dict[str, float] = {
    "small": 0.025,
    "medium": 0.040,
    "large": 0.060,
}

# Per-shape size preset table.
# - cube: half-extent X=Y=Z (m)
# - sphere: radius (m)
# - cylinder/capsule: (radius, half-length) (m)
# - obj_mesh: uniform mesh scale (m)
OBJECT_SIZE_TABLE: dict[str, dict[str, tuple[float, ...] | float]] = {
    OBJECT_SHAPE_CUBE: {"small": 0.018, "medium": 0.025, "large": 0.035},
    OBJECT_SHAPE_SPHERE: {"small": 0.015, "medium": 0.022, "large": 0.030},
    OBJECT_SHAPE_CYLINDER: {
        "small": (0.012, 0.025),
        "medium": (0.018, 0.035),
        "large": (0.025, 0.045),
    },
    OBJECT_SHAPE_CAPSULE: {
        "small": (0.012, 0.020),
        "medium": (0.016, 0.030),
        "large": (0.022, 0.040),
    },
    OBJECT_SHAPE_MESH: dict(DEFAULT_OBJECT_MESH_SCALE_PRESETS),
}

_TIP_MESH_NAMES = frozenset({"fingeritp.obj"})


def canonical_object_shape(name: str | None) -> str:
    """Return canonical object shape name with safe fallback."""

    raw = str(name or "").strip().lower()
    if raw in OBJECT_SHAPES:
        return raw
    if raw in {"box"}:
        return OBJECT_SHAPE_CUBE
    if raw in {"mesh", "obj"}:
        return OBJECT_SHAPE_MESH
    return DEFAULT_OBJECT_SHAPE


def canonical_object_size_preset(name: str | None) -> str:
    """Return canonical object size preset name with safe fallback."""

    raw = str(name or "").strip().lower()
    if raw in OBJECT_SIZE_PRESETS:
        return raw
    return DEFAULT_OBJECT_SIZE_PRESET


def canonical_object_mass_kg(value: float | int | str | None) -> float:
    """Return clamped object mass in kilograms with safe fallback."""

    try:
        mass = float(value)
    except (TypeError, ValueError):
        mass = float(DEFAULT_OBJECT_MASS_KG)
    if not mass == mass:  # NaN guard
        mass = float(DEFAULT_OBJECT_MASS_KG)
    return float(max(OBJECT_MASS_MIN_KG, min(OBJECT_MASS_MAX_KG, mass)))


def _mesh_dir() -> Path:
    return Path(ASSETS_DIR) / "mesh"


def available_object_meshes() -> tuple[str, ...]:
    """Return mesh filenames available for object injection (excludes tip mesh)."""

    mesh_dir = _mesh_dir()
    if not mesh_dir.exists():
        return ()
    names: list[str] = []
    for path in sorted(mesh_dir.iterdir()):
        if not path.is_file():
            continue
        if path.suffix.lower() not in {".obj", ".stl"}:
            continue
        if path.name in _TIP_MESH_NAMES:
            continue
        names.append(path.name)
    return tuple(names)


def canonical_object_mesh(name: str | None) -> str:
    """Return canonical mesh filename with safe fallback to first available."""

    raw = str(name or "").strip()
    available = available_object_meshes()
    if raw and raw in available:
        return raw
    if available:
        return available[0]
    return ""


def _size_for_preset(shape: str, preset: str) -> tuple[float, ...] | float:
    table = OBJECT_SIZE_TABLE.get(shape, {})
    return table.get(preset, table.get(DEFAULT_OBJECT_SIZE_PRESET, 0.025))


def resolve_object_size(shape: str, preset: str) -> tuple[float, ...] | float:
    """Return raw size value (tuple or scalar) for a (shape, preset) pair."""

    return _size_for_preset(canonical_object_shape(shape), canonical_object_size_preset(preset))


def _mass_attr(mass_kg: float) -> str:
    return f'mass="{float(mass_kg):.6f}"'


_DEFAULT_GEOM_TAIL = (
    'friction="0.1 0.05 0.001" condim="6" '
    'solref="0.025 1" solimp="0.93 0.97 0.0015 0.5 2"'
)


def _mesh_asset_name(mesh_filename: str) -> str:
    stem = Path(mesh_filename).stem
    safe = "".join(ch if ch.isalnum() or ch in "_-" else "_" for ch in stem)
    return f"object_mesh_{safe}"


def render_object_geom_fragment(
    shape: str,
    size_preset: str,
    mass_kg: float,
    mesh_filename: str | None = None,
    rgba: str = DEFAULT_OBJECT_RGBA,
) -> str:
    """Return the ``<geom>`` XML for the requested object shape."""

    canonical = canonical_object_shape(shape)
    preset = canonical_object_size_preset(size_preset)
    mass = canonical_object_mass_kg(mass_kg)
    rgba_str = str(rgba or DEFAULT_OBJECT_RGBA)

    if canonical == OBJECT_SHAPE_CUBE:
        half = float(_size_for_preset(canonical, preset))
        size_attr = f'size="{half} {half} {half}"'
        return (
            f'<geom name="target_object_geom" type="box" {size_attr} '
            f'rgba="{rgba_str}" {_mass_attr(mass)} {_DEFAULT_GEOM_TAIL}/>'
        )

    if canonical == OBJECT_SHAPE_SPHERE:
        radius = float(_size_for_preset(canonical, preset))
        return (
            f'<geom name="target_object_geom" type="sphere" size="{radius}" '
            f'rgba="{rgba_str}" {_mass_attr(mass)} {_DEFAULT_GEOM_TAIL}/>'
        )

    if canonical in (OBJECT_SHAPE_CYLINDER, OBJECT_SHAPE_CAPSULE):
        size_value = _size_for_preset(canonical, preset)
        if isinstance(size_value, tuple) and len(size_value) >= 2:
            radius = float(size_value[0])
            half_len = float(size_value[1])
        else:
            radius = 0.018
            half_len = 0.030
        fromto = f"0 0 -{half_len} 0 0 {half_len}"
        return (
            f'<geom name="target_object_geom" type="{canonical}" '
            f'size="{radius}" fromto="{fromto}" rgba="{rgba_str}" '
            f'{_mass_attr(mass)} {_DEFAULT_GEOM_TAIL}/>'
        )

    # obj_mesh
    resolved_mesh = canonical_object_mesh(mesh_filename)
    if not resolved_mesh:
        # Fall back to cube when no mesh is available so the scene loads.
        half = float(_size_for_preset(OBJECT_SHAPE_CUBE, preset))
        size_attr = f'size="{half} {half} {half}"'
        return (
            f'<geom name="target_object_geom" type="box" {size_attr} '
            f'rgba="{rgba_str}" {_mass_attr(mass)} {_DEFAULT_GEOM_TAIL}/>'
        )
    asset_name = _mesh_asset_name(resolved_mesh)
    return (
        f'<geom name="target_object_geom" type="mesh" mesh="{asset_name}" '
        f'rgba="{rgba_str}" {_mass_attr(mass)} {_DEFAULT_GEOM_TAIL}/>'
    )


def render_object_mesh_asset(mesh_filename: str, scale_preset: str) -> tuple[str, str, str] | None:
    """Return (asset_name, mesh_filename, scale_xyz) when shape is obj_mesh.

    The caller is responsible for registering an ``<asset><mesh ...></asset>``
    element using these values.  Returns ``None`` when the mesh is unavailable.
    """

    resolved = canonical_object_mesh(mesh_filename)
    if not resolved:
        return None
    preset = canonical_object_size_preset(scale_preset)
    raw_scale = OBJECT_SIZE_TABLE[OBJECT_SHAPE_MESH].get(preset, DEFAULT_OBJECT_MESH_SCALE_PRESETS[DEFAULT_OBJECT_SIZE_PRESET])
    scale = float(raw_scale)
    return (
        _mesh_asset_name(resolved),
        resolved,
        f"{scale} {scale} {scale}",
    )


__all__ = [
    "OBJECT_SHAPES",
    "OBJECT_SHAPE_CUBE",
    "OBJECT_SHAPE_SPHERE",
    "OBJECT_SHAPE_CYLINDER",
    "OBJECT_SHAPE_CAPSULE",
    "OBJECT_SHAPE_MESH",
    "OBJECT_SIZE_PRESETS",
    "OBJECT_SIZE_TABLE",
    "DEFAULT_OBJECT_SHAPE",
    "DEFAULT_OBJECT_SIZE_PRESET",
    "DEFAULT_OBJECT_MASS_KG",
    "OBJECT_MASS_MIN_KG",
    "OBJECT_MASS_MAX_KG",
    "DEFAULT_OBJECT_RGBA",
    "canonical_object_shape",
    "canonical_object_size_preset",
    "canonical_object_mass_kg",
    "canonical_object_mesh",
    "available_object_meshes",
    "resolve_object_size",
    "render_object_geom_fragment",
    "render_object_mesh_asset",
]
