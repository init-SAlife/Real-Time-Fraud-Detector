# Design decisions

This page explains the main choices I made and why. For how the parts connect, see [architecture.md](architecture.md).

## 1. The problem

Banks need to catch fraudulent transfers quickly, before the money is gone. But they cannot check every transaction by hand. So the goal is: **score each transaction as it arrives, flag the risky ones, and give a human analyst a short reason for each flag.**

As an ML problem this is binary classification (fraud or not) on very imbalanced data.

## 2. Data

- **Dataset:** PaySim (Kaggle, `ealaxi/paysim1`). It is a synthetic mobile-money dataset with about 6.3 million transactions over 744 hourly steps (about 30 days). Real bank data is private, so a synthetic set based on real logs was the best option.
- **Data quality:** no missing values and no duplicates.
- **Columns I dropped:** `isFlaggedFraud` (it is the old rule system's output, not a real signal) and the customer name IDs (they are random and would only let the model memorise).
- **Time split:** I split by time, not randomly. Rows with `step <= 600` are used for training. Rows after step 600 are kept away as the "future". From these I took a random sample of 30,000 rows, sorted by step, as `stream_sample.csv` for the live demo. A random split would let the model see the future, which does not happen in real life.
- **Inside the training data:** another time-based split of 70% train, 15% validation and 15% test.

## 3. What the EDA showed

| Finding | Decision |
|---|---|
| Fraud only happens in `TRANSFER` and `CASH_OUT` | Train only on those two types |
| Fraud amounts are larger (median about 446k vs 171k), capped at 10M | Keep `amount` |
| 98% of frauds empty the sender's account exactly | Built `emptied`, but later found it too strong (see below) |
| In fraud the balances often don't add up, and the receiver often has 0 before and after | Built `errorOrig`, `errorDest`, `destZero` |
| Fraud peaks from 3 to 6 AM | Built `hour = step % 24` |

## 4. Features: dropping the shortcuts

My first model used 7 features and got a **PR-AUC of 1.000**. That is too good to be true. `emptied` and `errorOrig` almost copy the label in PaySim (how the simulator creates fraud), so the model was learning the simulator, not fraud.

So I trained a second model without them. The final model uses **5 features**:

| Feature | Meaning |
|---|---|
| `amount` | Size of the transaction |
| `oldbalanceOrg` | Sender's balance before |
| `errorDest` | How far the receiver's balance is from what it should be |
| `destZero` | Receiver's balance was 0 before and after |
| `hour` | Hour of the day (`step % 24`) |

The score went down, but I trust it more, and I can explain it.

## 5. Model

- **XGBoost.** It handles tabular data well, copes with imbalance through `scale_pos_weight`, and is fast to score one row. I chose it over LightGBM because it is common in industry and works well with SHAP.
- **Metric: PR-AUC, not accuracy.** Only about 0.1% of transactions are fraud. A model that says "never fraud" gets 99.9% accuracy and is useless. PR-AUC focuses on how well the model finds the rare class.

| Data | PR-AUC |
|---|---|
| Validation | 0.882 |
| Test | 0.936 |
| Stream sample (after step 600) | 0.976 |

The model did not get worse on the later stream data, which is a good sign that it is not overfitting to one period.

## 6. Threshold

The model gives a score from 0 to 1. I picked the threshold on the **validation set**: the highest one that still catches at least 90% of fraud. That gave **0.907**.

On the test set: **recall 0.894, precision 0.753.** So it catches about 9 in 10 frauds, and about 3 in 4 of its flags are real fraud.

I chose recall over precision because a missed fraud costs the full amount, while a false alarm only costs an analyst a few minutes.

### Cost-based check

The dashboard has a what-if chart. You set the cost of one manual review (slider up to R5,000). For each threshold it adds up `reviews x review cost + missed fraud amounts` and shows which threshold is cheapest.

What I found: the scores are very separated (almost all near 0 or near 1), so many thresholds give the same cost. On early stream data 0.50 looked slightly cheaper than 0.907, but there were only a few fraud cases, so I did not change the threshold based on that.

### Business rule

Any transfer of **R500,000 or more** is always sent for review, even if the model score is low. The reason shown is "Large amount rule". Banks mix models with simple rules like this, because a rule is easy to explain to auditors. (PaySim amounts have no currency, I treat them as Rand for the demo.)

## 7. Explanations (SHAP)

A flag with no reason is hard for an analyst to act on. For each transaction, `explain.py` uses SHAP to find the 3 features that pushed the score up the most and shows them as short sentences on the dashboard.

## 8. Human-in-the-loop

The model does not block anything by itself. Every flag goes into a queue as `pending`. The analyst clicks **Confirm** (it is fraud) or **Clear** (it is fine). This keeps a person responsible for the decision and builds up labelled feedback for retraining later.

Because PaySim includes the true label, the dashboard can also show how often the admin's decision was right, and the model's live precision and recall.

## 9. Saving the model

I first saved the model with pickle (`.pkl`). It loaded in Colab but failed on my laptop with "input stream corrupted", even with the same XGBoost version. I switched to XGBoost's own format:

- `models/fraud_model.json` (the model)
- `models/model_meta.json` (feature list and threshold)

The library's own format is safer across machines than pickle.

## 10. Tech choices

| Need | Choice | Why |
|---|---|---|
| Training | Google Colab | Laptop only has 4 GB RAM |
| API | FastAPI + uvicorn | Fast, checks input types for me, gives free `/docs` |
| Database | SQLite (WAL mode) | No server, one file which is enough for a demo |
| Dashboard | Streamlit | Python only which is quick to build a live page |
| Live feed | Python replay script | Shows streaming without heavy tools like Kafka |
| Tests | pytest | Simple and standard |

## 11. Limits

See [limitations.md](limitations.md) for what this design does not handle yet and what I would change.
