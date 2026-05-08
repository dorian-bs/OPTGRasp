---
type: prompt
status: active
updated: 2026-04-27
tags: [optimization, cmaes, categorical, encoding]
depends-on: [prompt-1, prompt-4]
---

# Prompt 5 -- Categorical-Aware CMA Encoding

> **Read first:** `shared-context.md`, audit sections 2.3 and 1.3 row 8,
> `src/robot_grasp/optimization/core/evolution.py:266-326` (continuous gene
> spec + encode/decode), `src/robot_grasp/optimization/core/engine.py`
> categorical mutation block.

## Objective

Move categorical genes into the CMA-ES vector so the covariance can learn
correlations between categorical choices and continuous-gene optima.

## Encoding

Each categorical gene with K options becomes a probability simplex of K-1
normalised coordinates using a softmax over (K-1) free dimensions plus an
implicit zero pivot. At decode time, sample a category from the softmax
distribution.

For a categorical with options `[a, b, c]`:
  - Vector adds 2 entries `(z_b, z_c)`.
  - Logits `[0, z_b, z_c]` -> softmax -> probability vector.
  - Decode: sample once with the candidate's RNG, store the sampled token
    in the dict. The softmax distribution itself is the gene; the sampled
    token is the phenotype.

## Spec

1. Add `categorical_gene_specs(...)` to `evolution.py` returning a list of
   `{"key": str, "options": tuple[str, ...], "n_dims": int}` entries.
2. Extend `candidate_to_vector` and `vector_to_candidate` to handle
   categorical blocks.
3. Update `cmaes_next_population` to operate on the longer vector. No
   change to the math itself.
4. Replace independent Bernoulli categorical mutation with the new
   simplex encoding when CMA-ES is active. Keep the Bernoulli path for
   the GA branch (prompt 2).
5. Migration: persisted evolution histories that lack the new categorical
   slots reset cleanly (delete the old history if shape mismatch).

## Files

- `src/robot_grasp/optimization/core/evolution.py`.
- `src/robot_grasp/optimization/core/engine.py` (CMA-ES path only).
- `src/robot_grasp/optimization/variables/registry.py` (categorical
  options table).

## Tests

- `src/tests/test_categorical_simplex_encoding.py`:
  - Encode -> decode roundtrip preserves the chosen token's probability
    rank.
  - With a uniform vector, sampled tokens are uniform within statistical
    noise.
  - When the vector strongly favours one option, that option is sampled
    >95% of the time.
  - The CMA-ES vector dimensionality matches the sum of continuous +
    `(K-1)` per categorical.

## Verification

```bash
PYTHONPATH=src python -m pytest src/tests/test_categorical_simplex_encoding.py -q
PYTHONPATH=src python -m pytest src/tests -k "optim or cmaes or evolution or fitness or cross_validation" -q
```

## Out of scope

- Mixed-integer relaxation (prompt 6).
- Pareto archive (prompt 3).
