# CoD AI study analysis

These scripts are for the planned study only. No participant results are included. The unit tests generate clearly labelled `SYNTHETIC` records in memory; they are not observations or expected outcomes.

## Setup

From the repository root:

```powershell
python -m pip install -r analysis/requirements.txt
python -m pytest analysis/tests -q
```

The requirements file records the versions present when this analysis was prepared. Use a separate environment from the backend if the study environment has different package constraints.

## Input files

The ratings CSV is long format and must contain:

```text
trial_id,rater_id,requirement_id,score
```

`score` must be `0`, `0.5`, or `1`. Each rater must score the same requirements within each trial, and each trial/rater/requirement combination must be unique.

The trial metadata CSV must contain:

```text
trial_id,participant_pseudonym,condition,task_id,task_set,period,
t_start,t_accept,g_prov,g_real,g_log,v
```

Timestamps must be ISO-compatible and `t_accept` must be after `t_start`. The gate columns are binary. Keep real participant data outside this repository unless the authors' approved data-handling plan says otherwise.

## Run

With author-prepared files:

```powershell
python analysis/analyze_study.py --trials path\to\trials.csv --ratings path\to\ratings.csv --output path\to\analysis-output.json
```

Optional flags are `--bootstrap` (default `10000`) and `--seed` (default `2026`). The output JSON contains only aggregated model and agreement results, not row-level source data.

## Measures and model definitions

- **Gate statistics:** condition-level trial counts, pass/fail counts, `f_c = gate_failed / n_trials`, and counts for provider, real-image, and logging failures.
- **RCS:** per-rater requirement scores are averaged with equal requirement weights by default, then averaged across raters for each trial. A custom weight map must specify every rated requirement and use positive finite weights.
- **Primary mixed-effects model:** `RCS ~ C(condition) + period + C(task_set) + (1|participant_pseudonym) + (1|task_id)`, fitted with restricted maximum likelihood (REML). Participant and task intercepts are crossed variance components.
- **Paired effect size:** `d_z` is the mean within-participant difference `B - A` divided by its sample standard deviation. The percentile 95% CI resamples participant-level paired differences with replacement; zero-variance bootstrap draws are excluded and their count is reported.
- **Inter-rater agreement:** ICC(2,1), two-way random-effects absolute agreement on each rater's equally weighted per-trial RCS; linearly weighted Cohen's kappa is computed for each requirement and averaged over all rater pairs.
- **Time to acceptance:** seconds between `t_start` and `t_accept` are log-transformed and analyzed with the same fixed and random effects as the primary model.
- **Sensitivity analysis:** gate-failed trial RCS values are set to zero; gate-passing trials retain their rated RCS. The primary mixed-effects model is then refit.

The scripts validate input shapes and raise errors for incomplete rater-by-requirement ratings, invalid scores, invalid gate fields, unpaired effect-size data, and non-positive completion times. Model convergence is reported rather than silently treated as success; do not interpret estimates from a non-converged fit without resolving the convergence diagnostics.

## Synthetic test coverage

`analysis/tests/test_study_analysis_synthetic.py` creates all test records in memory. The identifiers and data are explicitly labelled `SYNTHETIC`; no actual participants, observations, ratings, or study results are represented.
