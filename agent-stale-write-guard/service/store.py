"""SQLite ticket store.

Two write paths exist on purpose:

  write_unconditional  replaces the record whatever its version is
  write_if_version     compare-and-swap: one conditional UPDATE statement

The compare-and-swap never looks the version up first. The version test is
part of the WHERE clause, so check and write are one atomic statement.
"""
from __future__ import annotations

import sqlite3
from typing import Any

FIELDS = ("status", "priority", "assigned_to")

SCHEMA = """
CREATE TABLE IF NOT EXISTS tickets (
    id          INTEGER PRIMARY KEY,
    status      TEXT NOT NULL,
    priority    TEXT NOT NULL,
    assigned_to TEXT NOT NULL,
    version     INTEGER NOT NULL
)
"""


class TicketStore:
    def __init__(self, path: str):
        self.path = path
        with self._connect() as db:
            db.execute(SCHEMA)

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, timeout=30)
        db.row_factory = sqlite3.Row
        return db

    def insert(self, ticket_id: int, status: str, priority: str, assigned_to: str) -> None:
        with self._connect() as db:
            db.execute(
                "INSERT INTO tickets (id, status, priority, assigned_to, version) VALUES (?, ?, ?, ?, 1)",
                (ticket_id, status, priority, assigned_to),
            )

    def get(self, ticket_id: int) -> dict[str, Any] | None:
        with self._connect() as db:
            row = db.execute("SELECT * FROM tickets WHERE id = ?", (ticket_id,)).fetchone()
        return dict(row) if row else None

    def write_unconditional(self, ticket_id: int, status: str, priority: str, assigned_to: str) -> bool:
        """Replace the record. Returns False only if the ticket does not exist."""
        with self._connect() as db:
            cursor = db.execute(
                "UPDATE tickets SET status = ?, priority = ?, assigned_to = ?, version = version + 1 "
                "WHERE id = ?",
                (status, priority, assigned_to, ticket_id),
            )
        return cursor.rowcount == 1

    def write_if_version(self, ticket_id: int, status: str, priority: str, assigned_to: str,
                         expected_version: int) -> bool:
        """Replace the record only if its version still equals expected_version."""
        with self._connect() as db:
            cursor = db.execute(
                "UPDATE tickets SET status = ?, priority = ?, assigned_to = ?, version = version + 1 "
                "WHERE id = ? AND version = ?",
                (status, priority, assigned_to, ticket_id, expected_version),
            )
        return cursor.rowcount == 1
