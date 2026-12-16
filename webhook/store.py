"""Orders, and a record of every event we have seen."""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager

SCHEMA = """
CREATE TABLE IF NOT EXISTS orders (
    reference TEXT PRIMARY KEY,
    email     TEXT NOT NULL,
    amount    INTEGER NOT NULL CHECK (amount > 0),   -- kobo
    currency  TEXT NOT NULL DEFAULT 'NGN',
    status    TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'paid', 'review')),
    note      TEXT
);
CREATE TABLE IF NOT EXISTS events (
    fingerprint TEXT PRIMARY KEY,                    -- makes a repeat impossible to process twice
    type        TEXT NOT NULL,
    body        TEXT NOT NULL,
    received_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
"""


class Store:
    def __init__(self, path: str):
        self.path = path
        with self.transaction() as db:
            for statement in SCHEMA.split(";\n"):
                db.execute(statement)

    @contextmanager
    def transaction(self):
        """All or nothing: the event is recorded and the order updated together, or neither."""
        db = sqlite3.connect(self.path, timeout=10, isolation_level=None)
        db.row_factory = sqlite3.Row
        try:
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.execute("COMMIT")
        except BaseException:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise
        finally:
            db.close()

    def add_order(self, reference: str, email: str, amount: int) -> None:
        with self.transaction() as db:
            db.execute("INSERT INTO orders (reference, email, amount) VALUES (?, ?, ?)", (reference, email, amount))

    def order(self, reference: str) -> dict | None:
        with self.transaction() as db:
            row = db.execute("SELECT * FROM orders WHERE reference = ?", (reference,)).fetchone()
            return dict(row) if row else None
