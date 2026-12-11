import time
from pathlib import Path

import pandas as pd
import requests

# Where the API runs and where the stream file lives
API_URL = 'http://127.0.0.1:8000/predict'
BASE_URL = 'http://127.0.0.1:8000'
DATA_PATH = Path(__file__).resolve().parent.parent / 'data' / 'stream_sample.csv'

# Seconds to wait between transactions, so it feels live
DELAY = 0.2

# Only the columns the API expects (names and IDs are left out)
COLUMNS = ['step', 'type', 'amount', 'oldbalanceOrg', 'newbalanceOrig',
           'oldbalanceDest', 'newbalanceDest', 'isFraud']


def main():
    # Load the stream, already sorted by step in the notebook
    stream = pd.read_csv(DATA_PATH, usecols=COLUMNS)

    # Ask the API how many rows are already saved, so we carry on from there
    try:
        done = requests.get(f'{BASE_URL}/stats', timeout=10).json()['total']
    except requests.ConnectionError:
        print('API is not running, start it first')
        return

    # Finished last time, so clear everything and start again
    if done >= len(stream):
        requests.post(f'{BASE_URL}/reset', timeout=10)
        done = 0
        print('Stream finished last time, starting a fresh run')

    print(f'Carrying on from row {done} of {len(stream)}...')
    stream = stream.iloc[done:]

    flagged_count = 0
    for i, row in enumerate(stream.to_dict(orient='records'), start=done+1):
        # Send one transaction to the API and read its answer
        try:
            result = requests.post(API_URL, json=row, timeout=10).json()
        except requests.ConnectionError:
            print('API is not running, start it first')
            return

        # Print only the flagged ones, so the terminal stays readable
        if result['flagged']:
            flagged_count += 1
            print(f"#{result['id']} FLAGGED score={result['score']} "
                  f"amount={row['amount']:,.0f} reasons={result['reasons']}")

        # Short progress line every 500 rows
        if i % 500 == 0:
            print(f'{i} sent, {flagged_count} flagged so far')

        time.sleep(DELAY)


if __name__ == '__main__':
    main()