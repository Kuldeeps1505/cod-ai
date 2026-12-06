"""Analysis helpers for the CoD AI planned within-subject study."""

from __future__ import annotations

from itertools import combinations
from typing import Any

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf
from sklearn.metrics import cohen_kappa_score


RATING_COLUMNS = {"trial_id", "rater_id", "requirement_id", "score"}
TRIAL_COLUMNS = {
    "trial_id",
    "participant_pseudonym",
    "condition",
    "task_id",
    "task_set",
    "period",
    "t_start",
    "t_accept",
    "g_prov",
    "g_real",
    "g_log",
    "v",
}
VALID_SCORES = {0.0, 0.5, 1.0}


def _require_columns(frame: pd.DataFrame, required: set[str], label: str) -> None:
    missing = required - set(frame.columns)
    if missing:
        raise ValueError(f"{label} is missing required columns: {', '.join(sorted(missing))}")


def validate_ratings(ratings: pd.DataFrame) -> pd.DataFrame:
    _require_columns(ratings, RATING_COLUMNS, "Ratings")
    frame = ratings.copy()
    frame["score"] = pd.to_numeric(frame["score"], errors="raise")
    if frame[list(RATING_COLUMNS)].isna().any().any():
        raise ValueError("Ratings contain missing required values.")
    if not set(frame["score"].unique()).issubset(VALID_SCORES):
        raise ValueError("Scores must be one of 0, 0.5, or 1.")
    if frame.duplicated(["trial_id", "rater_id", "requirement_id"]).any():
        raise ValueError("Each trial, rater, and requirement combination must be unique.")

    requirements_by_rater = frame.groupby(["trial_id", "rater_id"])["requirement_id"].agg(
        lambda values: frozenset(values)
    )
    for trial_id, ratings_for_trial in requirements_by_rater.groupby(level="trial_id"):
        if len(set(ratings_for_trial)) != 1:
            raise ValueError(f"Raters must score the same requirements for trial {trial_id}.")
    return frame


def compute_rater_rcs(
    ratings: pd.DataFrame,
    requirement_weights: dict[str, float] | None = None,
) -> pd.DataFrame:
    frame = validate_ratings(ratings)
    requirements = set(frame["requirement_id"])
    if requirement_weights is None:
        weights = {requirement: 1.0 for requirement in requirements}
    else:
        if set(requirement_weights) != requirements:
            raise ValueError("Weights must be supplied for exactly the rated requirements.")
        if any(not np.isfinite(weight) or weight <= 0 for weight in requirement_weights.values()):
            raise ValueError("Requirement weights must be finite and greater than zero.")
        weights = requirement_weights

    frame["weight"] = frame["requirement_id"].map(weights)
    frame["weighted_score"] = frame["score"] * frame["weight"]
    grouped = frame.groupby(["trial_id", "rater_id"], as_index=False).agg(
        weighted_score=("weighted_score", "sum"),
        total_weight=("weight", "sum"),
    )
    grouped["rater_RCS"] = grouped["weighted_score"] / grouped["total_weight"]
    return grouped[["trial_id", "rater_id", "rater_RCS"]]


def compute_rcs(
    ratings: pd.DataFrame,
    requirement_weights: dict[str, float] | None = None,
) -> pd.DataFrame:
    per_rater = compute_rater_rcs(ratings, requirement_weights)
    return per_rater.groupby("trial_id", as_index=False)["rater_RCS"].mean().rename(
        columns={"rater_RCS": "RCS"}
    )


def gate_statistics(trials: pd.DataFrame) -> pd.DataFrame:
    _require_columns(
        trials,
        {"trial_id", "condition", "g_prov", "g_real", "g_log", "v"},
        "Trials",
    )
    frame = trials.copy()
    if frame["trial_id"].isna().any() or frame["trial_id"].duplicated().any():
        raise ValueError("Trials must have unique, non-empty trial_id values.")
    if frame["condition"].isna().any() or not set(frame["condition"]).issubset({"A", "B"}):
        raise ValueError("Condition must contain only A or B.")
    for column in ("g_prov", "g_real", "g_log", "v"):
        values = pd.to_numeric(frame[column], errors="raise")
        if values.isna().any() or not set(values.unique()).issubset({0, 1}):
            raise ValueError(f"{column} must contain only 0 or 1.")
        frame[column] = values.astype(int)
    expected_gate = frame["g_prov"] * frame["g_real"] * frame["g_log"]
    if not frame["v"].equals(expected_gate):
        raise ValueError("v must equal g_prov * g_real * g_log.")
    return frame.groupby("condition", as_index=False).agg(
        n_trials=("v", "size"),
        gate_passed=("v", "sum"),
        gate_failed=("v", lambda values: int((values == 0).sum())),
        failure_rate=("v", lambda values: float(1 - values.mean())),
        provider_failures=("g_prov", lambda values: int((values == 0).sum())),
        placeholder_trials=("g_real", lambda values: int((values == 0).sum())),
        incomplete_logs=("g_log", lambda values: int((values == 0).sum())),
    )


