import subprocess
import sys
import time
from pathlib import Path

import requests

# Project root, so every part starts from the right folder
ROOT = Path(__file__).resolve().parent
PY = sys.executable


def wait_for_api(url='http://127.0.0.1:8000/transactions', tries=30):
    # Keep checking until the API answers, the model takes a few seconds to load
    for _ in range(tries):
        try:
            requests.get(url, timeout=2)
            return True
        except requests.ConnectionError:
            time.sleep(1)
    return False


def main():
    processes = []

    # 1. Start the API in the background
    print('Starting API...')
    processes.append(subprocess.Popen([PY, '-m', 'uvicorn', 'app.api:app'], cwd=ROOT))

    if not wait_for_api():
        print('API did not start, check the error above')
        processes[0].terminate()
        return

    # 2. Start sending transactions
    print('Starting replay...')
    processes.append(subprocess.Popen([PY, 'app/replay.py'], cwd=ROOT))

    # 3. Open the dashboard in the browser
    print('Starting dashboard...')
    processes.append(subprocess.Popen([PY, '-m', 'streamlit', 'run', 'app/dashboard.py'], cwd=ROOT))

    # Keep running until you press Ctrl+C or stop it, then close all three
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print('Stopping everything...')
    finally:
        for p in processes:
            p.terminate()


if __name__ == '__main__':
    main()