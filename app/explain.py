import json
from pathlib import Path

import shap
from xgboost import XGBClassifier

# Folder with the saved model files, worked out from this file
MODEL_DIR = Path(__file__).resolve().parent.parent / 'models'

# Load the trained XGBoost model
model = XGBClassifier()
model.load_model(MODEL_DIR / 'fraud_model.json')

# Load the feature list and threshold saved with it
with open(MODEL_DIR / 'model_meta.json') as f:
    meta = json.load(f)
FEATURES = meta['features']
THRESHOLD = meta['threshold']

# Tree explainer works fast with XGBoost, one row at a time is light
explainer = shap.TreeExplainer(model)

# Plain-English names for the dashboard
FRIENDLY_NAMES = {
    'amount': 'Transaction amount',
    'oldbalanceOrg': 'Sender balance before',
    'errorDest': 'Receiver balance does not add up',
    'destZero': 'Receiver balance stayed at 0',
    'hour': 'Hour of the day',
}


def explain(X_row, top_n=3):
    # SHAP value per feature for this one transaction
    values = explainer.shap_values(X_row[FEATURES])[0]

    # Pair each feature with its value and its push towards fraud
    pairs = zip(FEATURES, X_row[FEATURES].iloc[0], values)

    # Keep only features that pushed the score up, biggest first
    pushes_up = [p for p in pairs if p[2] > 0]
    pushes_up.sort(key=lambda p: p[2], reverse=True)

    # Turn the top ones into short readable reasons
    return [f'{FRIENDLY_NAMES[name]} ({value:,.0f})' for name, value, _ in pushes_up[:top_n]]