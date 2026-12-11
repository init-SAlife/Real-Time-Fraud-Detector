import json
import sqlite3
from pathlib import Path
from contextlib import contextmanager

# Database file sits in the project root, created on first run
DB_PATH = Path(__file__).resolve().parent.parent / 'fraud.db'


@contextmanager
def get_conn():
    # Wait up to 10 s if another part is writing, instead of failing straight away
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row

    # WAL mode lets the dashboard read while replay is writing
    conn.execute('PRAGMA journal_mode=WAL')
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        # Always close, so the file never stays locked
        conn.close()


def init_db():
    # Create the table once, if it doesn't exist yet
    with get_conn() as conn:
        conn.execute('''
            CREATE TABLE IF NOT EXISTS transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                step INTEGER,
                type TEXT,
                amount REAL,
                oldbalanceOrg REAL,
                newbalanceOrig REAL,
                oldbalanceDest REAL,
                newbalanceDest REAL,
                is_fraud INTEGER,
                score REAL,
                flagged INTEGER,
                reasons TEXT,
                status TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        ''')


def save_transaction(tx, score, flagged, reasons):
    # Flagged ones wait for the admin, the rest are auto-approved
    status = 'pending' if flagged else 'approved'

    # Reasons list is stored as JSON text since SQLite has no list type
    with get_conn() as conn:
        cur = conn.execute('''
            INSERT INTO transactions (step, type, amount, oldbalanceOrg, newbalanceOrig,
                oldbalanceDest, newbalanceDest, is_fraud, score, flagged, reasons, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (tx['step'], tx['type'], tx['amount'], tx['oldbalanceOrg'], tx['newbalanceOrig'],
              tx['oldbalanceDest'], tx['newbalanceDest'], tx.get('isFraud'),
              score, int(flagged), json.dumps(reasons), status))
        return cur.lastrowid


def update_status(tx_id, status):
    # Admin decision: confirmed (real fraud) or cleared (false alarm)
    with get_conn() as conn:
        conn.execute('UPDATE transactions SET status = ? WHERE id = ?', (status, tx_id))


def get_transactions(status=None, limit=100):
    # Latest rows first, optionally only one status (e.g. pending)
    query = 'SELECT * FROM transactions'
    params = []
    if status:
        query += ' WHERE status = ?'
        params.append(status)
    query += ' ORDER BY id DESC LIMIT ?'
    params.append(limit)

    with get_conn() as conn:
        return [dict(row) for row in conn.execute(query, params)]


def get_transaction(tx_id):
    # One row by its id, or None if it doesn't exist
    with get_conn() as conn:
        row = conn.execute('SELECT * FROM transactions WHERE id = ?', (tx_id,)).fetchone()
        return dict(row) if row else None


def get_stats():
    # Count over the whole table, not just the rows the dashboard loads
    with get_conn() as conn:
        row = conn.execute('''
            SELECT COUNT(*) AS total,
                   COALESCE(SUM(flagged), 0) AS flagged,
                   COALESCE(SUM(status = 'pending'), 0) AS pending,
                   COALESCE(SUM(status = 'confirmed'), 0) AS confirmed
            FROM transactions
        ''').fetchone()
        return dict(row)


def reset_db():
    # Empty the table and restart the ids at 1, ready for a new run
    with get_conn() as conn:
        conn.execute('DELETE FROM transactions')
        conn.execute("DELETE FROM sqlite_sequence WHERE name = 'transactions'")


def get_performance():
    # Compare the model's flags and the admin's decisions with the true label
    with get_conn() as conn:
        row = conn.execute('''
            SELECT
                COALESCE(SUM(flagged = 1 AND is_fraud = 1), 0) AS caught,
                COALESCE(SUM(flagged = 1 AND is_fraud = 0), 0) AS false_alarms,
                COALESCE(SUM(flagged = 0 AND is_fraud = 1), 0) AS missed,
                COALESCE(SUM(status IN ('confirmed', 'cleared')), 0) AS reviewed,
                COALESCE(SUM((status = 'confirmed' AND is_fraud = 1)
                          OR (status = 'cleared' AND is_fraud = 0)), 0) AS admin_correct
            FROM transactions
        ''').fetchone()
    p = dict(row)

    # Precision: of the flags, how many were real fraud
    flags = p['caught'] + p['false_alarms']
    p['precision'] = p['caught'] / flags if flags else None

    # Recall: of all real fraud, how much the model caught
    frauds = p['caught'] + p['missed']
    p['recall'] = p['caught'] / frauds if frauds else None

    # How often the admin's decision matched the truth
    p['admin_accuracy'] = p['admin_correct'] / p['reviewed'] if p['reviewed'] else None
    return p


def get_scored():
    # Score, amount and true label of every risky transaction, for cost analysis
    with get_conn() as conn:
        rows = conn.execute('''
            SELECT score, amount, is_fraud FROM transactions
            WHERE type IN ('TRANSFER', 'CASH_OUT')
        ''')
        return [dict(row) for row in rows]