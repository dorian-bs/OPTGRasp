"""Train and export A2 surrogate artifact from localization probe data.

Usage:
    python run/model_validation/train_a2_surrogate.py [--localize-mat PATH] [--artifact-out PATH]

Role in runtime architecture:
    Trains an MLP surrogate model on 1000-probe localization data and exports
    an NPZ artifact for runtime use by the A2 sensor model.
Key collaborators:
    - `robot_grasp.config.paths.DATA_DIR`
    - `robot_grasp.config.paths.PLOTS_DIR`
    - `robot_grasp.config.paths.ROOT_DIR`
    - `robot_grasp.config.runtime_logging.configure_runtime_logging`
Invariants and safety constraints:
    - Keep behavior deterministic for fixed inputs and fixed scenario state.
    - Keep interfaces explicit and avoid hidden compatibility shims.
"""


from __future__ import annotations

import argparse
import json
import logging
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Sequence

import numpy as np
import scipy.io as sio
from sklearn.decomposition import PCA
from sklearn.metrics import mean_squared_error
from sklearn.model_selection import train_test_split
from sklearn.neural_network import MLPRegressor

from robot_grasp.config.paths import DATA_DIR, PLOTS_DIR, ROOT_DIR, ensure_dirs
from robot_grasp.config.runtime_logging import configure_runtime_logging, log_event
from robot_grasp.robotics.sensing import defaults as sensor_defaults


logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class TrainConfig:
    """Implement TrainConfig behavior."""
    localize_mat: Path
    artifact_out: Path
    report_out: Path
    output_dim: int
    rank_components: int
    hidden_layers: tuple[int, ...]
    learning_rate_init: float
    alpha: float
    max_iter: int
    random_seed: int
    input_scale_xy_m: float
    input_scale_depth_m: float
    force_to_depth_m_per_n: float


@dataclass(frozen=True)
class TrainResult:
    """Implement TrainResult behavior."""
    n_samples: int
    n_channels_total: int
    n_channels_selected: int
    split_train: int
    split_val: int
    split_test: int
    rmse_val: float
    rmse_test: float
    nrmse_test: float
    model_iterations: int
    selected_channels: list[int]


def _parse_hidden_layers(raw: str) -> tuple[int, ...]:
    vals = []
    for token in str(raw).split(","):
        token = token.strip()
        if not token:
            continue
        vals.append(max(1, int(token)))
    if not vals:
        return (100, 50, 20)
    return tuple(vals)


def _default_localize_mat() -> Path:
    return DATA_DIR / "surrogate" / "data" / "A2.mat"


def _default_artifact_out() -> Path:
    rel = Path(sensor_defaults.DEFAULT_SURROGATE_ARTIFACT_REL_PATH)
    if rel.is_absolute():
        return rel
    return ROOT_DIR / rel


def _default_report_out() -> Path:
    return PLOTS_DIR / "model_validation_reports" / "a2_surrogate_model_validation_report.json"


def parse_args() -> TrainConfig:
    """Parse args."""
    parser = argparse.ArgumentParser(description="Train and export A2 surrogate artifact from 1000-probe localization data")
    parser.add_argument("--localize-mat", type=Path, default=_default_localize_mat(), help="Path to Localize/A2.mat")
    parser.add_argument("--artifact-out", type=Path, default=_default_artifact_out(), help="Output NPZ artifact path")
    parser.add_argument("--report-out", type=Path, default=_default_report_out(), help="Output JSON training report path")
    parser.add_argument("--output-dim", type=int, default=256, help="Number of ranked channels to model")
    parser.add_argument("--rank-components", type=int, default=32, help="PCA components used for channel ranking")
    parser.add_argument("--hidden-layers", type=str, default="100,50,20", help="Comma-separated MLP hidden sizes")
    parser.add_argument("--learning-rate-init", type=float, default=1e-3, help="Initial learning rate")
    parser.add_argument("--alpha", type=float, default=1e-4, help="L2 regularization strength")
    parser.add_argument("--max-iter", type=int, default=500, help="Max MLP iterations")
    parser.add_argument("--random-seed", type=int, default=42, help="Random seed")
    parser.add_argument(
        "--input-scale-xy-m",
        type=float,
        default=sensor_defaults.DEFAULT_SURROGATE_INPUT_SCALE_XY_M,
        help="Feature normalization scale for x/y (meters)",
    )
    parser.add_argument(
        "--input-scale-depth-m",
        type=float,
        default=sensor_defaults.DEFAULT_SURROGATE_INPUT_SCALE_DEPTH_M,
        help="Feature normalization scale for depth (meters)",
    )
    parser.add_argument(
        "--force-to-depth-m-per-n",
        type=float,
        default=sensor_defaults.DEFAULT_SURROGATE_FORCE_TO_DEPTH_M_PER_N,
        help="Depth proxy mapping from force when only force is available",
    )

    args = parser.parse_args()
    return TrainConfig(
        localize_mat=Path(args.localize_mat),
        artifact_out=Path(args.artifact_out),
        report_out=Path(args.report_out),
        output_dim=max(1, int(args.output_dim)),
        rank_components=max(1, int(args.rank_components)),
        hidden_layers=_parse_hidden_layers(args.hidden_layers),
        learning_rate_init=max(1e-6, float(args.learning_rate_init)),
        alpha=max(0.0, float(args.alpha)),
        max_iter=max(10, int(args.max_iter)),
        random_seed=int(args.random_seed),
        input_scale_xy_m=max(1e-9, float(args.input_scale_xy_m)),
        input_scale_depth_m=max(1e-9, float(args.input_scale_depth_m)),
        force_to_depth_m_per_n=max(0.0, float(args.force_to_depth_m_per_n)),
    )


