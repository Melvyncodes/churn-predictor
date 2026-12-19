"""Fixtures test the pipeline only; they are not evidence of model quality."""
import unittest
import hashlib
import io
from unittest.mock import Mock
from provenance import FILE_ROLES, GRYZZLY_V2, verify_release
import numpy as np
import pandas as pd
from train_churn import frame, analyze


def dt(date):
    return pd.Timestamp(date, tz="UTC")


class ChurnTests(unittest.TestCase):
    def setUp(self):
        self.sub = pd.DataFrame({
            "account_id": ["churn", "active", "early", "expired", "censored"],
            "subscribed_at": ["2023-01-01"] * 4 + ["2024-12-20"],
            "disabled_at": ["2023-05-01", "", "2023-01-31", "2023-05-02", ""],
        })
        self.use = pd.DataFrame([
            ["churn", "2023-01-10", "2023-01-12"],
            ["churn", "2023-01-10", "2023-01-12"],
            ["churn", "2023-01-25", "2023-02-03"],
            ["churn", "2022-12-29", "2023-01-15"],
            ["churn", "2023-01-31", "2023-01-31"],
        ], columns=["account_id", "activity_at", "logged_at"])
        self.cov = pd.DataFrame({
            "account_id": ["churn", "active", "expired"],
            "observed_from": ["2023-01-01"] * 3,
            "observed_until_exclusive": ["2023-01-31"] * 3,
        })

    def test_point_in_time_inputs_and_followup(self):
        rows, stats = frame(self.sub, self.use, self.cov, dt("2025-01-01"))
        rows = rows.set_index("account_id")
        self.assertEqual(set(rows.index), {"churn", "active", "expired"})
        self.assertEqual(rows.loc["churn", "logs_30d"], 1)
        self.assertEqual(rows.loc["churn", "active_days_30d"], 1)
        self.assertEqual(rows.loc["churn", "days_since_last_log"], 21)
        self.assertEqual(rows.loc["active", "logs_30d"], 0)
        self.assertEqual(rows.loc["active", "days_since_last_log"], 30)
        self.assertEqual(rows.churn.to_dict(), {"churn": 1, "active": 0, "expired": 0})
        self.assertEqual(stats["inactive_by_landmark"], 1)
        self.assertEqual(stats["unmatured_among_landmark_accounts"], 1)

    def test_activity_at_subscription_start_is_included(self):
        events = pd.DataFrame([
            ["churn", "2023-01-01T00:00:00Z", "2023-01-01T00:00:00Z"],
            ["churn", "2023-01-01T00:00:00Z", "2023-01-01T00:01:00Z"],
        ], columns=self.use.columns)
        for count in (1, 2):
            with self.subTest(count=count):
                rows, _ = frame(self.sub, events.iloc[:count], self.cov, dt("2025-01-01"))
                r = rows.set_index("account_id").loc["churn"]
                self.assertEqual((r.logs_30d, r.active_days_30d, r.days_since_last_log), (count, 1, 30))

    def test_duplicate_accounts_rejected(self):
        with self.assertRaisesRegex(ValueError, "unambiguous"):
            frame(pd.concat([self.sub, self.sub]), self.use, self.cov, dt("2025-01-01"))

    def test_malformed_timestamp_rejected(self):
        self.sub.loc[0, "disabled_at"] = "unknown"
        with self.assertRaisesRegex(ValueError, "disabled_at"):
            frame(self.sub, self.use, self.cov, dt("2025-01-01"))

    def test_missing_usage_rejected(self):
        with self.assertRaisesRegex(ValueError, "No usable"):
            frame(self.sub, self.use.iloc[0:0], self.cov, dt("2025-01-01"))

    def test_missing_or_partial_capture_does_not_become_zero_usage(self):
        self.cov = self.cov.loc[self.cov.account_id != "active"].copy()
        self.cov.loc[self.cov.account_id == "expired", "observed_until_exclusive"] = "2023-01-30"
        rows, stats = frame(self.sub, self.use, self.cov, dt("2025-01-01"))
        self.assertEqual(list(rows.account_id), ["churn"])
        self.assertEqual(stats["excluded_for_unknown_or_partial_activity_coverage"], 2)
        self.assertEqual(stats["confirmed_zero_activity_accounts"], 0)

    def test_malformed_coverage_rejected(self):
        with self.assertRaisesRegex(ValueError, "continuous"):
            frame(self.sub, self.use, pd.concat([self.cov, self.cov]), dt("2025-01-01"))
        self.cov.loc[0, "observed_until_exclusive"] = "2022-12-31"
        with self.assertRaisesRegex(ValueError, "nonempty"):
            frame(self.sub, self.use, self.cov, dt("2025-01-01"))

    def test_unreviewed_source_rejected(self):
        with self.assertRaisesRegex(ValueError, "reviewed Gryzzly release"):
            verify_release("operator-asserted", {}, {})

    def test_review_binds_all_input_digests(self):
        approved = {"fixture": {
            "doi": GRYZZLY_V2, "release_version": 2, "review_record": "Synthetic test only",
            "outcomes_observed_through_utc": "2024-01-01T00:00:00Z",
            "sha256": {role: hashlib.sha256(role.encode()).hexdigest() for role in FILE_ROLES},
        }}
        paths = {role: Mock(open=Mock(return_value=io.BytesIO(role.encode()))) for role in FILE_ROLES}
        self.assertEqual(verify_release("fixture", paths, approved)["audit_id"], "fixture")
        paths = {role: Mock(open=Mock(return_value=io.BytesIO(role.encode()))) for role in FILE_ROLES}
        paths["activity"].open.return_value = io.BytesIO(b"tampered activity")
        with self.assertRaisesRegex(ValueError, "activity does not match"):
            verify_release("fixture", paths, approved)

    def test_fit_and_holdout_embargo(self):
        rows = []
        for prefix, date in [("t", "2022-01-01"), ("v", "2023-01-01"), ("gap", "2022-12-01")]:
            for i in range(40):
                y = int(i < 15)
                landmark = dt(date) + pd.Timedelta(days=30)
                rows.append({"account_id": prefix + str(i), "as_of": landmark,
                             "horizon_end": landmark + pd.Timedelta(days=90),
                             "churn": y, "logs_30d": 2+i, "active_days_30d": 1+i//2,
                             "days_since_last_log": abs(20-i)/2})
        result = analyze(pd.DataFrame(rows), dt("2023-02-01") - pd.Timedelta(days=1))
        self.assertEqual(result["train_n"], 40)
        self.assertEqual(result["test_n"], 40)
        self.assertEqual(result["embargoed_or_unused_n"], 40)
        self.assertEqual(result["test_churned"], 15)
        self.assertEqual(len(result["features"]), 3)
        self.assertTrue(np.isfinite(result["holdout"]["average_precision"]))
        small = pd.DataFrame(rows[:1])
        with self.assertRaisesRegex(ValueError, "at least 30"):
            analyze(small, dt("2023-02-01"))


if __name__ == "__main__":
    unittest.main()
