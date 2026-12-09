"""Shared utilities for Milestone 12 reproducible ML training, evaluation, chart generation, and artifact security."""

import hashlib
import json
import re
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple
import joblib
import numpy as np

from backend.app.core.config import settings


def model_artifact_dir(tenant_id: str, model_name: str, version_tag: str) -> tuple[Path, Path]:
    """Resolves and validates tenant-isolated storage/models/<tenant>/<model>/<version>/ path."""
    safe_tenant = re.sub(r"[^A-Za-z0-9_-]", "_", tenant_id)
    safe_ver = re.sub(r"[^A-Za-z0-9._-]", "_", version_tag)
    rel = Path(safe_tenant) / model_name / safe_ver / "model_artifact.json"
    base_dir = settings.MODEL_ARTIFACT_DIR.resolve()
    target = (base_dir / rel).resolve()
    if base_dir not in target.parents:
        raise ValueError("Model artifact path escapes storage root.")
    target.parent.mkdir(parents=True, exist_ok=True)
    return target, rel


def save_trained_artifacts(
    tenant_id: str,
    model_name: str,
    version_tag: str,
    artifact_payload: Dict[str, Any],
    manifest_payload: Dict[str, Any],
    pipeline_obj: Optional[Any] = None,
) -> tuple[str, str]:
    """Persists trusted .joblib pipeline, JSON metadata artifact, and experiment manifest under storage/models/."""
    target_json, rel_json = model_artifact_dir(tenant_id, model_name, version_tag)
    artifact_dir = target_json.parent

    if pipeline_obj is not None:
        pipeline_path = artifact_dir / "model_pipeline.joblib"
        joblib.dump(pipeline_obj, pipeline_path, compress=3)
        pipeline_sha = hashlib.sha256(pipeline_path.read_bytes()).hexdigest().lower()
        artifact_payload["pipeline_file"] = "model_pipeline.joblib"
        artifact_payload["pipeline_sha256"] = pipeline_sha
        manifest_payload["pipeline_sha256"] = pipeline_sha

    raw_bytes = json.dumps(artifact_payload, indent=2, sort_keys=True, default=str).encode("utf-8")
    target_json.write_bytes(raw_bytes)
    sha256 = hashlib.sha256(raw_bytes).hexdigest().lower()

    manifest_path = artifact_dir / "experiment_manifest.json"
    manifest_payload["artifact_sha256"] = sha256
    manifest_path.write_text(json.dumps(manifest_payload, indent=2, sort_keys=True, default=str), encoding="utf-8")
    return rel_json.as_posix(), sha256


def verify_and_load_pipeline(artifact_json_path: Path, artifact_meta: Dict[str, Any]) -> Optional[Any]:
    """Loads internal .joblib pipeline ONLY after validating path containment and SHA-256 checksum."""
    rel_pipe = artifact_meta.get("pipeline_file")
    expected_sha = artifact_meta.get("pipeline_sha256")
    if not rel_pipe or not expected_sha:
        return None

    base_dir = settings.MODEL_ARTIFACT_DIR.resolve()
    pipe_path = (artifact_json_path.parent / rel_pipe).resolve()
    if base_dir not in pipe_path.parents or not pipe_path.exists():
        return None

    actual_sha = hashlib.sha256(pipe_path.read_bytes()).hexdigest().lower()
    if actual_sha != str(expected_sha).lower():
        raise ValueError(f"Trusted pipeline integrity check failed for {pipe_path.name}.")

    return joblib.load(pipe_path)


def compute_wape(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    denom = float(np.sum(np.abs(y_true)))
    if denom <= 1e-9:
        return 0.0
    return float(np.sum(np.abs(y_true - y_pred)) / denom * 100.0)


def compute_smape(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    denom = np.abs(y_true) + np.abs(y_pred)
    mask = denom > 1e-9
    if not np.any(mask):
        return 0.0
    return float(np.mean(2.0 * np.abs(y_true[mask] - y_pred[mask]) / denom[mask]) * 100.0)


def compute_mase(y_true: np.ndarray, y_pred: np.ndarray, y_naive_baseline: np.ndarray) -> float:
    mae_model = float(np.mean(np.abs(y_true - y_pred)))
    mae_base = float(np.mean(np.abs(y_true - y_naive_baseline)))
    if mae_base <= 1e-9:
        return 1.0
    return float(mae_model / mae_base)


def bootstrap_metric_ci(
    y_true: np.ndarray,
    y_score: np.ndarray,
    metric_fn: Callable[[np.ndarray, np.ndarray], float],
    n_resamples: int = 300,
    seed: int = 42,
) -> Tuple[float, float]:
    """Non-parametric stratified bootstrap 95% confidence interval for classification/regression metrics."""
    rng = np.random.default_rng(seed)
    n = len(y_true)
    if n < 10:
        val = float(metric_fn(y_true, y_score))
        return val, val
    vals: List[float] = []
    for _ in range(n_resamples):
        idx = rng.integers(0, n, size=n)
        yt, ys = y_true[idx], y_score[idx]
        if len(np.unique(yt)) < 2 and metric_fn.__name__ in ("roc_auc_score", "average_precision_score"):
            continue
        try:
            vals.append(float(metric_fn(yt, ys)))
        except Exception:
            continue
    if not vals:
        val = float(metric_fn(y_true, y_score))
        return val, val
    return float(np.percentile(vals, 2.5)), float(np.percentile(vals, 97.5))
