# Architecture

This page shows how the parts of the system fit together and how one transaction moves through it.

## Two halves

The project has two halves that run in different places.

1. **Training (Google Colab).** My laptop has 4 GB of RAM, so all the heavy work (loading 6.3 million PaySim rows, EDA, training XGBoost) happens in a Colab notebook. The notebook saves two small files: the model and its settings.
2. **Serving (my laptop).** A small app replays unseen transactions, scores them with the saved model, stores the results and shows them on a dashboard.

```
   TRAINING (Colab)                         SERVING (laptop)
 +--------------------+                +---------------------------+
 | PaySim CSV (Kaggle)|                |                           |
 +---------+----------+                |  models/fraud_model.json  |
           |                           |  models/model_meta.json   |
           v                           |                           |
 +--------------------+   copy files   +-------------+-------------+
 | notebook:          | -------------> |             |
 | EDA, features,     |                |             v
 | XGBoost, threshold |                |      (used by the API)
 +---------+----------+                +---------------------------+
           |
           v
 +--------------------+
 | stream_sample.csv  |  30,000 rows from step > 600, never seen in training
 +--------------------+
```

## The live flow

```
 +-------------------+
 | stream_sample.csv |
 +---------+---------+
           |  one row every 0.2 s
           v
 +-------------------+        POST /predict        +-----------------------------+
 |    replay.py      | --------------------------> |      api.py (FastAPI)       |
 | (fake live feed)  |                             |                             |
 +-------------------+                             | 1. features.py builds the   |
                                                   |    5 features               |
                                                   | 2. XGBoost gives a score    |
                                                   | 3. score >= 0.907 or        |
                                                   |    amount >= R500k -> flag  |
                                                   | 4. explain.py adds top 3    |
                                                   |    SHAP reasons             |
                                                   +--------------+--------------+
                                                                  |
                                                                  | db.py
                                                                  v
                                                   +-----------------------------+
                                                   |     SQLite (fraud.db)       |
                                                   | one row per transaction:    |
                                                   | score, flag, reasons,       |
                                                   | status, true label          |
                                                   +--------------+--------------+
                                                                  ^
                                                                  | GET /transactions, /stats,
                                                                  | /performance, /scored
                                                                  | PATCH /transactions/{id}/status
                                                   +--------------+--------------+
                                                   |  dashboard.py (Streamlit)   |
                                                   |  live feed, flagged queue,  |
                                                   |  Confirm / Clear buttons,   |
                                                   |  performance + cost charts  |
                                                   +-----------------------------+
                                                                  ^
                                                                  |
                                                               Admin
```

`main.py` in the project root starts everything with one command: it starts the API, waits until it answers, then starts the replay script and the dashboard. Ctrl+C stops all three.

## What each part does

| Part | File | Job |
|---|---|---|
| Replay | `app/replay.py` | Reads `stream_sample.csv` in time order and sends each row to the API, pretending to be a live payment feed. It resumes from where it stopped (based on the row count in the database) and starts over at the end. |
| Features | `app/features.py` | Turns a raw transaction into the 5 model features. The same code shape as the notebook, so training and serving match. |
| Explanations | `app/explain.py` | Loads the model and uses SHAP to give the top 3 reasons for each score in plain words. |
| API | `app/api.py` | FastAPI app served by uvicorn. Scores transactions, saves them, and gives data to the dashboard. |
| Database | `app/db.py` | All SQLite code. Creates the table, inserts results, updates review status, and works out counts with SQL. |
| Dashboard | `app/dashboard.py` | Streamlit page for the fraud analyst. Shows the feed, the review queue and how well the model is doing. |
| Launcher | `main.py` | Starts the API, replay and dashboard in the right order. |

## API endpoints

| Method | Path | What it does |
|---|---|---|
| POST | `/predict` | Score one transaction, save it, return score, flag and reasons |
| GET | `/transactions` | Latest transactions (with a limit), newest first |
| PATCH | `/transactions/{id}/status` | Admin sets a flagged transaction to `confirmed` or `cleared` |
| GET | `/stats` | Totals for the whole table (counts, flagged, amounts) |
| GET | `/performance` | Model precision and recall against the true labels, and admin accuracy |
| GET | `/scored` | All scores and true labels, used by the cost what-if chart |
| POST | `/reset` | Clear the table to start the demo again |

The interactive API docs are at `http://127.0.0.1:8000/docs` while the app runs.

## Review status

Every flagged transaction starts as `pending`. The admin looks at it and the SHAP reasons, then picks one of two buttons.

```
            +---------+
 flagged -->| pending |
            +----+----+
                 |
        +--------+--------+
        |                 |
        v                 v
  +-----------+     +-----------+
  | confirmed |     |  cleared  |
  | (fraud)   |     | (honest)  |
  +-----------+     +-----------+
```

The model never blocks money on its own. A person makes the final call. This is called human-in-the-loop.

## Why it is built this way

- **Train in the cloud, serve locally.** Training needs lots of memory. Scoring one row at a time does not, so the laptop can handle it.
- **A replay script instead of Kafka.** A real bank would use a message queue. On a 4 GB laptop that is too heavy, and a script that sends rows one by one shows the same idea: the model only sees one transaction at a time, in time order.
- **SQLite instead of PostgreSQL.** It is a single file, needs no server and is enough for one user. Because all database code is in `db.py`, moving to PostgreSQL later means changing one file.
- **API in the middle.** The dashboard never touches the model directly. Any other client (a mobile app, another service) could call the same `/predict` endpoint.
