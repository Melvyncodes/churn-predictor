# Renewal Notebook

A point-in-time SaaS churn workbench. [Open the demo](https://melvyncodes.github.io/churn-predictor/). It requires a locally trained artifact and does not send files or predictions anywhere. **No real-data fit or benchmark is currently shipped.** The prior fictional nearest-neighbor example has been retired as the landing page; its source remains in Git history.

## Source and status

[Levy Abitbol and Arod’s Gryzzly Dataset, v2](https://doi.org/10.6084/m9.figshare.28114247.v2) (CC BY 4.0) is derived from a time-tracking SaaS. The [data descriptor](https://www.nature.com/articles/s41597-025-04903-2) documents subscription/churn dates and time declarations. The repository listing was verified, but downloading the underlying archive failed from the build environment. No scores, raw rows, or replacement data were inferred or published.

## Train on source data

Fitting is intentionally gated: there is **no audited Gryzzly release configured yet**. A supplied filename, DOI, or ad hoc checksum cannot label arbitrary data as Gryzzly. After obtaining the authentic official v2 archive, review its source, SHA-256, exact raw-file hashes, join keys, paid-subscription semantics, and audited observation coverage. Record the deterministic extraction recipe and rationale (including the confirmed UTC outcome cutoff) in a reviewed change, then register its audit ID, review reference, release version, DOI, outcome cutoff, and SHA-256 of the original archive and all three private extracts in `audited-releases.json`. An operator cannot register an audit by passing metadata at runtime. The digests bind this workflow to the checked-in review; they are not independent certification of the published dataset.

Prepare these **local** extracts after validating keys and semantics against the actual export:

| CSV | Required fields | Preparation |
| --- | --- | --- |
| Subscriptions | `account_id,subscribed_at,disabled_at` | One initial paid subscription per stable company key. Verify which source records represent paid start and real cancellation; remove freemium and resolve reactivations/ambiguous episodes before import. Leave known not-yet-disabled blank. |
| Activity | `account_id,activity_at,logged_at` | Attribute each time declaration to the corresponding company using proven source relationships. Use the activity timestamp and when the platform first recorded it. Verify join coverage; do not infer capture from dates in this file. |
| Coverage | `account_id,observed_from,observed_until_exclusive` | At most one audited continuous UTC capture interval per company. Do not bridge missing dates or infer coverage from the first/last declaration. Omit uncertain intervals or narrow them to the verified continuous portion. A missing declaration is zero only when the whole first 30-day window was observable. |

Keep original data, normalized extracts and artifacts under `data/` or outside Git. Do not republish raw account data, identifiers, or precise per-company timelines in a demo. A record with a future outcome does not tell the model anything about that account’s features.

```sh
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
python train_churn.py --audit-id REVIEWED_RELEASE_ID --archive data/gryzzly-v2.zip \
  --subscriptions data/subscriptions-normalized.csv \
  --activity data/activity-normalized.csv --coverage data/coverage-normalized.csv \
  --observed-through VERIFIED_UTC_DATE --test-start PREDECLARED_UTC_DATE \
  --out local-model.json
python -m http.server 8000 --bind 127.0.0.1
```

Use the UTC date of **known complete** outcome visibility, not the timestamp of the newest activity; choose the holdout start before looking at labels. Open the workbench and select `local-model.json`. The workbench checks artifact source metadata against the same reviewed release list as the trainer. Its metrics are imported from the artifact, not independently verified by the browser. Files using the old provenance-free format are not accepted.

## Evaluation and explanation

- First 30 days are the observation window. Accounts that already churned by that point are outside scope. The label is disabled in the following 90 days; insufficiently observed labels are excluded.
- Exclude otherwise eligible accounts whose continuous activity coverage does not include the full first month. Export both the exclusion count and the count of zero-activity accounts with verified coverage.
- Use only activity that happened **and was known** before the scoring date. Exact duplicate account/timestamp pairs are collapsed. Standardization and logistic regression are fitted on earlier cohorts, with a 90-day embargo so outcomes resolve before the later test.
- Report average precision alongside prevalence, ROC AUC, Brier loss vs. a constant training churn-rate baseline, and precision at an alert threshold set from the training score distribution. Failed validation or insufficient classes stops training rather than inventing a metric.
- The browser explains each standardized feature’s contribution to the model’s log odds relative to the centering point. It does not explain causes of churn. Check stability, calibration, and coverage before business use.

## Tests

Run `python -m unittest -v test_train_churn` and `node --test risk.test.mjs`. Test fixtures validate date filters, label maturity, time embargo, artifact shape and scoring, not real-world predictive performance.