def _crossed_mixed_model(frame: pd.DataFrame, outcome: str) -> dict[str, Any]:
    required = TRIAL_COLUMNS | {outcome}
    _require_columns(frame, required, "Model data")
    model_data = frame.dropna(
        subset=[
            outcome,
            "participant_pseudonym",
            "task_id",
            "condition",
            "task_set",
            "period",
        ]
    ).copy()
    if model_data.empty:
        raise ValueError("No complete observations are available for the mixed-effects model.")

    formula = f"{outcome} ~ C(condition) + period + C(task_set)"
    model_data["_all_rows"] = "all"
    model = smf.mixedlm(
        formula,
        model_data,
        groups=model_data["_all_rows"],
        re_formula="0",
        vc_formula={
            "participant": "0 + C(participant_pseudonym)",
            "task": "0 + C(task_id)",
        },
    )
    result = model.fit(reml=True, method="lbfgs")
    coefficients = {key: float(value) for key, value in result.fe_params.items()}
    standard_errors = {key: float(value) for key, value in result.bse_fe.items()}
    p_values = {
        key: float(result.pvalues[key])
        for key in result.fe_params.index
    }
    variance_components = [float(value) for value in result.vcomp]
    estimates = [
        *coefficients.values(),
        *standard_errors.values(),
        *p_values.values(),
        *variance_components,
        float(result.scale),
    ]
    if not np.isfinite(estimates).all():
        raise RuntimeError(
            "The mixed-effects model returned non-finite estimates; review convergence diagnostics."
        )
    return {
        "formula": formula + " + (1|participant_pseudonym) + (1|task_id)",
        "estimation": "REML",
        "optimizer": "lbfgs",
        "converged": bool(result.converged),
        "n_observations": int(result.nobs),
        "coefficients": coefficients,
        "standard_errors": standard_errors,
        "p_values": p_values,
        "variance_components": variance_components,
        "residual_variance": float(result.scale),
    }


def fit_primary_model(trial_scores: pd.DataFrame) -> dict[str, Any]:
    return _crossed_mixed_model(trial_scores, "RCS")


def paired_dz(
    trial_scores: pd.DataFrame,
    n_bootstrap: int = 10_000,
    seed: int = 2026,
) -> dict[str, float | int]:
    _require_columns(
        trial_scores,
        {"participant_pseudonym", "condition", "RCS"},
        "Trial scores",
    )
    if n_bootstrap < 1:
        raise ValueError("n_bootstrap must be positive.")
    paired = trial_scores.groupby(
        ["participant_pseudonym", "condition"], as_index=False
    )["RCS"].mean().pivot(
        index="participant_pseudonym",
        columns="condition",
        values="RCS",
    )
    if not {"A", "B"}.issubset(paired.columns):
        raise ValueError("Both conditions A and B are required for paired d_z.")
    paired = paired.dropna(subset=["A", "B"])
    differences = (paired["B"] - paired["A"]).to_numpy(dtype=float)
    if len(differences) < 2:
        raise ValueError("At least two complete participant pairs are required for d_z.")
    standard_deviation = float(np.std(differences, ddof=1))
    if standard_deviation == 0:
        raise ValueError("Paired differences have zero variance; d_z is undefined.")
    effect = float(np.mean(differences) / standard_deviation)

    rng = np.random.default_rng(seed)
    samples = rng.choice(differences, size=(n_bootstrap, len(differences)), replace=True)
    sample_std = samples.std(axis=1, ddof=1)
    valid = sample_std > 0
    if not valid.any():
        raise ValueError("All bootstrap samples have zero variance; the CI is undefined.")
    bootstrap_effects = samples[valid].mean(axis=1) / sample_std[valid]
    lower, upper = np.percentile(bootstrap_effects, [2.5, 97.5])
    return {
        "contrast": "B - A",
        "n_participants": int(len(differences)),
        "d_z": effect,
        "ci_95_lower": float(lower),
        "ci_95_upper": float(upper),
        "bootstrap_replicates": int(n_bootstrap),
        "valid_bootstrap_replicates": int(valid.sum()),
        "undefined_bootstrap_replicates": int((~valid).sum()),
        "seed": int(seed),
    }


