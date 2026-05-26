"""Optimization engine helpers extracted from UIOptimizationMixin.

Role in runtime architecture:
    Provides pure-function equivalents of candidate generation, mutation,
    CMA-ES population breeding, scenario sequencing, and timing helpers
    that were previously bound to the UI mixin.  Both the dashboard and
    the headless runner delegate to these functions.
Key collaborators:
    - ``robot_grasp.optimization.core.defaults`` (constants / bounds)
    - ``robot_grasp.optimization.core.evolution``  (vector/clip utilities)
    - ``robot_grasp.optimization.variables.registry`` (controller gene spec)
    - ``robot_grasp.robotics.sensing.defaults``     (sensor canonicalization)
Invariants and safety constraints:
    - No imports from ``robot_grasp.ui`` are allowed in this module.
    - Candidate dictionaries returned must always be clipped to valid ranges.
"""

from __future__ import annotations

import logging
from typing import Any, Sequence

import numpy as np

from robot_grasp.config.runtime_logging import log_event
from robot_grasp.optimization.core import defaults as opt_defaults
from robot_grasp.optimization.core.evolution import (
    candidate_to_vector,
    clip_candidate,
    continuous_gene_specs,
    covariance_condition_number,
    material_presets_for_family,
    material_ranges_for_family,
    psd_covariance,
    sample_uniform,
    vector_to_candidate,
)
from robot_grasp.optimization.variables.registry import (
    CONTROLLER_GENE_ORDER,
    CONTROLLER_INTEGER_GENES,
    CONTROLLER_NUMERIC_GENES,
    controller_default_fixed_values,
)
from robot_grasp.robotics.sensing import defaults as sensor_defaults
from robot_grasp.robotics.sensing.costs import (
    DEFAULT_NOISE_QUALITY_PRESET,
    canonical_noise_quality_preset,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Scenario helpers
# ---------------------------------------------------------------------------

def evaluation_scenario_sequence(
    candidate: dict,
    scenario_pool: Sequence[str] | None,
) -> list[str]:
    """Build de-duplicated, ordered scenario evaluation list."""

    seen: set[str] = set()
    ordered_pool: list[str] = []
    for value in list(scenario_pool or []):
        scenario_id = str(value or "").strip()
        if not scenario_id or scenario_id in seen:
            continue
        ordered_pool.append(scenario_id)
        seen.add(scenario_id)

    if ordered_pool:
        return ordered_pool

    fallback = str(
        candidate.get("scenario_id", opt_defaults.DEFAULT_SCENARIO_ID)
        or opt_defaults.DEFAULT_SCENARIO_ID
    )
    return [fallback]


# ---------------------------------------------------------------------------
# Timing helpers
# ---------------------------------------------------------------------------

def optimization_eval_poll_sleep_s(speed_scale: float) -> float:
    """Return optimization polling sleep with high-speed scaling support."""

    scale = max(1e-6, speed_scale)
    return max(opt_defaults.OPTIMIZATION_EVAL_POLL_SLEEP_FLOOR_S, opt_defaults.OPTIMIZATION_EVAL_POLL_SLEEP_BASE_S / scale)


def optimization_segment_wall_timeout_s(
    sub_segment_duration: float,
    speed_scale: float,
) -> float:
    """Return watchdog timeout that still scales for high speed factors."""

    duration_s = max(1e-3, sub_segment_duration)
    scale = max(1e-6, speed_scale)
    return max(opt_defaults.OPTIMIZATION_SEGMENT_WALL_TIMEOUT_FLOOR_S, (duration_s / scale) * opt_defaults.OPTIMIZATION_SEGMENT_WALL_TIMEOUT_SAFETY_FACTOR)


# ---------------------------------------------------------------------------
# Candidate generation
# ---------------------------------------------------------------------------

def _resolve_noise_quality_preset(rng, candidate, noise_quality_cfg):
    """Stamp a candidate with a canonical ``noise_quality_preset`` token.

    ``noise_quality_cfg`` keys:
        * ``coevolve`` (bool) — when True, sample from ``presets``.
        * ``presets`` (list[str]) — canonical preset tokens to choose from.
        * ``fixed`` (str) — preset to apply when not coevolving.
    """

    cfg = dict(noise_quality_cfg or {})
    if bool(cfg.get("coevolve", False)):
        presets = [str(p) for p in list(cfg.get("presets", []) or []) if str(p)]
        if presets:
            return canonical_noise_quality_preset(str(rng.choice(presets)))
        return canonical_noise_quality_preset(DEFAULT_NOISE_QUALITY_PRESET)
    return canonical_noise_quality_preset(cfg.get("fixed", DEFAULT_NOISE_QUALITY_PRESET))


def random_candidate(
    rng,
    sensor_groups: Sequence,
    families: Sequence[str],
    scenarios: Sequence[str],
    young_range: tuple[float, float],
    damping_range: tuple[float, float],
    poisson_range: tuple[float, float],
    material_cfg: dict[str, Any],
    controller_cfg: dict[str, Any],
    noise_quality_cfg: dict[str, Any] | None = None,
    *,
    family: str | None = None,
) -> dict[str, Any]:
    """Generate a fully random candidate within the configured search space.

    When ``family`` is provided it pins the candidate to that sensor family;
    otherwise a family is sampled uniformly from ``families``. Split-population
    mode keeps the sampled family fixed; genome mode may mutate it later as a
    categorical gene.
    """

    resolved_family = str(family) if family is not None else str(rng.choice(families))
    candidate: dict[str, Any] = {
        "sensor_group": list(rng.choice(sensor_groups)),
        "family": resolved_family,
        "scenario_id": str(rng.choice(scenarios)),
        "tip_body": sensor_defaults.canonical_tip_body_type(
            material_cfg.get("tip_body", sensor_defaults.DEFAULT_TIP_BODY_TYPE)
        ),
        "noise_quality_preset": _resolve_noise_quality_preset(rng, None, noise_quality_cfg),
    }
    tip_young_range, tip_damping_range, tip_poisson_range = material_ranges_for_family(
        resolved_family,
        young_range,
        damping_range,
        poisson_range,
        material_cfg,
    )
    if str(material_cfg.get("mode", "continuous")) == "continuous":
        if bool(material_cfg.get("enabled", True)):
            candidate["young"] = sample_uniform(rng, tip_young_range[0], tip_young_range[1])
            candidate["damping"] = sample_uniform(rng, tip_damping_range[0], tip_damping_range[1])
            candidate["poisson"] = sample_uniform(rng, tip_poisson_range[0], tip_poisson_range[1])
        else:
            candidate["young"] = float(material_cfg.get("fixed_young", tip_young_range[0]))
            candidate["damping"] = float(material_cfg.get("fixed_damping", tip_damping_range[0]))
            candidate["poisson"] = float(material_cfg.get("fixed_poisson", tip_poisson_range[0]))
    else:
        if bool(material_cfg.get("enabled", True)):
            profile = str(rng.choice(material_presets_for_family(resolved_family, material_cfg)))
        else:
            profile = str(material_cfg.get("fixed_profile", sensor_defaults.DEFAULT_TIP_MATERIAL_PROFILE))
        candidate["tip_material_profile"] = sensor_defaults.canonical_tip_material_profile(profile)

    if bool(material_cfg.get("enabled", True)):
        candidate["object_young"] = sample_uniform(rng, young_range[0], young_range[1])
        candidate["object_damping"] = sample_uniform(rng, damping_range[0], damping_range[1])
        candidate["object_poisson"] = sample_uniform(rng, poisson_range[0], poisson_range[1])
    else:
        fixed_object = opt_defaults.object_material_continuous_from_preset(
            material_cfg.get("fixed_object_preset", opt_defaults.DEFAULT_OBJECT_MATERIAL_PRESET)
        )
        candidate["object_young"] = float(fixed_object.get("young", opt_defaults.OPT_YOUNG_MIN))
        candidate["object_damping"] = float(fixed_object.get("damping", opt_defaults.OPT_DAMPING_MIN))
        candidate["object_poisson"] = float(fixed_object.get("poisson", opt_defaults.OPT_POISSON_MIN))

    if bool(controller_cfg.get("enabled", False)):
        opt_genes = set(controller_cfg.get("opt_genes", set()))
        fixed = dict(controller_cfg.get("fixed", {}))
        fixed_defaults = controller_default_fixed_values()
        for gene in CONTROLLER_GENE_ORDER:
            if gene == "controller_type":
                if gene in opt_genes:
                    candidate[gene] = str(rng.choice(controller_cfg.get("types", [opt_defaults.DEFAULT_CONTROLLER_TYPE])))
                else:
                    candidate[gene] = str(fixed.get(gene, fixed_defaults[gene]))
                continue
            if gene == "controller_input_filter_method":
                if gene in opt_genes:
                    candidate[gene] = str(rng.choice(controller_cfg.get(gene, [opt_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_METHOD])))
                else:
                    candidate[gene] = str(fixed.get(gene, fixed_defaults[gene]))
                continue
            if gene not in CONTROLLER_NUMERIC_GENES:
                continue

            bounds = controller_cfg.get(gene)
            if gene in opt_genes and isinstance(bounds, (tuple, list)) and len(bounds) >= 2:
                sampled = sample_uniform(rng, bounds[0], bounds[1])
                if gene in CONTROLLER_INTEGER_GENES:
                    candidate[gene] = int(round(sampled))
                else:
                    candidate[gene] = float(sampled)
                continue

            fallback = fixed.get(gene, fixed_defaults[gene])
            if gene in CONTROLLER_INTEGER_GENES:
                candidate[gene] = int(fallback)
            else:
                candidate[gene] = float(fallback)
    else:
        candidate.update(dict(controller_cfg.get("fixed_manual", {}) or {}))

    return clip_candidate(candidate)


def mutate_candidate(
    rng,
    base: dict[str, Any],
    sensor_groups: Sequence,
    families: Sequence[str],
    scenarios: Sequence[str],
    young_range: tuple[float, float],
    damping_range: tuple[float, float],
    poisson_range: tuple[float, float],
    material_cfg: dict[str, Any],
    controller_cfg: dict[str, Any],
    mutation_ratio: float,
    noise_quality_cfg: dict[str, Any] | None = None,
    *,
    evolve_family: bool = False,
) -> dict[str, Any]:
    """Mutate an existing candidate within configured search bounds."""

    out = dict(base)
    family_options = [str(f) for f in list(families or []) if str(f)]
    resolved_family = str(out.get("family", family_options[0] if family_options else "ideal") or "ideal")
    out["tip_body"] = sensor_defaults.canonical_tip_body_type(
        out.get("tip_body", material_cfg.get("tip_body", sensor_defaults.DEFAULT_TIP_BODY_TYPE))
    )
    nq_cfg = dict(noise_quality_cfg or {})
    if bool(nq_cfg.get("coevolve", False)) and rng.random() < 0.2:
        out["noise_quality_preset"] = _resolve_noise_quality_preset(rng, out, nq_cfg)
    elif "noise_quality_preset" not in out:
        out["noise_quality_preset"] = _resolve_noise_quality_preset(rng, out, nq_cfg)
    else:
        out["noise_quality_preset"] = canonical_noise_quality_preset(out.get("noise_quality_preset"))

    if rng.random() < 0.2:
        out["sensor_group"] = list(rng.choice(sensor_groups))
    if bool(evolve_family) and family_options and resolved_family not in family_options:
        out["family"] = str(rng.choice(family_options))
        resolved_family = str(out["family"])
    elif bool(evolve_family) and len(family_options) > 1 and rng.random() < 0.2:
        out["family"] = str(rng.choice(family_options))
        resolved_family = str(out["family"])
    else:
        out["family"] = resolved_family
    if rng.random() < 0.3:
        out["scenario_id"] = str(rng.choice(scenarios))

    tip_young_range, tip_damping_range, tip_poisson_range = material_ranges_for_family(
        resolved_family,
        young_range,
        damping_range,
        poisson_range,
        material_cfg,
    )
    young_span = max(1.0, float(tip_young_range[1] - tip_young_range[0]))
    damping_span = max(1e-6, float(tip_damping_range[1] - tip_damping_range[0]))
    poisson_span = max(1e-6, float(tip_poisson_range[1] - tip_poisson_range[0]))
    object_young_span = max(1.0, float(young_range[1] - young_range[0]))
    object_damping_span = max(1e-6, float(damping_range[1] - damping_range[0]))
    object_poisson_span = max(1e-6, float(poisson_range[1] - poisson_range[0]))

    if str(material_cfg.get("mode", "continuous")) == "continuous":
        if bool(material_cfg.get("enabled", True)):
            out["young"] = float(out.get("young", tip_young_range[0])) + rng.normalvariate(0.0, mutation_ratio * young_span)
            out["damping"] = float(out.get("damping", tip_damping_range[0])) + rng.normalvariate(0.0, mutation_ratio * damping_span)
            out["poisson"] = float(out.get("poisson", tip_poisson_range[0])) + rng.normalvariate(0.0, mutation_ratio * poisson_span)
        else:
            out["young"] = float(material_cfg.get("fixed_young", tip_young_range[0]))
            out["damping"] = float(material_cfg.get("fixed_damping", tip_damping_range[0]))
            out["poisson"] = float(material_cfg.get("fixed_poisson", tip_poisson_range[0]))
    elif bool(material_cfg.get("enabled", True)):
        allowed_profiles = material_presets_for_family(resolved_family, material_cfg)
        if rng.random() < 0.2:
            out["tip_material_profile"] = str(rng.choice(allowed_profiles))
        else:
            current_profile = sensor_defaults.canonical_tip_material_profile(
                out.get("tip_material_profile", allowed_profiles[0])
            )
            out["tip_material_profile"] = str(current_profile if current_profile in allowed_profiles else allowed_profiles[0])
    else:
        out["tip_material_profile"] = str(material_cfg.get("fixed_profile", sensor_defaults.DEFAULT_TIP_MATERIAL_PROFILE))

    if bool(material_cfg.get("enabled", True)):
        out["object_young"] = float(out.get("object_young", young_range[0])) + rng.normalvariate(0.0, mutation_ratio * object_young_span)
        out["object_damping"] = float(out.get("object_damping", damping_range[0])) + rng.normalvariate(0.0, mutation_ratio * object_damping_span)
        out["object_poisson"] = float(out.get("object_poisson", poisson_range[0])) + rng.normalvariate(0.0, mutation_ratio * object_poisson_span)
    else:
        fixed_object = opt_defaults.object_material_continuous_from_preset(
            material_cfg.get("fixed_object_preset", opt_defaults.DEFAULT_OBJECT_MATERIAL_PRESET)
        )
        out["object_young"] = float(fixed_object.get("young", opt_defaults.OPT_YOUNG_MIN))
        out["object_damping"] = float(fixed_object.get("damping", opt_defaults.OPT_DAMPING_MIN))
        out["object_poisson"] = float(fixed_object.get("poisson", opt_defaults.OPT_POISSON_MIN))

    if bool(controller_cfg.get("enabled", False)):
        opt_genes = set(controller_cfg.get("opt_genes", set()))
        if ("controller_type" in opt_genes) and rng.random() < 0.2:
            out["controller_type"] = str(rng.choice(controller_cfg["types"]))
        if ("controller_input_filter_method" in opt_genes) and rng.random() < 0.2:
            out["controller_input_filter_method"] = str(rng.choice(controller_cfg["controller_input_filter_method"]))

        for key in CONTROLLER_NUMERIC_GENES:
            bounds = controller_cfg.get(key)
            if key not in opt_genes or not isinstance(bounds, (tuple, list)) or len(bounds) < 2:
                continue
            lo, hi = float(bounds[0]), float(bounds[1])
            span = max(1e-9, float(hi - lo))
            curr = float(out.get(key, lo))
            mutated = curr + rng.normalvariate(0.0, mutation_ratio * span)
            if key in CONTROLLER_INTEGER_GENES:
                out[key] = int(round(mutated))
            else:
                out[key] = float(mutated)

    out = clip_candidate(out)
    if str(material_cfg.get("mode", "continuous")) == "continuous":
        out["young"] = float(np.clip(out["young"], tip_young_range[0], tip_young_range[1]))
        out["damping"] = float(np.clip(out["damping"], tip_damping_range[0], tip_damping_range[1]))
        out["poisson"] = float(np.clip(out["poisson"], tip_poisson_range[0], tip_poisson_range[1]))

    if bool(material_cfg.get("enabled", True)):
        out["object_young"] = float(np.clip(float(out.get("object_young", young_range[0])), young_range[0], young_range[1]))
        out["object_damping"] = float(np.clip(float(out.get("object_damping", damping_range[0])), damping_range[0], damping_range[1]))
        out["object_poisson"] = float(np.clip(float(out.get("object_poisson", poisson_range[0])), poisson_range[0], poisson_range[1]))

    if bool(controller_cfg.get("enabled", False)):
        for key in CONTROLLER_NUMERIC_GENES:
            bounds = controller_cfg.get(key)
            if not isinstance(bounds, (tuple, list)) or len(bounds) < 2:
                continue
            lo, hi = float(bounds[0]), float(bounds[1])
            if key in CONTROLLER_INTEGER_GENES:
                out[key] = int(np.clip(int(out.get(key, lo)), int(lo), int(hi)))
            else:
                out[key] = float(np.clip(float(out.get(key, lo)), lo, hi))
    else:
        out.update(dict(controller_cfg.get("fixed_manual", {}) or {}))

    return out


# ---------------------------------------------------------------------------
# CMA-ES population breeding
# ---------------------------------------------------------------------------

def cmaes_next_population_for_family(
    rng,
    family: str,
    scored: Sequence[dict[str, Any]],
    pop_size: int,
    elite_count: int,
    sensor_groups: Sequence,
    scenarios: Sequence[str],
    young_range: tuple[float, float],
    damping_range: tuple[float, float],
    poisson_range: tuple[float, float],
    material_cfg: dict[str, Any],
    controller_cfg: dict[str, Any],
    cma_state: dict[str, Any],
    cma_params: dict[str, float],
    mutation_ratio: float,
    noise_quality_cfg: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Breed next generation for a single sensor family.

    Every candidate emitted has ``candidate["family"] == family``. ``cma_state``
    is mutated in place with the family's updated ``mean`` / ``cov``. Only
    ``scored`` entries whose candidate's family matches ``family`` should be
    passed in; the caller is responsible for partitioning.

    *cma_params* carries pre-resolved hyperparameters:
    ``elite_frac``, ``mean_lr``, ``cov_lr``, ``step_scale``,
    ``cov_reg``, ``category_mut_prob``.
    """

    resolved_family = str(family)
    families_list = [resolved_family]
    elites = [dict(item.get("candidate", {}) or {}) for item in list(scored or [])[:int(max(1, elite_count))]]
    if not elites:
        return []

    specs = continuous_gene_specs(
        young_range,
        damping_range,
        poisson_range,
        material_cfg,
        controller_cfg,
        family=resolved_family,
    )
    if not specs:
        next_population = [dict(c, family=resolved_family) for c in elites]
        while len(next_population) < int(pop_size):
            parent = dict(rng.choice(elites))
            parent["family"] = resolved_family
            child = mutate_candidate(
                rng,
                parent,
                sensor_groups,
                families_list,
                scenarios,
                young_range,
                damping_range,
                poisson_range,
                material_cfg,
                controller_cfg,
                mutation_ratio,
                noise_quality_cfg=noise_quality_cfg,
            )
            child["family"] = resolved_family
            next_population.append(child)
        return next_population

    elite_frac = float(cma_params.get("elite_frac", 0.35))
    mean_lr = float(cma_params.get("mean_lr", 0.60))
    cov_lr = float(cma_params.get("cov_lr", 0.30))
    step_scale = float(cma_params.get("step_scale", 0.35))
    cov_reg = float(cma_params.get("cov_reg", 1e-5))
    category_mut_prob = float(cma_params.get("category_mut_prob", 0.20))

    elite_for_cov_n = max(int(max(1, round(float(pop_size) * elite_frac))), int(elite_count))
    elite_for_cov = [dict(item.get("candidate", {}) or {}) for item in list(scored or [])[:elite_for_cov_n]]

    X = np.asarray([candidate_to_vector(c, specs) for c in elite_for_cov], dtype=np.float64)
    d = int(X.shape[1])
    base_diag = np.full(d, 0.01, dtype=np.float64)

    elite_mean = np.mean(X, axis=0)
    if X.shape[0] >= 2:
        elite_cov = np.cov(X, rowvar=False)
    else:
        elite_cov = np.diag(base_diag)

    prev_mean = cma_state.get("mean")
    prev_cov = cma_state.get("cov")
    if prev_mean is None or np.asarray(prev_mean).shape != elite_mean.shape:
        new_mean = elite_mean
    else:
        new_mean = ((1.0 - mean_lr) * np.asarray(prev_mean, dtype=np.float64)) + (mean_lr * elite_mean)

    if prev_cov is None or np.asarray(prev_cov).shape != np.asarray(elite_cov).shape:
        mixed_cov = np.asarray(elite_cov, dtype=np.float64)
    else:
        mixed_cov = ((1.0 - cov_lr) * np.asarray(prev_cov, dtype=np.float64)) + (cov_lr * np.asarray(elite_cov, dtype=np.float64))

    diag_anchor = max(1e-12, float(np.mean(base_diag)))
    reg_cov = np.asarray(mixed_cov, dtype=np.float64) + ((cov_reg * diag_anchor) * np.eye(d, dtype=np.float64))
    new_cov = psd_covariance(reg_cov, diag_floor=diag_anchor * 1e-6)
    if new_cov is None:
        new_cov = np.diag(base_diag)

    cma_state["mean"] = np.asarray(new_mean, dtype=np.float64)
    cma_state["cov"] = np.asarray(new_cov, dtype=np.float64)

    sample_cov = psd_covariance((step_scale ** 2) * np.asarray(new_cov, dtype=np.float64), diag_floor=diag_anchor * 1e-6)
    if sample_cov is None:
        sample_cov = np.diag(np.maximum((step_scale ** 2) * base_diag, 1e-12))

    children_n = max(0, int(pop_size) - len(elites))
    np_rng = np.random.default_rng(int(rng.randrange(2**32 - 1)))
    samples = (
        np_rng.multivariate_normal(
            np.asarray(new_mean, dtype=np.float64),
            np.asarray(sample_cov, dtype=np.float64),
            size=children_n,
        )
        if children_n > 0
        else np.zeros((0, d), dtype=np.float64)
    )

    next_population = []
    for elite in elites:
        clipped = clip_candidate(dict(elite))
        clipped["family"] = resolved_family
        next_population.append(clipped)
    opt_genes = set(controller_cfg.get("opt_genes", set())) if bool(controller_cfg.get("enabled", False)) else set()
    for i in range(children_n):
        parent = dict(rng.choice(elites))
        child = vector_to_candidate(parent, specs, samples[i])

        if rng.random() < category_mut_prob:
            child["sensor_group"] = list(rng.choice(sensor_groups))
        # family is the partition key — pin, never sample.
        child["family"] = resolved_family
        if rng.random() < category_mut_prob:
            child["scenario_id"] = str(rng.choice(scenarios))

        if str(material_cfg.get("mode", "continuous")) == "preset_subset":
            allowed_profiles = material_presets_for_family(resolved_family, material_cfg)
            if bool(material_cfg.get("enabled", True)) and (rng.random() < category_mut_prob):
                child["tip_material_profile"] = str(rng.choice(allowed_profiles))
            elif bool(material_cfg.get("enabled", True)):
                current_profile = sensor_defaults.canonical_tip_material_profile(
                    child.get("tip_material_profile", allowed_profiles[0])
                )
                child["tip_material_profile"] = str(current_profile if current_profile in allowed_profiles else allowed_profiles[0])
            elif not bool(material_cfg.get("enabled", True)):
                child["tip_material_profile"] = str(material_cfg.get("fixed_profile", sensor_defaults.DEFAULT_TIP_MATERIAL_PROFILE))

        if not bool(material_cfg.get("enabled", True)):
            fixed_object = opt_defaults.object_material_continuous_from_preset(
                material_cfg.get("fixed_object_preset", opt_defaults.DEFAULT_OBJECT_MATERIAL_PRESET)
            )
            child["object_young"] = float(fixed_object.get("young", opt_defaults.OPT_YOUNG_MIN))
            child["object_damping"] = float(fixed_object.get("damping", opt_defaults.OPT_DAMPING_MIN))
            child["object_poisson"] = float(fixed_object.get("poisson", opt_defaults.OPT_POISSON_MIN))

        if bool(controller_cfg.get("enabled", False)) and ("controller_type" in opt_genes) and (rng.random() < category_mut_prob):
            child["controller_type"] = str(rng.choice(controller_cfg.get("types", [opt_defaults.DEFAULT_CONTROLLER_TYPE])))

        nq_cfg = dict(noise_quality_cfg or {})
        if bool(nq_cfg.get("coevolve", False)) and (rng.random() < category_mut_prob):
            child["noise_quality_preset"] = _resolve_noise_quality_preset(rng, child, nq_cfg)
        elif "noise_quality_preset" not in child:
            child["noise_quality_preset"] = _resolve_noise_quality_preset(rng, child, nq_cfg)

        clipped_child = clip_candidate(child)
        clipped_child["family"] = resolved_family
        next_population.append(clipped_child)

    return next_population


def _clip_candidate_to_configured_space(
    candidate: dict[str, Any],
    family: str,
    young_range: tuple[float, float],
    damping_range: tuple[float, float],
    poisson_range: tuple[float, float],
    material_cfg: dict[str, Any],
    controller_cfg: dict[str, Any],
) -> dict[str, Any]:
    """Clip a candidate against family-specific material and controller bounds."""

    out = clip_candidate(dict(candidate))
    resolved_family = str(family or out.get("family", "ideal") or "ideal")
    out["family"] = resolved_family
    tip_young_range, tip_damping_range, tip_poisson_range = material_ranges_for_family(
        resolved_family,
        young_range,
        damping_range,
        poisson_range,
        material_cfg,
    )
    if str(material_cfg.get("mode", "continuous")) == "continuous":
        out["young"] = float(np.clip(float(out.get("young", tip_young_range[0])), tip_young_range[0], tip_young_range[1]))
        out["damping"] = float(np.clip(float(out.get("damping", tip_damping_range[0])), tip_damping_range[0], tip_damping_range[1]))
        out["poisson"] = float(np.clip(float(out.get("poisson", tip_poisson_range[0])), tip_poisson_range[0], tip_poisson_range[1]))

    if bool(material_cfg.get("enabled", True)):
        out["object_young"] = float(np.clip(float(out.get("object_young", young_range[0])), young_range[0], young_range[1]))
        out["object_damping"] = float(np.clip(float(out.get("object_damping", damping_range[0])), damping_range[0], damping_range[1]))
        out["object_poisson"] = float(np.clip(float(out.get("object_poisson", poisson_range[0])), poisson_range[0], poisson_range[1]))

    if bool(controller_cfg.get("enabled", False)):
        for key in CONTROLLER_NUMERIC_GENES:
            bounds = controller_cfg.get(key)
            if not isinstance(bounds, (tuple, list)) or len(bounds) < 2:
                continue
            lo, hi = float(bounds[0]), float(bounds[1])
            if key in CONTROLLER_INTEGER_GENES:
                out[key] = int(np.clip(int(out.get(key, lo)), int(lo), int(hi)))
            else:
                out[key] = float(np.clip(float(out.get(key, lo)), lo, hi))
    return out


def cmaes_next_generation_with_family_gene(
    rng: Any,
    scored: Sequence[dict[str, Any]],
    pop_size: int,
    elite_count: int,
    active_families: Sequence[str],
    sensor_groups: Sequence,
    scenarios: Sequence[str],
    young_range: tuple[float, float],
    damping_range: tuple[float, float],
    poisson_range: tuple[float, float],
    material_cfg: dict[str, Any],
    controller_cfg: dict[str, Any],
    cma_state: dict[str, Any],
    cma_params: dict[str, float],
    mutation_ratio: float,
    noise_quality_cfg: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Breed one CMA-ES population where sensor family is a categorical gene."""

    family_options = [str(f) for f in list(active_families or []) if str(f)]
    if not family_options:
        return []

    elites = [dict(item.get("candidate", {}) or {}) for item in list(scored or [])[:int(max(1, elite_count))]]
    if not elites:
        return []

    specs = continuous_gene_specs(
        young_range,
        damping_range,
        poisson_range,
        material_cfg,
        controller_cfg,
        families=family_options,
    )
    if not specs:
        next_population = []
        for elite in elites[:int(pop_size)]:
            elite_family = str(elite.get("family", family_options[0]) or family_options[0])
            if elite_family not in family_options:
                elite_family = str(rng.choice(family_options))
            next_population.append(_clip_candidate_to_configured_space(
                elite,
                elite_family,
                young_range,
                damping_range,
                poisson_range,
                material_cfg,
                controller_cfg,
            ))
        while len(next_population) < int(pop_size):
            parent = dict(rng.choice(elites))
            child = mutate_candidate(
                rng,
                parent,
                sensor_groups,
                family_options,
                scenarios,
                young_range,
                damping_range,
                poisson_range,
                material_cfg,
                controller_cfg,
                mutation_ratio,
                noise_quality_cfg=noise_quality_cfg,
                evolve_family=True,
            )
            next_population.append(child)
        return next_population

    elite_frac = float(cma_params.get("elite_frac", 0.35))
    mean_lr = float(cma_params.get("mean_lr", 0.60))
    cov_lr = float(cma_params.get("cov_lr", 0.30))
    step_scale = float(cma_params.get("step_scale", 0.35))
    cov_reg = float(cma_params.get("cov_reg", 1e-5))
    category_mut_prob = float(cma_params.get("category_mut_prob", 0.20))

    elite_for_cov_n = max(int(max(1, round(float(pop_size) * elite_frac))), int(elite_count))
    elite_for_cov = [dict(item.get("candidate", {}) or {}) for item in list(scored or [])[:elite_for_cov_n]]

    X = np.asarray([candidate_to_vector(c, specs) for c in elite_for_cov], dtype=np.float64)
    d = int(X.shape[1])
    base_diag = np.full(d, 0.01, dtype=np.float64)

    elite_mean = np.mean(X, axis=0)
    if X.shape[0] >= 2:
        elite_cov = np.cov(X, rowvar=False)
    else:
        elite_cov = np.diag(base_diag)

    prev_mean = cma_state.get("mean")
    prev_cov = cma_state.get("cov")
    if prev_mean is None or np.asarray(prev_mean).shape != elite_mean.shape:
        new_mean = elite_mean
    else:
        new_mean = ((1.0 - mean_lr) * np.asarray(prev_mean, dtype=np.float64)) + (mean_lr * elite_mean)

    if prev_cov is None or np.asarray(prev_cov).shape != np.asarray(elite_cov).shape:
        mixed_cov = np.asarray(elite_cov, dtype=np.float64)
    else:
        mixed_cov = ((1.0 - cov_lr) * np.asarray(prev_cov, dtype=np.float64)) + (cov_lr * np.asarray(elite_cov, dtype=np.float64))

    diag_anchor = max(1e-12, float(np.mean(base_diag)))
    reg_cov = np.asarray(mixed_cov, dtype=np.float64) + ((cov_reg * diag_anchor) * np.eye(d, dtype=np.float64))
    new_cov = psd_covariance(reg_cov, diag_floor=diag_anchor * 1e-6)
    if new_cov is None:
        new_cov = np.diag(base_diag)

    cma_state["mean"] = np.asarray(new_mean, dtype=np.float64)
    cma_state["cov"] = np.asarray(new_cov, dtype=np.float64)

    sample_cov = psd_covariance((step_scale ** 2) * np.asarray(new_cov, dtype=np.float64), diag_floor=diag_anchor * 1e-6)
    if sample_cov is None:
        sample_cov = np.diag(np.maximum((step_scale ** 2) * base_diag, 1e-12))

    children_n = max(0, int(pop_size) - len(elites))
    np_rng = np.random.default_rng(int(rng.randrange(2**32 - 1)))
    samples = (
        np_rng.multivariate_normal(
            np.asarray(new_mean, dtype=np.float64),
            np.asarray(sample_cov, dtype=np.float64),
            size=children_n,
        )
        if children_n > 0
        else np.zeros((0, d), dtype=np.float64)
    )

    next_population = []
    for elite in elites[:int(pop_size)]:
        elite_family = str(elite.get("family", family_options[0]) or family_options[0])
        if elite_family not in family_options:
            elite_family = str(rng.choice(family_options))
        next_population.append(_clip_candidate_to_configured_space(
            elite,
            elite_family,
            young_range,
            damping_range,
            poisson_range,
            material_cfg,
            controller_cfg,
        ))

    opt_genes = set(controller_cfg.get("opt_genes", set())) if bool(controller_cfg.get("enabled", False)) else set()
    for i in range(children_n):
        parent = dict(rng.choice(elites))
        child = vector_to_candidate(parent, specs, samples[i])

        if rng.random() < category_mut_prob:
            child["sensor_group"] = list(rng.choice(sensor_groups))
        child_family = str(child.get("family", parent.get("family", family_options[0])) or family_options[0])
        if child_family not in family_options:
            child_family = str(rng.choice(family_options))
        elif len(family_options) > 1 and rng.random() < category_mut_prob:
            child_family = str(rng.choice(family_options))
        child["family"] = child_family
        if rng.random() < category_mut_prob:
            child["scenario_id"] = str(rng.choice(scenarios))

        if str(material_cfg.get("mode", "continuous")) == "preset_subset":
            allowed_profiles = material_presets_for_family(child_family, material_cfg)
            if bool(material_cfg.get("enabled", True)) and (rng.random() < category_mut_prob):
                child["tip_material_profile"] = str(rng.choice(allowed_profiles))
            elif bool(material_cfg.get("enabled", True)):
                current_profile = sensor_defaults.canonical_tip_material_profile(
                    child.get("tip_material_profile", allowed_profiles[0])
                )
                child["tip_material_profile"] = str(current_profile if current_profile in allowed_profiles else allowed_profiles[0])
            elif not bool(material_cfg.get("enabled", True)):
                child["tip_material_profile"] = str(material_cfg.get("fixed_profile", sensor_defaults.DEFAULT_TIP_MATERIAL_PROFILE))

        if not bool(material_cfg.get("enabled", True)):
            fixed_object = opt_defaults.object_material_continuous_from_preset(
                material_cfg.get("fixed_object_preset", opt_defaults.DEFAULT_OBJECT_MATERIAL_PRESET)
            )
            child["object_young"] = float(fixed_object.get("young", opt_defaults.OPT_YOUNG_MIN))
            child["object_damping"] = float(fixed_object.get("damping", opt_defaults.OPT_DAMPING_MIN))
            child["object_poisson"] = float(fixed_object.get("poisson", opt_defaults.OPT_POISSON_MIN))

        if bool(controller_cfg.get("enabled", False)) and ("controller_type" in opt_genes) and (rng.random() < category_mut_prob):
            child["controller_type"] = str(rng.choice(controller_cfg.get("types", [opt_defaults.DEFAULT_CONTROLLER_TYPE])))

        nq_cfg = dict(noise_quality_cfg or {})
        if bool(nq_cfg.get("coevolve", False)) and (rng.random() < category_mut_prob):
            child["noise_quality_preset"] = _resolve_noise_quality_preset(rng, child, nq_cfg)
        elif "noise_quality_preset" not in child:
            child["noise_quality_preset"] = _resolve_noise_quality_preset(rng, child, nq_cfg)

        next_population.append(_clip_candidate_to_configured_space(
            child,
            child_family,
            young_range,
            damping_range,
            poisson_range,
            material_cfg,
            controller_cfg,
        ))

    return next_population


def split_population_across_families(
    total_pop: int,
    active_families: Sequence[str],
) -> dict[str, int]:
    """Distribute *total_pop* across *active_families* as evenly as possible.

    Returns a dict mapping family → integer population count. Remainder
    seats are handed out in order so the partition is deterministic.
    """

    fams = [str(f) for f in list(active_families or []) if str(f)]
    if not fams:
        raise ValueError("active_families must contain at least one family")
    n = int(max(0, total_pop))
    base, rem = divmod(n, len(fams))
    out: dict[str, int] = {}
    for idx, fam in enumerate(fams):
        out[fam] = int(base + (1 if idx < rem else 0))
    return out


def cmaes_next_generation_multi_family(
    rng,
    scored_by_family: dict[str, Sequence[dict[str, Any]]],
    pop_size: int,
    elite_count: int,
    active_families: Sequence[str],
    sensor_groups: Sequence,
    scenarios: Sequence[str],
    young_range: tuple[float, float],
    damping_range: tuple[float, float],
    poisson_range: tuple[float, float],
    material_cfg: dict[str, Any],
    controller_cfg: dict[str, Any],
    cma_states: dict[str, dict[str, Any]],
    cma_params: dict[str, float],
    mutation_ratio: float,
    noise_quality_cfg: dict[str, Any] | None = None,
    *,
    session_seed: int = 0,
) -> list[dict[str, Any]]:
    """Breed the next generation across all *active_families* in parallel.

    Each family's CMA-ES instance is fed only the scored candidates whose
    ``family`` field matches it (caller is responsible for partitioning). A
    per-family sub-RNG is derived from ``(session_seed, family)`` so iteration
    order over the family dict does not perturb draws.

    Returns the concatenated next-generation population. ``cma_states`` is
    mutated in place per family.
    """

    import random as _random

    splits = split_population_across_families(int(pop_size), active_families)
    elite_per_family = max(1, int(elite_count) // max(1, len(splits)))

    next_population: list[dict[str, Any]] = []
    for family, fam_pop in splits.items():
        if fam_pop <= 0:
            continue
        fam_scored = list(scored_by_family.get(family, []) or [])
        fam_state = cma_states.setdefault(family, {})
        fam_rng_seed = hash((int(session_seed), str(family), int(rng.randrange(2**32 - 1)))) & 0xFFFFFFFF
        fam_rng = _random.Random(fam_rng_seed)
        children = cmaes_next_population_for_family(
            fam_rng,
            family,
            fam_scored,
            fam_pop,
            elite_per_family,
            sensor_groups,
            scenarios,
            young_range,
            damping_range,
            poisson_range,
            material_cfg,
            controller_cfg,
            fam_state,
            cma_params,
            mutation_ratio,
            noise_quality_cfg=noise_quality_cfg,
        )
        next_population.extend(children)
    return next_population


# ---------------------------------------------------------------------------
# CMA parameter resolution
# ---------------------------------------------------------------------------

def resolve_cma_params(source: object) -> dict[str, float]:
    """Extract and clamp CMA-ES hyperparameters from *source* attributes.

    Falls back to ``opt_defaults`` for any missing attribute.
    """

    def _p(attr: str, default_name: str, min_name: str, max_name: str) -> float:
        raw = float(getattr(source, attr, getattr(opt_defaults, default_name)))
        lo = float(getattr(opt_defaults, min_name))
        hi = float(getattr(opt_defaults, max_name))
        return float(np.clip(raw, lo, hi))

    return {
        "elite_frac": _p(
            "optimization_cma_elite_frac",
            "DEFAULT_OPTIMIZATION_CMA_ELITE_FRAC",
            "OPTIMIZATION_CMA_ELITE_FRAC_MIN",
            "OPTIMIZATION_CMA_ELITE_FRAC_MAX",
        ),
        "mean_lr": _p(
            "optimization_cma_mean_lr",
            "DEFAULT_OPTIMIZATION_CMA_MEAN_LR",
            "OPTIMIZATION_CMA_MEAN_LR_MIN",
            "OPTIMIZATION_CMA_MEAN_LR_MAX",
        ),
        "cov_lr": _p(
            "optimization_cma_cov_lr",
            "DEFAULT_OPTIMIZATION_CMA_COV_LR",
            "OPTIMIZATION_CMA_COV_LR_MIN",
            "OPTIMIZATION_CMA_COV_LR_MAX",
        ),
        "step_scale": _p(
            "optimization_cma_step_scale",
            "DEFAULT_OPTIMIZATION_CMA_STEP_SCALE",
            "OPTIMIZATION_CMA_STEP_SCALE_MIN",
            "OPTIMIZATION_CMA_STEP_SCALE_MAX",
        ),
        "cov_reg": _p(
            "optimization_cma_cov_reg",
            "DEFAULT_OPTIMIZATION_CMA_COV_REG",
            "OPTIMIZATION_CMA_COV_REG_MIN",
            "OPTIMIZATION_CMA_COV_REG_MAX",
        ),
        "category_mut_prob": _p(
            "optimization_cma_category_mutation_prob",
            "DEFAULT_OPTIMIZATION_CMA_CATEGORY_MUTATION_PROB",
            "OPTIMIZATION_CMA_CATEGORY_MUTATION_PROB_MIN",
            "OPTIMIZATION_CMA_CATEGORY_MUTATION_PROB_MAX",
        ),
    }


# ---------------------------------------------------------------------------
# Convergence detection and early stopping
# ---------------------------------------------------------------------------

# Conservative defaults — easily disabled by setting patience to a very
# large value or min_generations above the total generation budget.
CONVERGENCE_FITNESS_TOLERANCE: float = 1e-4
CONVERGENCE_PATIENCE: int = 5
CONVERGENCE_MAX_CONDITION_NUMBER: float = 1e6
CONVERGENCE_MIN_GENERATIONS: int = 10


class ConvergenceDetector:
    """Track rolling fitness improvement and covariance health for early stopping.

    The detector fires when **all** of the following hold for *patience*
    consecutive generations:

    1. ``abs(best_fitness[gen] - best_fitness[gen - window]) < fitness_tolerance``
       where *window* equals *patience*.
    2. The covariance condition number ``kappa < max_condition_number``
       (i.e. the search distribution is not degenerate).
    3. At least *min_generations* have elapsed.

    Parameters:
        fitness_tolerance: Minimum absolute fitness improvement to count
            as progress.  Default ``1e-4``.
        patience: Number of consecutive stagnant generations required
            before triggering early stop.  Also used as the rolling
            look-back window.  Default ``5``.
        max_condition_number: Upper bound on covariance condition number;
            early stop is blocked while the distribution is more
            ill-conditioned than this.  Default ``1e6``.
        min_generations: Minimum number of generations that must complete
            before early stopping is eligible.  Default ``10``.
    """

    def __init__(
        self,
        *,
        fitness_tolerance: float = CONVERGENCE_FITNESS_TOLERANCE,
        patience: int = CONVERGENCE_PATIENCE,
        max_condition_number: float = CONVERGENCE_MAX_CONDITION_NUMBER,
        min_generations: int = CONVERGENCE_MIN_GENERATIONS,
    ) -> None:
        self._fitness_tolerance = float(max(0.0, fitness_tolerance))
        self._patience = int(max(1, patience))
        self._max_condition_number = float(max(1.0, max_condition_number))
        self._min_generations = int(max(0, min_generations))

        self._best_fitness_history: list[float] = []
        self._stagnant_streak: int = 0

    # -- public query properties ---------------------------------------------

    @property
    def fitness_tolerance(self) -> float:
        """Active fitness tolerance threshold."""
        return self._fitness_tolerance

    @property
    def patience(self) -> int:
        """Number of consecutive stagnant generations required."""
        return self._patience

    @property
    def max_condition_number(self) -> float:
        """Upper bound on covariance condition number."""
        return self._max_condition_number

    @property
    def min_generations(self) -> int:
        """Minimum generations before early stop eligibility."""
        return self._min_generations

    @property
    def stagnant_streak(self) -> int:
        """Current number of consecutive stagnant generations."""
        return self._stagnant_streak

    @property
    def generations_recorded(self) -> int:
        """Number of generations recorded so far."""
        return len(self._best_fitness_history)

    # -- core logic ----------------------------------------------------------

    def update(
        self,
        generation: int,
        best_fitness: float,
        cma_state: dict[str, Any] | None = None,
    ) -> bool:
        """Record a generation result and return whether to early-stop.

        Args:
            generation: Zero-based generation index.
            best_fitness: Best fitness value observed this generation.
            cma_state: CMA-ES state dict containing ``"cov"`` (the
                current covariance matrix).  When ``None`` or missing
                ``"cov"``, the covariance check is treated as passing.

        Returns:
            ``True`` if the optimization should stop early.
        """

        best_fitness = float(best_fitness)
        self._best_fitness_history.append(best_fitness)

        # --- Minimum generation gate ----------------------------------------
        if int(generation) < self._min_generations:
            self._stagnant_streak = 0
            return False

        # --- Rolling fitness improvement ------------------------------------
        window = self._patience
        history_len = len(self._best_fitness_history)
        if history_len <= window:
            self._stagnant_streak = 0
            return False

        past_fitness = self._best_fitness_history[history_len - 1 - window]
        delta = abs(best_fitness - past_fitness)
        if delta < self._fitness_tolerance:
            self._stagnant_streak += 1
        else:
            self._stagnant_streak = 0

        if self._stagnant_streak < self._patience:
            return False

        # --- Covariance health check ----------------------------------------
        if cma_state is not None:
            cov = cma_state.get("cov")
            if cov is not None:
                kappa = covariance_condition_number(cov)
                if kappa >= self._max_condition_number:
                    # Covariance is degenerate — do not stop yet.
                    return False

        # --- All conditions met — emit log and signal stop ------------------
        log_event(
            logger,
            logging.INFO,
            "cmaes_early_stop",
            "CMA-ES early stopping triggered",
            generation=int(generation),
            stagnant_streak=int(self._stagnant_streak),
            fitness_tolerance=float(self._fitness_tolerance),
            delta_fitness=float(delta),
            best_fitness=float(best_fitness),
        )
        return True

    def reset(self) -> None:
        """Clear internal state for a new optimization run."""
        self._best_fitness_history.clear()
        self._stagnant_streak = 0
