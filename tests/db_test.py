import pytest

from app import db

TX = {'step': 4, 'type': 'TRANSFER', 'amount': 900000, 'oldbalanceOrg': 900000,
      'newbalanceOrig': 0, 'oldbalanceDest': 0, 'newbalanceDest': 0, 'isFraud': 1}


@pytest.fixture(autouse=True)
def temp_db(tmp_path, monkeypatch):
    # Use a throwaway database so tests never touch fraud.db
    monkeypatch.setattr(db, 'DB_PATH', tmp_path / 'test.db')
    db.init_db()


def test_flagged_starts_pending():
    tx_id = db.save_transaction(TX, 0.99, True, ['reason'])
    assert db.get_transaction(tx_id)['status'] == 'pending'


def test_not_flagged_is_approved():
    tx_id = db.save_transaction(TX, 0.01, False, [])
    assert db.get_transaction(tx_id)['status'] == 'approved'


def test_admin_can_confirm():
    tx_id = db.save_transaction(TX, 0.99, True, [])
    db.update_status(tx_id, 'confirmed')
    assert db.get_transaction(tx_id)['status'] == 'confirmed'


def test_stats_and_reset():
    db.save_transaction(TX, 0.99, True, [])
    db.save_transaction(TX, 0.01, False, [])
    assert db.get_stats()['total'] == 2
    db.reset_db()
    assert db.get_stats()['total'] == 0


def test_performance_counts():
    # One caught fraud and one false alarm gives 50% precision
    db.save_transaction(TX, 0.99, True, [])
    db.save_transaction({**TX, 'isFraud': 0}, 0.99, True, [])
    perf = db.get_performance()
    assert perf['caught'] == 1 and perf['false_alarms'] == 1
    assert perf['precision'] == 0.5