# Known limits and future improvements

This is a portfolio demo that runs on my laptop. It works, but it is not a production fraud system. This page lists the gaps I know about and what I would do about each one.

## Data and model

### Synthetic data
PaySim is made by a simulator, so its fraud follows cleaner patterns than real fraud. I removed the two shortcut features, but real data would still give lower scores.
**Next:** run the same pipeline on a less clean dataset if I can get one.

### Label delay
The dashboard checks the model against `isFraud` straight away because PaySim gives the true label with every row. In a real bank the answer comes weeks later, for example when a customer reports a chargeback, so the live performance panel would always be behind.
**Next:** store when each label arrives and measure performance only on transactions that already have one.

### Drift
Fraudsters change their methods and normal customers change their habits. The model is trained once and nothing checks if new data still looks like the training data.
**Next:** a drift check that compares recent feature values with the training data and shows a warning on the dashboard.

### Feedback bias
The plan is to retrain on transactions the admin reviewed. But the admin only sees what was flagged, so fraud the model missed never gets a label. Retraining on that alone would teach the model more of what it already knows.
**Next:** export reviewed transactions to `data/feedback.csv`, and also send a small random sample of unflagged transactions for review so missed fraud can be found.

### Cost threshold
The cost what-if chart only has the few hundred frauds in the stream sample, which is too few to trust small differences between thresholds. That is why I kept 0.907.
**Next:** re-run the cost check on more data before changing the threshold.

### Library versions
The model has to be loaded with the same XGBoost version it was trained with (3.4.1).
**Next:** pin the exact version in `requirements.txt` and save it in `model_meta.json`.

## Scale

One API process and SQLite on one laptop is fine for one transaction every 0.2 seconds and one user. A bank handles thousands per second. A bigger version would look like this:

```
  payments ---> message queue ---> several API workers ---> PostgreSQL
                  (Kafka)           (same /predict)            |
                                                               v
                                                           dashboard
```

**Next:** swap SQLite for PostgreSQL (only `db.py` changes), replace the replay script with a queue, and run more than one API worker.

## Security

The protections already in place are in [challenges.md](challenges.md) (section 8). They are enough for a demo on `127.0.0.1`. These are the gaps if it ever ran on a shared network:

| Gap | Why it matters | What I would add |
|---|---|---|
| No login or API key | Anyone on the network could confirm or clear transactions, or call `/reset` and wipe the table | API key for `/predict`, login for the dashboard, `/reset` for admins only |
| No audit trail | We can't see who reviewed a transaction or when | `reviewed_by` and `reviewed_at` columns |
| No HTTPS | Data travels as plain text | HTTPS in front of the API |
| No rate limit | Someone could flood `/predict` | A request limit per client |
| Model probing | Someone calling `/predict` many times could learn what scores under 0.907 and shape fraud to slip through. The R500k rule helps for big amounts | Don't return exact scores to outside callers, plus rate limits |

## People

### Admin fatigue
If too many transactions are flagged, the analyst starts clicking Clear without really looking. The R500k rule adds flags on top of the model, and my own #993 mistake shows reviewers get things wrong.
**Next:** show how many flags come from the model and how many from the rule, and track the queue size and admin accuracy over time.

## Other polish

- Logging instead of `print`.
- A config file for the threshold, rule limit, replay delay and paths.
