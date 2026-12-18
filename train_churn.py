"""Build a point-in-time SaaS churn model; never fit on invented demo records."""
import argparse
from pathlib import Path
import json

from provenance import load_reviewed_releases, verify_release

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
from sklearn.preprocessing import StandardScaler

FEATURES = ["logs_30d", "active_days_30d", "days_since_last_log"]
LABEL_WINDOW_DAYS = 90
BASE_WINDOW_DAYS = 30


def timestamps(values, name, nullable=False):
    raw = values.astype("string").str.strip().replace("", pd.NA)
    parsed = pd.to_datetime(raw, utc=True, errors="coerce", format="mixed")
    if (raw.notna() & parsed.isna()).any() or (not nullable and parsed.isna().any()):
        raise ValueError(f"Invalid or missing UTC timestamps in {name}")
    return parsed


def account_ids(values):
    clean = values.astype("string").str.strip().replace("", pd.NA)
    if clean.isna().any():
        raise ValueError("Every row needs a stable account_id")
    return clean


def frame(subs, usage, coverage, observed_through):
    subs = subs.copy()
    required = {"account_id", "subscribed_at", "disabled_at"}
    if not required.issubset(subs):
        raise ValueError(f"Normalize subscription columns to {sorted(required)}")
    required = {"account_id", "logged_at", "activity_at"}
    if not required.issubset(usage):
        raise ValueError(f"Normalize usage columns to {sorted(required)}")
    subs["account_id"] = account_ids(subs.account_id)
    if subs.account_id.duplicated().any():
        raise ValueError("Normalize to one unambiguous initial paid subscription per account")
    subs["subscribed_at"] = timestamps(subs.subscribed_at, "subscribed_at")
    subs["disabled_at"] = timestamps(subs.disabled_at, "disabled_at", nullable=True)
    if (subs.disabled_at.notna() & (subs.disabled_at < subs.subscribed_at)).any():
        raise ValueError("Churn timestamp precedes subscription")
    subs["as_of"] = subs.subscribed_at + pd.Timedelta(days=BASE_WINDOW_DAYS)
    subs["horizon_end"] = subs.as_of + pd.Timedelta(days=LABEL_WINDOW_DAYS)
    at_landmark = (subs.disabled_at.isna() | subs.disabled_at.gt(subs.as_of))
    mature = subs.horizon_end.le(observed_through)
    stats = {"subscription_rows": len(subs), "inactive_by_landmark": int((~at_landmark).sum()),
             "unmatured_among_landmark_accounts": int((at_landmark & ~mature).sum())}
    primary = subs.loc[at_landmark & mature].copy()
    primary = observed_accounts(primary, coverage, stats)
    primary["churn"] = (primary.disabled_at.notna() & primary.disabled_at.le(primary.horizon_end)).astype(int)

    usage = usage[["account_id", "logged_at", "activity_at"]].copy()
    usage["account_id"] = account_ids(usage.account_id)
    usage["activity_at"] = timestamps(usage.activity_at, "activity_at")
    usage["logged_at"] = timestamps(usage.logged_at, "logged_at")
    # Exact duplicate instants are counted as one observed activity, not two events.
    usage = usage.drop_duplicates()
    joined = usage.merge(primary[["account_id", "subscribed_at", "as_of"]], on="account_id", validate="many_to_one")
    observed = joined.loc[joined.activity_at.ge(joined.subscribed_at) &
                          joined.activity_at.lt(joined.as_of) &
                          joined.logged_at.lt(joined.as_of)].copy()
    observed["activity_day"] = (observed.activity_at - observed.subscribed_at).dt.days
    ag = observed.groupby("account_id", sort=False).agg(
        logs_30d=("activity_at", "size"), active_days_30d=("activity_day", "nunique"),
        last_activity=("activity_at", "max"),
    )
    cohort = primary.join(ag, on="account_id", validate="one_to_one")
    cohort["days_since_last_log"] = (cohort.as_of - cohort.last_activity).dt.total_seconds().div(86400).fillna(30)
    cohort[["logs_30d", "active_days_30d"]] = cohort[["logs_30d", "active_days_30d"]].fillna(0).astype(int)
    stats["usage_rows"] = len(usage)
    stats["eligible_usage_rows"] = len(observed)
    stats["evaluatable_accounts"] = len(cohort)
    stats["confirmed_zero_activity_accounts"] = int(cohort.logs_30d.eq(0).sum())
    if not len(observed):
        raise ValueError("No usable pre-landmark activity: verify source coverage and key mapping")
    return cohort, stats


