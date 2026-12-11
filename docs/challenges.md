# Challenges and fixes

Problems I ran into while building this project, what caused them, and how I fixed them.

## Modelling

### 1. A model that was too good
**Problem:** My first XGBoost model scored a PR-AUC of 1.000.
**Cause:** Two features, `emptied` and `errorOrig`, almost copy the fraud label in PaySim. The model learned how the simulator creates fraud, not real fraud patterns.
**Fix:** I trained a "fair" model without them, using 5 features. Test PR-AUC dropped to 0.936 (0.976 on the stream sample), but the model is more honest.
**Lesson:** A perfect score is a reason to look for leakage, not to celebrate.

### 2. Choosing a threshold
**Problem:** The default 0.5 cut-off has no business meaning.
**Fix:** I picked the threshold on the validation set as the highest one that still catches at least 90% of fraud: 0.907. On test data this gave recall 0.894 and precision 0.753.
**Lesson:** Pick the threshold on validation data, then check it once on test data.

### 3. The "cheapest threshold" would not move
**Problem:** In the cost what-if chart, the cheapest threshold stayed on one value whatever review cost I set.
**Cause:** Fraud amounts (100k and up) are much bigger than review costs, and most scores are close to 0 or 1, so many thresholds tie. `idxmin` just returned the first one.
**Fix:** Show the whole range of tied cheapest thresholds and widen the review-cost slider to R5,000.
**Lesson:** The model separates fraud so well that the exact threshold matters less than I expected.

### 4. Adding a business rule
**Problem:** Very large transfers with a low score would go through without a check.
**Fix:** Transfers of R500,000 or more are always flagged, with the reason "Large amount rule". The cost chart uses the same logic.
**Watch out:** A rule like this can flood the review queue with honest large transfers. In a real system I would track how many flags come from the rule and raise the limit if it adds too many.

## Engineering

### 5. Model file would not load on the laptop
**Problem:** `fraud_model.pkl` loaded in Colab but on the laptop gave `XGBoostError: input stream corrupted`, with the same XGBoost version (3.4.1). The file itself was fine.
**Fix:** Saved with `model.save_model("fraud_model.json")` plus `model_meta.json` for the features and threshold.
**Lesson:** Use the library's own save format, not pickle.

### 6. "database is locked"
**Problem:** Under live load (replay writing, dashboard reading) I got `sqlite3.OperationalError: database is locked`. Replay got JSON errors and the dashboard timed out.
**Cause:** `with sqlite3.connect()` commits but does **not** close the connection, so connections piled up.
**Fix:** A `get_conn()` context manager with `timeout=10`, `PRAGMA journal_mode=WAL`, commit or rollback, and always close.
**Lesson:** Read what a context manager actually does.

### 7. Dashboard counts stuck at 1,000
**Problem:** The totals on the dashboard stopped at 1,000.
**Cause:** I calculated them from `/transactions?limit=1000`, so I was only counting the rows I fetched.
**Fix:** `db.get_stats()` uses SQL `COUNT` and `SUM` over the whole table, served by a new `/stats` endpoint. The feed now fetches only 200 rows.

## Security

### 8. Basic safety
- All SQL uses `?` parameters, so user input is never pasted into a query (no SQL injection).
- FastAPI checks types, for example `tx_id: int`. Bad input gets a 422 error.
- `*.db`, `-journal`, `-wal` and `-shm` files are in `.gitignore`.

## Something the demo taught me

### 9. Humans make mistakes too
During a demo I confirmed transaction #993 as fraud, but its true label was 0. The admin accuracy panel caught it. This showed me why the dashboard tracks the reviewer's accuracy as well as the model's, and why reviewed labels should be checked before using them for retraining.
