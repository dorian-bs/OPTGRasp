"""Extract contact context from MJX batched simulation data for sensor models.

Role in runtime architecture:
    Provide JIT-compilable helpers that read compression depth and surface
    contact coordinates from batched ``mjx.Data`` arrays.  These feed the
    N1 and A2 sensor step functions with the physical context they need.
Key collaborators:
    - ``robot_grasp.optimization.gpu.evaluator`` (caller, simulation loop)
    - ``robot_grasp.optimization.gpu.sensors_jax`` (consumer of context)
    - ``robot_grasp.robotics.sensing.geometry`` (reference CPU projection)
Invariants and safety constraints:
    - All functions are pure and JIT-compatible.
    - Contact arrays have fixed ``nconmax`` size; masking identifies active contacts.
    - Fallback to force-derived depth when no active contact is found.
"""

from __future__ import annotations

import jax
import jax.numpy as jnp

__all__ = [
    "extract_batch_context",
    "surface_projection_xy_jax",
]


def extract_batch_context(
    batched_data_contact_dist: jnp.ndarray,
    batched_data_contact_pos: jnp.ndarray,
    site_xpos_batch: jnp.ndarray,
    site_xmat_batch: jnp.ndarray,
    ideal_force_batch: jnp.ndarray,
    stiffness_n_per_m: jnp.ndarray,
    tip_radius_m: jnp.ndarray,
    surface_half_length_m: jnp.ndarray,
) -> jnp.ndarray:
    """Extract sensor context for a batch of environments.

    Args:
        batched_data_contact_dist: (batch, nconmax) contact penetration distances.
        batched_data_contact_pos: (batch, nconmax, 3) contact positions in world frame.
        site_xpos_batch: (batch, 3) sensor site position in world frame.
        site_xmat_batch: (batch, 9) sensor site rotation matrix (row-major flat).
        ideal_force_batch: (batch,) ideal force readings for depth fallback.
        stiffness_n_per_m: Scalar stiffness for force-to-depth fallback.
        tip_radius_m: Scalar tip radius for surface projection.
        surface_half_length_m: Scalar half-length for surface projection.

    Returns:
        (batch, 3) array: [compression_depth_m, contact_x, contact_y] per env.
    """
    batch_size = batched_data_contact_dist.shape[0]

    # Find first active contact per batch element (dist < 0 means penetration)
    # MuJoCo convention: negative dist = penetrating
    is_active = batched_data_contact_dist < 0.0  # (batch, nconmax)

    # Compression depth = -dist of deepest active contact
    # Use min dist (most negative = deepest penetration)
    masked_dist = jnp.where(is_active, batched_data_contact_dist, 0.0)
    min_dist = jnp.min(masked_dist, axis=1)  # (batch,)
    has_contact = jnp.any(is_active, axis=1)  # (batch,)

    compression_depth = jnp.where(
        has_contact,
        -min_dist,
        ideal_force_batch / jnp.maximum(stiffness_n_per_m, 1e-6),
    )
    compression_depth = jnp.maximum(compression_depth, 0.0)

    # Contact position: use the deepest contact's position
    # Find index of minimum dist per batch element
    deepest_idx = jnp.argmin(
        jnp.where(is_active, batched_data_contact_dist, 1e6),
        axis=1,
    )  # (batch,)

    # Gather contact positions for deepest contact
    contact_pos_world = batched_data_contact_pos[
        jnp.arange(batch_size), deepest_idx
    ]  # (batch, 3)

    # Transform to site-local frame
    local_xyz = _world_to_site_local(
        contact_pos_world, site_xpos_batch, site_xmat_batch,
    )  # (batch, 3)

    # Surface projection (cylindrical unwrap)
    contact_xy = _surface_projection_batch(
        local_xyz, tip_radius_m, surface_half_length_m,
    )  # (batch, 2)

    # Zero out XY when no active contact
    contact_xy = jnp.where(has_contact[:, None], contact_xy, 0.0)

    return jnp.stack([
        compression_depth, contact_xy[:, 0], contact_xy[:, 1],
    ], axis=1)  # (batch, 3)