def icc_2_1(ratings: pd.DataFrame) -> float:
    per_rater = compute_rater_rcs(ratings)
    matrix = per_rater.pivot(index="trial_id", columns="rater_id", values="rater_RCS")
    if matrix.isna().any().any() or matrix.shape[0] < 2 or matrix.shape[1] < 2:
        raise ValueError("ICC(2,1) requires a complete matrix with at least two trials and raters.")
    values = matrix.to_numpy(dtype=float)
    n_subjects, n_raters = values.shape
    grand_mean = float(values.mean())
    subject_means = values.mean(axis=1)
    rater_means = values.mean(axis=0)
    ms_subject = n_raters * float(((subject_means - grand_mean) ** 2).sum()) / (n_subjects - 1)
    ms_rater = n_subjects * float(((rater_means - grand_mean) ** 2).sum()) / (n_raters - 1)
    residuals = values - subject_means[:, None] - rater_means[None, :] + grand_mean
    ms_error = float((residuals**2).sum()) / ((n_subjects - 1) * (n_raters - 1))
    denominator = (
        ms_subject
        + (n_raters - 1) * ms_error
        + n_raters * (ms_rater - ms_error) / n_subjects
    )
    if denominator == 0:
        raise ValueError("ICC(2,1) is undefined because its denominator is zero.")
    return float((ms_subject - ms_error) / denominator)


def weighted_kappa_by_requirement(ratings: pd.DataFrame) -> pd.DataFrame:
    frame = validate_ratings(ratings)
    frame["category"] = (frame["score"] * 2).astype(int)
    results: list[dict[str, Any]] = []
    for requirement_id, subset in frame.groupby("requirement_id"):
        matrix = subset.pivot(index="trial_id", columns="rater_id", values="category")
        if matrix.isna().any().any() or matrix.shape[1] < 2:
            raise ValueError(
                f"Weighted kappa requires complete ratings from at least two raters for {requirement_id}."
            )
        pair_values = [
            cohen_kappa_score(
                matrix[left].to_numpy(),
                matrix[right].to_numpy(),
                labels=[0, 1, 2],
                weights="linear",
            )
            for left, right in combinations(matrix.columns, 2)
        ]
        finite_values = [float(value) for value in pair_values if np.isfinite(value)]
        results.append({
            "requirement_id": requirement_id,
            "weighted_kappa_linear": (
                float(np.mean(finite_values)) if finite_values else None
            ),
            "rater_pairs": len(pair_values),
            "estimable_pairs": len(finite_values),
            "n_trials": int(matrix.shape[0]),
        })
    return pd.DataFrame(results)


def fit_log_time_model(trials: pd.DataFrame) -> dict[str, Any]:
    _require_columns(trials, TRIAL_COLUMNS, "Trials")
    frame = trials.copy()
    start = pd.to_datetime(frame["t_start"], utc=True, errors="raise")
    accepted = pd.to_datetime(frame["t_accept"], utc=True, errors="raise")
    seconds = (accepted - start).dt.total_seconds()
    if seconds.isna().any() or (seconds <= 0).any():
        raise ValueError("Every t_accept must occur after t_start.")
    frame["log_time_seconds"] = np.log(seconds)
    return _crossed_mixed_model(frame, "log_time_seconds")


def sensitivity_scores(
    trials: pd.DataFrame,
    trial_scores: pd.DataFrame,
) -> pd.DataFrame:
    _require_columns(trials, {"trial_id", "v"}, "Trials")
    joined = trials.merge(trial_scores[["trial_id", "RCS"]], on="trial_id", how="left")
    if joined["v"].isna().any():
        raise ValueError("Gate status v must be present for every trial.")
    gate_passed = pd.to_numeric(joined["v"], errors="raise") == 1
    if joined.loc[gate_passed, "RCS"].isna().any():
        raise ValueError("Gate-passing trials must have a rated RCS.")
    joined["RCS"] = joined["RCS"].where(gate_passed, 0.0)
    return joined


def analyze_study(
    trials: pd.DataFrame,
    ratings: pd.DataFrame,
    n_bootstrap: int = 10_000,
    seed: int = 2026,
) -> dict[str, Any]:
    _require_columns(trials, TRIAL_COLUMNS, "Trials")
    clean_ratings = validate_ratings(ratings)
    scores = compute_rcs(clean_ratings)
    trial_scores = trials.merge(scores, on="trial_id", how="inner", validate="one_to_one")
    sensitivity = sensitivity_scores(trials, scores)
    return {
        "gate_statistics": gate_statistics(trials).to_dict(orient="records"),
        "primary_mixed_effects": fit_primary_model(trial_scores),
        "paired_effect_size": paired_dz(trial_scores, n_bootstrap, seed),
        "icc_2_1": icc_2_1(clean_ratings),
        "weighted_kappa_by_requirement": weighted_kappa_by_requirement(
            clean_ratings
        ).to_dict(orient="records"),
        "log_time_mixed_effects": fit_log_time_model(trials),
        "sensitivity_gate_failures_zero": _crossed_mixed_model(
            sensitivity, "RCS"
        ),
    }
