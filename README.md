# Renewal Notebook

This teaching model compares your inputs with nine invented accounts. It shows the cancellation share among the three closest examples. It has no measured accuracy on real customers.

Run `python -m http.server 8000` in this directory and open http://localhost:8000/.
Select the Occasional visitor profile or enter 14 for days since last visit and 2 for weekly visits, then choose **Compare activity**. Expect two cancellations among three neighbors (67%). The comparison table shows the three accounts and their outcomes.

The form in index.html feeds app.mjs, which calls compareAccounts in model.mjs.
All calculations run in browser memory. Refreshing restores the defaults.
No account, API key or database is needed.

Run `node --test` with Node 22 or later to check the example, boundaries and invalid inputs.



## Design reference

[Churn Predictor](https://github.com/algoarchemist/churn-predictor) informed the profile-to-risk workflow. This notebook uses a three-account comparison table with fictional observations.
