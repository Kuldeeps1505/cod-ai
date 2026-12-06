"""Unit tests using SYNTHETIC ratings and trial metadata only."""

from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from study_analysis import (
    compute_rcs,
    fit_log_time_model,
    fit_primary_model,
    gate_statistics,
    icc_2_1,
    paired_dz,
    sensitivity_scores,
    weighted_kappa_by_requirement,
)


def synthetic_frames() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Create SYNTHETIC records; these are not participant observations."""
    trial_rows = []
    rating_rows = []
    origin = datetime(2026, 1, 1, tzinfo=timezone.utc)
    for participant in range(1, 9):
        for condition in ("A", "B"):
            period = (
                1 if (participant % 2 == 1) == (condition == "A") else 2
            )
            for task_index, task_id in enumerate(
                ("SYNTHETIC-TASK-POSTER", "SYNTHETIC-TASK-PACKAGE")
            ):
                for set_index, task_set in enumerate(("X", "Y")):
                    trial_id = (
                        f"SYNTHETIC-P{participant:02d}-{condition}-{task_index}-{set_index}"
                    )
                    started = origin + timedelta(
                        days=participant,
                        hours=task_index * 4 + set_index * 2 + period,
                    )
                    gate_passed = not (
                        participant == 1 and condition == "A"
                        and task_index == 0 and set_index == 0
                    )
                    trial_rows.append({
                        "trial_id": trial_id,
                        "participant_pseudonym": f"SYNTHETIC-P{participant:02d}",
                        "condition": condition,
                        "task_id": task_id,
                        "task_set": task_set,
                        "period": period,
                        "t_start": started.isoformat(),
                        "t_accept": (
                            started + timedelta(
                                seconds=90 + participant * 13 + task_index * 19 + set_index * 7
                            )
                        ).isoformat(),
                        "g_prov": int(gate_passed),
                        "g_real": 1,
                        "g_log": 1,
                        "v": int(gate_passed),
                    })
                    for rater_index, rater_id in enumerate(
                        ("SYNTHETIC-R1", "SYNTHETIC-R2", "SYNTHETIC-R3")
                    ):
                        for requirement_index, requirement_id in enumerate(
                            ("SYNTHETIC-R-CONTENT", "SYNTHETIC-R-STYLE", "SYNTHETIC-R-TEXT")
                        ):
                            base_score = (
                                participant + task_index + set_index
                                + int(condition == "B") * (participant % 2)
                            ) % 3
                            score_index = min(
                                2,
                                max(
                                    0,
                                    base_score + requirement_index - 1 + rater_index - 1,
                                ),
                            )
                            rating_rows.append({
                                "trial_id": trial_id,
                                "rater_id": rater_id,
                                "requirement_id": requirement_id,
                                "score": score_index / 2,
                            })
    return pd.DataFrame(trial_rows), pd.DataFrame(rating_rows)


def test_rcs_uses_equal_requirement_and_rater_weights_by_default():
    ratings = pd.DataFrame([
        ("SYNTHETIC-T1", "SYNTHETIC-R1", "SYNTHETIC-REQ-A", 1.0),
        ("SYNTHETIC-T1", "SYNTHETIC-R1", "SYNTHETIC-REQ-B", 0.0),
        ("SYNTHETIC-T1", "SYNTHETIC-R2", "SYNTHETIC-REQ-A", 0.5),
        ("SYNTHETIC-T1", "SYNTHETIC-R2", "SYNTHETIC-REQ-B", 1.0),
    ], columns=["trial_id", "rater_id", "requirement_id", "score"])

    scores = compute_rcs(ratings)

    assert scores.loc[0, "RCS"] == pytest.approx(0.625)


def test_invalid_ratings_are_rejected():
    ratings = pd.DataFrame([
        ("SYNTHETIC-T1", "SYNTHETIC-R1", "SYNTHETIC-REQ-A", 0.25),
        ("SYNTHETIC-T1", "SYNTHETIC-R2", "SYNTHETIC-REQ-A", 1.0),
    ], columns=["trial_id", "rater_id", "requirement_id", "score"])

    with pytest.raises(ValueError, match="Scores must be one"):
        compute_rcs(ratings)


def test_gate_failure_rate_and_sensitivity_zero_score():
    trials, ratings = synthetic_frames()
    stats = gate_statistics(trials).set_index("condition")
    scores = compute_rcs(ratings)
    sensitivity = sensitivity_scores(trials, scores)
    failed = sensitivity[sensitivity["v"] == 0]

    assert stats.loc["A", "gate_failed"] == 1
    assert stats.loc["A", "failure_rate"] == pytest.approx(1 / 32)
    assert stats.loc["B", "failure_rate"] == 0
    assert len(failed) == 1
    assert failed.iloc[0]["RCS"] == 0


def test_gate_statistics_rejects_inconsistent_gate_value():
    trials, _ = synthetic_frames()
    trials.loc[0, "v"] = 1 - trials.loc[0, "v"]

    with pytest.raises(ValueError, match="v must equal"):
        gate_statistics(trials)


def test_reliability_metrics_and_paired_effect_are_computable():
    _, ratings = synthetic_frames()
    trials, _ = synthetic_frames()
    scores = compute_rcs(ratings)
    trial_scores = trials.merge(scores, on="trial_id")
    kappas = weighted_kappa_by_requirement(ratings)
    effect = paired_dz(trial_scores, n_bootstrap=200, seed=7)

    assert -1 <= icc_2_1(ratings) <= 1
    assert set(kappas["requirement_id"]) == set(ratings["requirement_id"])
    assert kappas["rater_pairs"].eq(3).all()
    assert effect["contrast"] == "B - A"
    assert effect["n_participants"] == 8
    assert effect["ci_95_lower"] <= effect["ci_95_upper"]


def test_primary_and_log_time_mixed_models_fit_synthetic_data():
    trials, ratings = synthetic_frames()
    trial_scores = trials.merge(compute_rcs(ratings), on="trial_id")

    primary = fit_primary_model(trial_scores)
    log_time = fit_log_time_model(trials)

    assert primary["n_observations"] == 64
    assert "C(condition)[T.B]" in primary["coefficients"]
    assert log_time["n_observations"] == 64
    assert primary["converged"]
    assert log_time["converged"]
