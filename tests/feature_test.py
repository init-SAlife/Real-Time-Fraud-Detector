import pandas as pd

from app.features import build_features, FEATURES_FAIR


def make_tx(**changes):
    # One made-up transaction, change any field for a test
    tx = {'step': 28, 'amount': 1000.0, 'oldbalanceOrg': 5000.0, 'newbalanceOrig': 4000.0,
          'oldbalanceDest': 0.0, 'newbalanceDest': 0.0}
    tx.update(changes)
    return pd.DataFrame([tx])


def test_columns_match_training():
    # Same features in the same order as the model was trained on
    assert list(build_features(make_tx()).columns) == FEATURES_FAIR


def test_hour_wraps_every_24_steps():
    # Step 28 is hour 4 of the second day
    assert build_features(make_tx(step=28))['hour'].iloc[0] == 4


def test_dest_zero_flag():
    # 1 when the receiver stays at 0, otherwise 0
    assert build_features(make_tx())['destZero'].iloc[0] == 1
    assert build_features(make_tx(newbalanceDest=1000.0))['destZero'].iloc[0] == 0


def test_error_dest_is_missing_money():
    # 0 + 1000 - 0 = 1000 went missing on the receiver's side
    assert build_features(make_tx())['errorDest'].iloc[0] == 1000.0