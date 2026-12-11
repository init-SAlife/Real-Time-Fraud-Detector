from typing import Literal, Optional

import pandas as pd
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from app import db
from app.explain import model, explain, THRESHOLD
from app.features import build_features


app = FastAPI(title='Real-time Fraud Detector')

# Make sure the table exists before any request comes in
db.init_db()

# The model only learned from these types, fraud never happens in the others
RISKY_TYPES = {'TRANSFER', 'CASH_OUT'}


# Shape of an incoming transaction, FastAPI rejects anything that doesn't match
class Transaction(BaseModel):
    step: int
    type: str
    amount: float
    oldbalanceOrg: float
    newbalanceOrig: float
    oldbalanceDest: float
    newbalanceDest: float
    isFraud: Optional[int] = None


# Shape of an admin decision
class StatusUpdate(BaseModel):
    status: Literal['confirmed', 'cleared']


@app.post('/predict')
def predict(tx: Transaction):
    data = tx.model_dump()

    # Safe types skip the model and go straight through
    if data['type'] not in RISKY_TYPES:
        score, flagged, reasons = 0.0, False, []
    else:
        # Same features as training, then score and compare to the threshold
        X = build_features(pd.DataFrame([data]))
        score = float(model.predict_proba(X)[0, 1])
        flagged = score >= THRESHOLD

        # Only explain flagged ones, saves time on the laptop
        reasons = explain(X) if flagged else []

    tx_id = db.save_transaction(data, score, flagged, reasons)
    return {'id': tx_id, 'score': round(score, 4), 'flagged': flagged, 'reasons': reasons}


@app.get('/transactions')
def list_transactions(status: Optional[str] = None, limit: int = 100):
    # Used by the dashboard to show the feed or the pending queue
    return db.get_transactions(status, limit)


@app.post('/transactions/{tx_id}/status')
def set_status(tx_id: int, update: StatusUpdate):
    # Admin confirms or clears a flagged transaction
    if not db.get_transaction(tx_id):
        raise HTTPException(status_code=404, detail='Transaction not found')
    db.update_status(tx_id, update.status)
    return {'id': tx_id, 'status': update.status}


@app.get('/stats')
def stats():
    # Totals for the dashboard's headline numbers
    return db.get_stats()


@app.get('/performance')
def performance():
    # Live precision, recall and admin accuracy for the dashboard
    return db.get_performance()


@app.get('/scored')
def scored():
    # Raw scores and labels for the dashboard's cost chart
    return db.get_scored()


@app.post('/reset')
def reset():
    # Clears all transactions so the replay can start over
    db.reset_db()
    return {'message': 'Database cleared'}