def observed_accounts(accounts, coverage, stats):
    required = {"account_id", "observed_from", "observed_until_exclusive"}
    if not required.issubset(coverage):
        raise ValueError(f"Normalize audited activity coverage columns to {sorted(required)}")
    coverage = coverage[list(sorted(required))].copy()
    coverage["account_id"] = account_ids(coverage.account_id)
    if coverage.account_id.duplicated().any():
        raise ValueError("Provide one audited continuous coverage interval per account; never bridge gaps")
    coverage["observed_from"] = timestamps(coverage.observed_from, "observed_from")
    coverage["observed_until_exclusive"] = timestamps(
        coverage.observed_until_exclusive, "observed_until_exclusive"
    )
    if coverage.observed_until_exclusive.le(coverage.observed_from).any():
        raise ValueError("Coverage intervals must be nonempty")
    joined = accounts.merge(coverage, on="account_id", how="left", validate="one_to_one")
    complete = (joined.observed_from.le(joined.subscribed_at)
                & joined.observed_until_exclusive.ge(joined.as_of))
    stats["excluded_for_unknown_or_partial_activity_coverage"] = int((~complete).sum())
    return joined.loc[complete].copy()


def analyze(cohort, test_start):
    # Embargo: every training label is resolved before the holdout starts.
    train = cohort.loc[cohort.horizon_end.lt(test_start)]
    test = cohort.loc[cohort.as_of.ge(test_start)]
    if min(len(train), len(test)) < 30:
        raise ValueError("Need at least 30 training and 30 test rows after the time embargo")
    for part in (train, test):
        if part.churn.value_counts().reindex([0, 1], fill_value=0).min() < 5:
            raise ValueError("Each split needs at least five examples of each label")
    if set(train.account_id) & set(test.account_id):
        raise ValueError("An account appears in both splits")
    scaler = StandardScaler()
    clf = LogisticRegression(max_iter=1000)
    clf.fit(scaler.fit_transform(train[FEATURES]), train.churn)
    x = scaler.transform(test[FEATURES])
    score = clf.predict_proba(x)[:, 1]
    base = np.full(len(test), train.churn.mean())
    train_score = clf.predict_proba(scaler.transform(train[FEATURES]))[:, 1]
    threshold = float(np.quantile(train_score, .75, method="higher"))
    called = score >= threshold
    coef = clf.coef_[0]
    intercept = clf.intercept_[0]
    rebuilt = 1 / (1 + np.exp(-(x @ coef + intercept)))
    np.testing.assert_allclose(rebuilt, score)
    return {
        "artifact_version": 2, "test_starts_utc": test_start.isoformat(),
        "observation_days": BASE_WINDOW_DAYS, "target_days": LABEL_WINDOW_DAYS,
        "train_n": len(train), "test_n": len(test), "test_churned": int(test.churn.sum()),
        "embargoed_or_unused_n": int(len(cohort) - len(train) - len(test)),
        "holdout": {
            "average_precision": float(average_precision_score(test.churn, score)),
            "prevalence_baseline_ap": float(average_precision_score(test.churn, base)),
            "roc_auc": float(roc_auc_score(test.churn, score)),
            "brier": float(brier_score_loss(test.churn, score)),
            "constant_training_rate_brier": float(brier_score_loss(test.churn, base)),
            "threshold_from_training_q75": threshold, "flagged": int(called.sum()),
            "flagged_precision": float(test.loc[called].churn.mean()) if called.any() else None,
        },
        "features": [{"name": name, "mean": float(mean), "scale": float(scale), "coefficient": float(weight)}
                     for name, mean, scale, weight in zip(FEATURES, scaler.mean_, scaler.scale_, coef)],
        "intercept": float(intercept),
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--audit-id", required=True, help="Checked-in provenance record from a reviewed source release")
    p.add_argument("--archive", type=Path, required=True, help="Original source archive; verified before reading extracts")
    p.add_argument("--coverage", type=Path, required=True, help="Audited continuous activity capture intervals by account")
    p.add_argument("--subscriptions", type=Path, required=True)
    p.add_argument("--activity", type=Path, required=True)
    p.add_argument("--observed-through", required=True, help="Latest timestamp of known complete outcome tracking (do not infer from the newest event)")
    p.add_argument("--test-start", required=True, help="First allowed held-out landmark timestamp; choose before examining outcomes")
    p.add_argument("--out", type=Path, default=Path("local-model.json"))
    cfg = p.parse_args()
    cutoff = pd.to_datetime(cfg.observed_through, utc=True)
    test_start = pd.to_datetime(cfg.test_start, utc=True)
    if pd.isna(cutoff) or pd.isna(test_start) or cutoff <= test_start:
        p.error("Use valid dates with observation cutoff after test start")
    try:
        source = verify_release(cfg.audit_id, {
            "archive": cfg.archive, "subscriptions": cfg.subscriptions,
            "activity": cfg.activity, "coverage": cfg.coverage,
        }, load_reviewed_releases())
    except (ValueError, OSError) as exc:
        p.error(str(exc))
    if cutoff > pd.Timestamp(source["outcomes_observed_through_utc"]):
        p.error("Outcome cutoff exceeds source coverage in the audited release")
    subs = pd.read_csv(cfg.subscriptions, dtype={"account_id": "string"})
    usage = pd.read_csv(cfg.activity, dtype={"account_id": "string"})
    coverage = pd.read_csv(cfg.coverage, dtype={"account_id": "string"})
    cohort, counts = frame(subs, usage, coverage, cutoff)
    result = analyze(cohort, test_start)
    result["source"] = source
    result["observed_through_utc"] = cutoff.isoformat()
    result["data_checks"] = counts
    cfg.out.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
