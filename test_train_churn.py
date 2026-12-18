"""Fixtures test the pipeline only; they are not evidence of model quality."""
import unittest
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

    def test_point_in_time_inputs_and_followup(self):
        rows, stats = frame(self.sub, self.use, dt("2025-01-01"))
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

    def test_duplicate_accounts_rejected(self):
        with self.assertRaisesRegex(ValueError, "unambiguous"):
            frame(pd.concat([self.sub, self.sub]), self.use, dt("2025-01-01"))

    def test_malformed_timestamp_rejected(self):
        self.sub.loc[0, "disabled_at"] = "unknown"
        with self.assertRaisesRegex(ValueError, "disabled_at"):
            frame(self.sub, self.use, dt("2025-01-01"))

    def test_missing_usage_rejected(self):
        with self.assertRaisesRegex(ValueError, "No usable"):
            frame(self.sub, self.use.iloc[0:0], dt("2025-01-01"))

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