def _world_to_site_local(
    pos_world: jnp.ndarray,
    site_xpos: jnp.ndarray,
    site_xmat: jnp.ndarray,
) -> jnp.ndarray:
    """Transform world-frame positions to site-local frame.

    Args:
        pos_world: (batch, 3) positions in world frame.
        site_xpos: (batch, 3) site origin in world frame.
        site_xmat: (batch, 9) site rotation matrix (row-major).

    Returns:
        (batch, 3) positions in site-local frame.
    """
    delta = pos_world - site_xpos  # (batch, 3)
    rot = site_xmat.reshape(-1, 3, 3)  # (batch, 3, 3)
    # R^T @ delta for each batch element
    local = jnp.einsum("bij,bj->bi", rot, delta)
    return local


def _surface_projection_batch(
    local_xyz: jnp.ndarray,
    tip_radius_m: jnp.ndarray,
    surface_half_length_m: jnp.ndarray,
) -> jnp.ndarray:
    """Cylindrical + hemispherical surface projection for a batch.

    Mirrors ``geometry.surface_projection_xy`` from CPU code.

    Args:
        local_xyz: (batch, 3) positions in sensor-local frame.
        tip_radius_m: Scalar tip radius.
        surface_half_length_m: Scalar half-length of sensing surface.

    Returns:
        (batch, 2) array of [x_arc, y_surface] per element.
    """
    radius = jnp.maximum(tip_radius_m, 1e-6)
    half_len = jnp.maximum(surface_half_length_m, 0.0)

    x = local_xyz[:, 0]
    y = local_xyz[:, 1]
    z = local_xyz[:, 2]

    theta = jnp.arctan2(y, x)  # (batch,)

    # Cylindrical region: |z| <= half_len
    x_arc_cyl = radius * theta
    y_surf_cyl = jnp.clip(z, -half_len, half_len)

    # Upper hemisphere: z > half_len
    h_upper = jnp.maximum(0.0, z - half_len)
    t_upper = jnp.clip(h_upper / radius, 0.0, 1.0)
    w_upper = jnp.sqrt(jnp.maximum(0.0, 1.0 - t_upper * t_upper))
    x_arc_upper = radius * theta * w_upper
    y_surf_upper = half_len + radius * t_upper

    # Lower hemisphere: z < -half_len
    h_lower = jnp.maximum(0.0, -half_len - z)
    t_lower = jnp.clip(h_lower / radius, 0.0, 1.0)
    w_lower = jnp.sqrt(jnp.maximum(0.0, 1.0 - t_lower * t_lower))
    x_arc_lower = radius * theta * w_lower
    y_surf_lower = -half_len - radius * t_lower

    # Select region per element
    in_cyl = jnp.abs(z) <= half_len
    in_upper = z > half_len

    x_arc = jnp.where(in_cyl, x_arc_cyl,
                       jnp.where(in_upper, x_arc_upper, x_arc_lower))
    y_surf = jnp.where(in_cyl, y_surf_cyl,
                        jnp.where(in_upper, y_surf_upper, y_surf_lower))

    return jnp.stack([x_arc, y_surf], axis=1)


def surface_projection_xy_jax(
    local_xyz: jnp.ndarray,
    tip_radius_m: float,
    surface_half_length_m: float,
) -> jnp.ndarray:
    """Single-element surface projection for testing.

    Args:
        local_xyz: (3,) position in sensor-local frame.
        tip_radius_m: Tip radius in metres.
        surface_half_length_m: Half-length of sensing surface.

    Returns:
        (2,) array of [x_arc, y_surface].
    """
    batched = _surface_projection_batch(
        local_xyz[None, :],
        jnp.float32(tip_radius_m),
        jnp.float32(surface_half_length_m),
    )
    return batched[0]
