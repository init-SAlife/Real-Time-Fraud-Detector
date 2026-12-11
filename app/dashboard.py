import json
import subprocess
import sys

from pathlib import Path
import numpy as np
import pandas as pd
import requests
import streamlit as st
from streamlit import runtime

# Pressing ▶ runs plain Python, so restart this file through Streamlit instead
if __name__ == '__main__' and not runtime.exists():
    subprocess.run([sys.executable, '-m', 'streamlit', 'run', __file__])
    sys.exit()

API = 'http://127.0.0.1:8000'

# Same settings as the API, used for the cost chart
THRESHOLD = 0.907
LARGE_AMOUNT = 500_000

st.set_page_config(page_title='Fraud Detector', layout='wide')
st.title('Real-time Fraud Detector')

# Load the extra styling, so flagged cards show in red
st.html(Path('app/style.css'))

# Get the latest transactions from the API, stop with a message if it's off
try:
    rows = requests.get(f'{API}/transactions', params={'limit': 200}, timeout=10).json()
except requests.ConnectionError:
    st.error('API is not running, start api.py first')
    st.stop()

df = pd.DataFrame(rows)
if df.empty:
    st.info('No transactions yet, start replay.py')
    st.stop()

# Refresh button, since new transactions keep arriving
if st.button('Refresh'):
    st.rerun()

# Headline numbers come from the full table through the API
stats = requests.get(f'{API}/stats', timeout=10).json()
c1, c2, c3, c4 = st.columns(4)
c1.metric('Transactions', stats['total'])
c2.metric('Flagged', stats['flagged'])
c3.metric('Pending review', stats['pending'])
c4.metric('Confirmed fraud', stats['confirmed'])

# Live scorecard: how well the model and the admin are doing on the stream
st.subheader('Live performance')
perf = requests.get(f'{API}/performance', timeout=10).json()


def as_percent(value):
    # Show a dash until there is enough data
    return '–' if value is None else f'{value:.0%}'


p1, p2, p3, p4 = st.columns(4)
p1.metric('Precision', as_percent(perf['precision']), help='Of the flags, how many were real fraud')
p2.metric('Recall', as_percent(perf['recall']), help='Of all real fraud, how much was caught')
p3.metric('Missed fraud', perf['missed'], help='Real fraud the model let through')
p4.metric('Admin accuracy', as_percent(perf['admin_accuracy']), help='Reviews that matched the true label')

st.caption("Scored against PaySim's true labels. In a real bank these arrive later, from chargebacks and customer reports.")

# What-if: which threshold costs the bank the least money?
st.subheader('Cost-based threshold')
review_cost = st.slider('Cost to review one flag (R)', 10, 5000, 50, step=10)

scored = pd.DataFrame(requests.get(f'{API}/scored', timeout=10).json())

if scored.empty or scored['is_fraud'].sum() == 0:
    st.info('Not enough fraud in the stream yet, let replay run a bit longer.')
else:
    thresholds = np.linspace(0.01, 0.99, 99)
    costs = []
    for t in thresholds:
        # Same logic as the API: model score or the large amount rule
        flagged = (scored['score'] >= t) | (scored['amount'] >= LARGE_AMOUNT)

        # Money lost on fraud that got through
        missed = scored.loc[~flagged & (scored['is_fraud'] == 1), 'amount'].sum()

        # Analyst time for every flag, real or not
        reviews = flagged.sum() * review_cost
        costs.append(missed + reviews)

    costs = pd.Series(costs, index=thresholds.round(2), name='Total cost (R)')
        # Many thresholds can tie for cheapest, so show the whole range
    cheapest = costs[costs == costs.min()].index
    best_t = cheapest[len(cheapest) // 2]

    # Cost at the threshold the live API uses, for comparison
    current = costs.iloc[np.abs(costs.index - THRESHOLD).argmin()]

    k1, k2, k3 = st.columns(3)
    k1.metric('Cheapest range', f'{cheapest.min():.2f} – {cheapest.max():.2f}')
    k2.metric('Cost at cheapest', f'R{costs.min():,.0f}')
    k3.metric(f'Cost at current ({THRESHOLD:.2f})', f'R{current:,.0f}')

    st.line_chart(costs)
    st.caption('Missed fraud costs its full amount, every flag costs one review. '
               'Transfers over R500k are always reviewed. Based on the stream so far.')

# Admin queue: each flagged transaction with its reasons and two buttons
st.subheader('Pending review')
pending = df[df['status'] == 'pending']
if pending.empty:
    st.write('Nothing waiting for review.')

for _, tx in pending.iterrows():
    with st.container(border=True):
        left, right = st.columns([3, 1])

        # Transaction details and why it was flagged
        left.markdown(f"**#{tx['id']}  {tx['type']}  R{tx['amount']:,.0f}**  "
                      f"(score {tx['score']:.3f}, hour {tx['step'] % 24})")

        # Reasons are saved as JSON text, turn them back into a list
        reasons = json.loads(tx['reasons'])
        left.write('Reasons: ' + (', '.join(reasons) if reasons else 'none'))

        # Admin decision is sent back to the API, then the page reloads
        if right.button('Confirm fraud', key=f"c{tx['id']}"):
            requests.post(f"{API}/transactions/{tx['id']}/status", json={'status': 'confirmed'})
            st.rerun()
        if right.button('Clear', key=f"x{tx['id']}"):
            requests.post(f"{API}/transactions/{tx['id']}/status", json={'status': 'cleared'})
            st.rerun()

# Reviewed ones, with PaySim's true label to see who was right
st.subheader('Reviewed')
reviewed = df[df['status'].isin(['confirmed', 'cleared'])]

# Coloured marker in front of each decision, easy to scan
MARKERS = {'confirmed': '🔴 confirmed', 'cleared': '🟢 cleared'}
table = reviewed[['id', 'type', 'amount', 'score', 'status', 'is_fraud']].copy()
table['status'] = table['status'].map(MARKERS)
st.dataframe(table, hide_index=True)

# Live feed of everything, newest first
st.subheader('Latest transactions')
st.dataframe(df[['id', 'step', 'type', 'amount', 'score', 'flagged', 'status']].head(50),
             hide_index=True)