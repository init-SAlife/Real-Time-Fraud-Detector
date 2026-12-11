# Real-Time Fraud Detector

A small system that scores money transfers as they come in, flags the risky ones, explains why, and lets a human analyst confirm or clear each flag.

Built with XGBoost, SHAP, FastAPI, SQLite and Streamlit. Trained in Google Colab, runs on a 4 GB RAM Windows laptop.

![Dashboard demo](images/demo.gif)

## What it does

1. A replay script sends unseen transactions to the API one at a time, like a live payment feed.
2. The API builds 5 features, scores the transaction with XGBoost and flags it if the score is 0.907 or higher, or if the amount is R500,000 or more.
3. SHAP gives the top 3 reasons for each score.
4. Everything is saved in SQLite.
5. A Streamlit dashboard shows the live feed and a review queue. The analyst clicks **Confirm** or **Clear** on each flag.
6. The dashboard also shows how well the model is doing live, and a what-if chart for the cost of different thresholds.

## Results

Data: [PaySim](https://www.kaggle.com/datasets/ealaxi/paysim1), a synthetic mobile-money dataset (about 6.3 million rows, about 0.1% fraud).

| Data | PR-AUC |
|---|---|
| Validation | 0.882 |
| Test | 0.936 |
| Stream sample (later time period) | 0.976 |

At threshold 0.907 on the test set: **recall 0.894, precision 0.753**. It catches about 9 in 10 frauds, and about 3 in 4 flags are real fraud.

I used PR-AUC instead of accuracy because with 0.1% fraud, a model that never flags anything is 99.9% "accurate".

## Architecture

```
 stream_sample.csv
        |
        v
   replay.py  --POST /predict-->  api.py (FastAPI)  --->  SQLite
                                   features + XGBoost       ^
                                   + SHAP reasons           |
                                                            |
                                  dashboard.py (Streamlit) -+
                                          ^
                                          |
                                     Admin: Confirm / Clear
```

More detail in [docs/architecture.md](docs/architecture.md).

## Screenshots

| Live feed | Review queue |
|---|---|
| ![Live feed](images/feed.png) | ![Review queue](images/queue.png) |

| Model performance | Cost what-if |
|---|---|
| ![Performance](images/performance.png) | ![Cost chart](images/cost.png) |

<!-- TODO: add these screenshots to images/ -->

## Key decisions

- **Time-based split.** Training uses steps up to 600. The demo stream comes from after step 600, so the model is tested on the "future", like in real life.
- **Dropped shortcut features.** My first model scored a perfect 1.000 because two features (`emptied`, `errorOrig`) almost copy the label in PaySim. I removed them. The final model uses `amount`, `oldbalanceOrg`, `errorDest`, `destZero` and `hour`.
- **Recall over precision.** A missed fraud costs the full amount. A false alarm costs a few minutes of an analyst's time.
- **Human-in-the-loop.** The model only flags. A person makes the final decision.
- **Model saved as JSON**, not pickle, because the pickle file would not load on my laptop.

Full reasons in [docs/design.md](docs/design.md). Problems I hit and how I fixed them are in [docs/challenges.md](docs/challenges.md).

## Project structure

```
real-time_fraud_detector/
├── app/
│   ├── api.py           # FastAPI endpoints
│   ├── db.py            # SQLite code
│   ├── features.py      # builds the 5 model features
│   ├── explain.py       # loads the model, SHAP reasons
│   ├── replay.py        # sends transactions to the API
│   ├── dashboard.py     # Streamlit dashboard
│   └── style.css
├── models/
│   ├── fraud_model.json
│   └── model_meta.json  # features and threshold
├── data/
│   └── stream_sample.csv
├── notebooks/           # Colab notebook: EDA, training, threshold, SHAP
├── tests/               # pytest tests
├── docs/                # architecture, design, challenges, limitations
├── images/              # screenshots for this README
├── .streamlit/config.toml
├── main.py              # starts everything
├── requirements.txt
└── pytest.ini
```

## How to run it

You need Python 3.12.

1. Clone the repo and go into the folder.
   ```bash
   git clone https://github.com/init-SAlife/Real-Time-Fraud-Detector.git
   cd real-time_fraud_detector
   ```
2. Create and activate a virtual environment.
   ```bash
   python -m venv .venv
   .venv\Scripts\activate        # Windows
   source .venv/bin/activate     # Mac / Linux
   ```
3. Install the packages.
   ```bash
   pip install -r requirements.txt
   ```
4. Start everything.
   ```bash
   python main.py
   ```
5. Open the dashboard at `http://localhost:8501`. The API docs are at `http://127.0.0.1:8000/docs` (use Chrome or Edge).

Press Ctrl+C to stop.

### Run the tests

```bash
pytest
```

14 tests cover the API, the database and the feature code.

### Retrain the model

Open the notebook in `notebooks/` in Google Colab. It downloads PaySim from Kaggle (you need a Kaggle API token in Colab Secrets), trains the model and saves `fraud_model.json`, `model_meta.json` and `stream_sample.csv`. Copy those into `models/` and `data/`.

## API

| Method | Path | What it does |
|---|---|---|
| POST | `/predict` | Score one transaction |
| GET | `/transactions` | Latest transactions |
| PATCH | `/transactions/{id}/status` | Confirm or clear a flag |
| GET | `/stats` | Totals for the whole table |
| GET | `/performance` | Live precision, recall and admin accuracy |
| GET | `/scored` | Scores and labels for the cost chart |
| POST | `/reset` | Clear the database |

## Known limits and future improvements

This is a local demo, not a production system. The main gaps:

- PaySim is synthetic, so real fraud would be harder to catch.
- Labels arrive instantly here. In a real bank they come weeks later.
- There is no drift check yet.
- Security is demo level: no login, API key or HTTPS, which is only OK because it runs on `127.0.0.1`.

Next I plan to add a drift check, a feedback export for retraining, logging and a config file. The full list, with what I would do for each, is in [docs/limitations.md](docs/limitations.md).

## About

Made by Sanele, Computer Science and Mathematics graduate (University of Zululand, 2026).