def _load_localize_dataset(path: Path) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    if not path.exists():
        raise FileNotFoundError(f"Localization dataset not found: {path}")

    payload = sio.loadmat(path)
    for key in ("befores", "durings", "forces", "locations"):
        if key not in payload:
            raise KeyError(f"Expected key '{key}' in localization MAT file: {path}")

    befores = np.asarray(payload["befores"], dtype=np.float64)
    durings = np.asarray(payload["durings"], dtype=np.float64)
    forces = np.asarray(payload["forces"], dtype=np.float64).reshape(-1)
    locations_mm = np.asarray(payload["locations"], dtype=np.float64)

    if befores.shape != durings.shape:
        raise ValueError(f"Shape mismatch: befores{befores.shape} vs durings{durings.shape}")
    if befores.ndim != 2:
        raise ValueError(f"Expected 2D channel matrices, got shape {befores.shape}")
    if locations_mm.ndim != 2 or locations_mm.shape[1] != 2:
        raise ValueError(f"Expected locations shape (N,2), got {locations_mm.shape}")

    n = befores.shape[0]
    if forces.shape[0] != n or locations_mm.shape[0] != n:
        raise ValueError(
            "Sample count mismatch across befores/durings/forces/locations: "
            f"{befores.shape[0]}/{durings.shape[0]}/{forces.shape[0]}/{locations_mm.shape[0]}"
        )

    # Ground-truth signal response at contact for each probe.
    signal_delta = durings - befores
    return signal_delta, forces, locations_mm


def _rank_channels_by_pca(y_train: np.ndarray, rank_components: int) -> np.ndarray:
    n_samples, n_channels = y_train.shape
    n_comp = max(1, min(int(rank_components), n_samples, n_channels))

    pca = PCA(n_components=n_comp, random_state=0)
    pca.fit(y_train)

    coeff = np.asarray(pca.components_, dtype=np.float64).T  # (channels, components)
    weights = np.asarray(pca.explained_variance_ratio_, dtype=np.float64).reshape(1, -1)
    score = np.sum(np.abs(coeff) * weights, axis=1)
    return np.argsort(score)[::-1]


def _build_features(
    locations_mm: np.ndarray,
    forces_n: np.ndarray,
    *,
    force_to_depth_m_per_n: float,
    input_scale_xy_m: float,
    input_scale_depth_m: float,
) -> np.ndarray:
    xy_m = np.asarray(locations_mm, dtype=np.float64) / 1000.0
    depth_m = np.maximum(0.0, np.asarray(forces_n, dtype=np.float64).reshape(-1)) * float(force_to_depth_m_per_n)

    x = np.empty((xy_m.shape[0], 3), dtype=np.float64)
    x[:, 0] = xy_m[:, 0] / float(input_scale_xy_m)
    x[:, 1] = xy_m[:, 1] / float(input_scale_xy_m)
    x[:, 2] = depth_m / float(input_scale_depth_m)
    return x


