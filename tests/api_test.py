import pytest
from fastapi.testclient import TestClient

from app import db
from app.api import app

client = TestClient(app)

FRAUD_LIKE = {'step': 4, 'type': 'TRANSFER', 'amount': 900000, 'oldbalanceOrg': 900000,
              'newbalanceOrig': 0, 'oldbalanceDest': 0, 'newbalanceDest': 0}


@pytest.fixture(autouse=True)
def temp_db(tmp_path, monkeypatch):
    # Throwaway database for every test
    monkeypatch.setattr(db, 'DB_PATH', tmp_path / 'test.db')
    db.init_db()


def test_predict_returns_score_between_0_and_1():
    result = client.post('/predict', json=FRAUD_LIKE).json()
    assert 0 <= result['score'] <= 1


def test_obvious_fraud_is_flagged_with_reasons():
    result = client.post('/predict', json=FRAUD_LIKE).json()
    assert result['flagged'] and len(result['reasons']) > 0


def test_payment_is_never_flagged():
    result = client.post('/predict', json={**FRAUD_LIKE, 'type': 'PAYMENT'}).json()
    assert result['flagged'] is False


def test_bad_input_is_rejected():
    # Text instead of a number should give a 422 error
    assert client.post('/predict', json={**FRAUD_LIKE, 'amount': 'abc'}).status_code == 422


def test_unknown_id_gives_404():
    response = client.post('/transactions/999/status', json={'status': 'confirmed'})
    assert response.status_code == 404