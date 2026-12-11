import pandas as pd

# The 5 features the saved model was trained on (no shortcut features)
FEATURES_FAIR = ['amount', 'oldbalanceOrg', 'errorDest', 'destZero', 'hour']


def build_features(data: pd.DataFrame) -> pd.DataFrame:
    # Empty table with the same rows as the input
    X = pd.DataFrame(index=data.index)

    # Raw values: fraud tends to involve big amounts from rich accounts
    X['amount'] = data['amount']
    X['oldbalanceOrg'] = data['oldbalanceOrg']

    # Money that went missing on the receiver's side (balances don't add up)
    X['errorDest'] = data['oldbalanceDest'] + data['amount'] - data['newbalanceDest']

    # 1 if the receiver's balance stayed at 0 before and after
    X['destZero'] = ((data['oldbalanceDest'] == 0) & (data['newbalanceDest'] == 0)).astype(int)

    # Hour of the day, since fraud peaks between 3 and 6 AM
    X['hour'] = data['step'] % 24

    # Same column order as in training, otherwise the model gets confused
    return X[FEATURES_FAIR]