def _split_indices(n_samples: int, random_seed: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    idx = np.arange(n_samples, dtype=np.int64)
    idx_train, idx_tmp = train_test_split(idx, test_size=0.2, random_state=random_seed, shuffle=True)
    idx_val, idx_test = train_test_split(idx_tmp, test_size=0.5, random_state=random_seed, shuffle=True)
    return idx_train, idx_val, idx_test


def _fit_model(cfg: TrainConfig, x: np.ndarray, y: np.ndarray) -> tuple[MLPRegressor, TrainResult, np.ndarray]:
    n_samples, n_channels_total = y.shape
    idx_train, idx_val, idx_test = _split_indices(n_samples, cfg.random_seed)

    x_train = x[idx_train]
    x_val = x[idx_val]
    x_test = x[idx_test]

    y_train_full = y[idx_train]
    y_val_full = y[idx_val]
    y_test_full = y[idx_test]

    channel_rank = _rank_channels_by_pca(y_train_full, cfg.rank_components)
    n_keep = min(cfg.output_dim, n_channels_total)
    selected = channel_rank[:n_keep]

    y_train = y_train_full[:, selected]
    y_val = y_val_full[:, selected]
    y_test = y_test_full[:, selected]

    model = MLPRegressor(
        hidden_layer_sizes=cfg.hidden_layers,
        activation="tanh",
        solver="adam",
        learning_rate_init=cfg.learning_rate_init,
        alpha=cfg.alpha,
        max_iter=cfg.max_iter,
        random_state=cfg.random_seed,
        early_stopping=True,
        validation_fraction=0.1,
        n_iter_no_change=25,
    )
    model.fit(x_train, y_train)

    pred_val = model.predict(x_val)
    pred_test = model.predict(x_test)

    rmse_val = float(np.sqrt(mean_squared_error(y_val, pred_val)))
    rmse_test = float(np.sqrt(mean_squared_error(y_test, pred_test)))
    denom = float(np.std(y_test))
    nrmse_test = rmse_test / (denom + 1e-12)

    result = TrainResult(
        n_samples=int(n_samples),
        n_channels_total=int(n_channels_total),
        n_channels_selected=int(n_keep),
        split_train=int(idx_train.size),
        split_val=int(idx_val.size),
        split_test=int(idx_test.size),
        rmse_val=rmse_val,
        rmse_test=rmse_test,
        nrmse_test=float(nrmse_test),
        model_iterations=int(getattr(model, "n_iter_", -1)),
        selected_channels=[int(i) for i in selected.tolist()],
    )
    return model, result, selected


def _export_artifact(path: Path, model: MLPRegressor, output_dim: int, selected_channels: Sequence[int]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)

    payload: dict[str, np.ndarray] = {
        "output_dim": np.array(int(output_dim), dtype=np.int64),
        "selected_channels": np.asarray(list(selected_channels), dtype=np.int64),
    }

    for idx, (weights, biases) in enumerate(zip(model.coefs_, model.intercepts_)):
        payload[f"weights_{idx}"] = np.asarray(weights, dtype=np.float64)
        payload[f"biases_{idx}"] = np.asarray(biases, dtype=np.float64).reshape(-1)

    np.savez(path, **payload)


def _write_report(path: Path, cfg: TrainConfig, result: TrainResult) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    report = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "config": {
            **asdict(cfg),
            "localize_mat": str(cfg.localize_mat),
            "artifact_out": str(cfg.artifact_out),
            "report_out": str(cfg.report_out),
            "hidden_layers": list(cfg.hidden_layers),
        },
        "result": asdict(result),
    }
    path.write_text(json.dumps(report, indent=2), encoding="utf-8")


def main() -> int:
    """Run the module entrypoint."""
    ensure_dirs()
    configure_runtime_logging(component="a2_surrogate_training")
    cfg = parse_args()
    log_event(
        logger,
        logging.INFO,
        "a2_surrogate_training_start",
        "Starting A2 surrogate training",
        localize_mat=str(cfg.localize_mat),
        artifact_out=str(cfg.artifact_out),
        report_out=str(cfg.report_out),
        output_dim=int(cfg.output_dim),
    )

    y_delta, forces_n, locations_mm = _load_localize_dataset(cfg.localize_mat)
    x = _build_features(
        locations_mm,
        forces_n,
        force_to_depth_m_per_n=cfg.force_to_depth_m_per_n,
        input_scale_xy_m=cfg.input_scale_xy_m,
        input_scale_depth_m=cfg.input_scale_depth_m,
    )

    model, result, selected = _fit_model(cfg, x, y_delta)

    _export_artifact(cfg.artifact_out, model, result.n_channels_selected, selected)
    _write_report(cfg.report_out, cfg, result)
    log_event(
        logger,
        logging.INFO,
        "a2_surrogate_training_done",
        "A2 surrogate training completed",
        samples=int(result.n_samples),
        channels_selected=int(result.n_channels_selected),
        rmse_val=float(result.rmse_val),
        rmse_test=float(result.rmse_test),
        nrmse_test=float(result.nrmse_test),
    )

    print("A2 surrogate training complete")
    print(f"- dataset: {cfg.localize_mat}")
    print(f"- samples: {result.n_samples}")
    print(f"- channels selected: {result.n_channels_selected} / {result.n_channels_total}")
    print(f"- split train/val/test: {result.split_train}/{result.split_val}/{result.split_test}")
    print(f"- val rmse: {result.rmse_val:.6f}")
    print(f"- test rmse: {result.rmse_test:.6f}")
    print(f"- test nrmse: {result.nrmse_test:.3f}")
    print(f"- artifact: {cfg.artifact_out}")
    print(f"- report: {cfg.report_out}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
