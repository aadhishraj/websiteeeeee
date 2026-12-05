from datetime import datetime, timezone
import re
import sqlite3
from contextlib import closing

from .config import DEMO_DB_PATH, DEMO_TRANSACTIONS


def initialize_demo_database() -> None:
    with closing(sqlite3.connect(DEMO_DB_PATH)) as database:
        with database:
            database.execute(
                """CREATE TABLE IF NOT EXISTS demo_transactions (
                    transaction_id TEXT PRIMARY KEY,
                    status TEXT NOT NULL,
                    amount TEXT NOT NULL,
                    currency TEXT NOT NULL,
                    failure_code TEXT NOT NULL,
                    failure_message TEXT NOT NULL,
                    occurred_at TEXT NOT NULL,
                    next_step TEXT NOT NULL
                )"""
            )
            database.execute(
                """CREATE TABLE IF NOT EXISTS action_audit (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    origin TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    action TEXT NOT NULL,
                    category TEXT NOT NULL,
                    outcome TEXT NOT NULL,
                    step_index INTEGER
                )"""
            )
            database.executemany(
                """INSERT OR IGNORE INTO demo_transactions
                   (transaction_id, status, amount, currency, failure_code,
                    failure_message, occurred_at, next_step)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                DEMO_TRANSACTIONS,
            )


def record_audit_event(
    event_type: str,
    action: str,
    category: str,
    outcome: str,
    origin: str,
    step_index: int | None = None,
) -> None:
    initialize_demo_database()
    with closing(sqlite3.connect(DEMO_DB_PATH)) as database:
        with database:
            database.execute(
                """INSERT INTO action_audit
                   (created_at, origin, event_type, action, category, outcome, step_index)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (
                    datetime.now(timezone.utc).isoformat(),
                    origin,
                    event_type,
                    action,
                    category,
                    outcome,
                    step_index,
                ),
            )


def list_audit_events(limit: int = 100) -> list[dict]:
    initialize_demo_database()
    with closing(sqlite3.connect(DEMO_DB_PATH)) as database:
        database.row_factory = sqlite3.Row
        rows = database.execute(
            """SELECT created_at, origin, event_type, action, category, outcome, step_index
               FROM action_audit ORDER BY id DESC LIMIT ?""",
            (max(1, min(limit, 500)),),
        ).fetchall()
    return [dict(row) for row in rows]


def list_demo_transactions() -> list[dict]:
    initialize_demo_database()
    with closing(sqlite3.connect(DEMO_DB_PATH)) as database:
        rows = database.execute(
            """SELECT transaction_id, status, amount, currency
               FROM demo_transactions ORDER BY transaction_id"""
        ).fetchall()
    return [
        {
            "transaction_id": row[0],
            "status": row[1],
            "amount": row[2],
            "currency": row[3],
        }
        for row in rows
    ]


def lookup_demo_transaction(transaction_id: str) -> dict | None:
    initialize_demo_database()
    with closing(sqlite3.connect(DEMO_DB_PATH)) as database:
        database.row_factory = sqlite3.Row
        row = database.execute(
            "SELECT * FROM demo_transactions WHERE transaction_id = ?",
            (transaction_id.strip().upper(),),
        ).fetchone()
    return dict(row) if row is not None else None


def is_payment_failure_question(message: str) -> bool:
    has_payment = re.search(r"\b(payments?|transactions?|charges?|checkout)\b", message, re.IGNORECASE)
    has_failure = re.search(r"\b(fail(?:ed|ure)?|declin(?:ed|e)|error|unsuccessful)\b", message, re.IGNORECASE)
    return has_payment is not None and has_failure is not None


def get_requested_demo_transaction_id(message: str) -> str | None:
    match = re.search(r"\b(?:IF-DEMO-\d{4}|TXN-[A-Z0-9-]+)\b", message, re.IGNORECASE)
    return match.group(0).upper() if match else None


def investigate_demo_payment(message: str) -> dict:
    transaction_id = get_requested_demo_transaction_id(message)
    if transaction_id is None:
        samples = list_demo_transactions()
        ids = ", ".join(item["transaction_id"] for item in samples)
        return {
            "reply": (
                "I haven't looked up a transaction yet. This demo can only access the local SQLite "
                f"sandbox. Please provide a demo transaction ID: {ids}."
            ),
            "clarification_question": "Which demo transaction ID should I look up?",
            "payment_investigation": {
                "transaction": None,
                "demo_transactions": samples,
                "source": "Local SQLite demo sandbox",
            },
        }

    transaction = lookup_demo_transaction(transaction_id)
    if transaction is None:
        return {
            "reply": (
                f"No transaction with ID {transaction_id} was found in the local demo database. "
                "I have not retrieved any payment details."
            ),
            "clarification_question": (
                "Please check the transaction ID. Should I look up one of these demo records instead?"
            ),
            "payment_investigation": {
                "transaction": None,
                "demo_transactions": list_demo_transactions(),
                "source": "Local SQLite demo sandbox",
            },
        }

    reply = (
        f"Transaction {transaction['transaction_id']} failed in the local demo sandbox. "
        f"The stored error code is {transaction['failure_code']}: {transaction['failure_message']} "
        f"The sandbox record suggests: {transaction['next_step']}"
    )
    return {
        "reply": reply,
        "clarification_question": "",
        "payment_investigation": {
            "transaction": transaction,
            "demo_transactions": [],
            "source": "Local SQLite demo sandbox",
        },
    }
