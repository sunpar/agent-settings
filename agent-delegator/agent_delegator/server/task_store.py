"""SQLite persistence for delegated tasks, each stored as one JSON document."""

import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path


def now() -> str:
    """Return the current UTC time as an ISO 8601 string."""
    return datetime.now(UTC).isoformat(timespec="seconds")


class TaskStore:
    """Task documents keyed by task id.

    Only the orchestrator's event loop writes, so read-modify-write updates need no locking.
    """

    def __init__(self, path: Path):
        """Open (or create) the task database.

        Args:
            path (Path): SQLite file location.
        """
        self.db = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS tasks (id TEXT PRIMARY KEY, created_at TEXT NOT NULL, doc TEXT NOT NULL)"
        )

    def put(self, task: dict) -> dict:
        """Insert or replace a task document, stamping updatedAt."""
        task["updatedAt"] = now()
        self.db.execute(
            "INSERT INTO tasks VALUES (?, ?, ?) ON CONFLICT(id) DO UPDATE SET doc = excluded.doc",
            (task["taskId"], task["createdAt"], json.dumps(task)),
        )
        return task

    def get(self, task_id: str) -> dict:
        """Return a task document, raising KeyError if it does not exist."""
        row = self.db.execute("SELECT doc FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if row is None:
            raise KeyError(task_id)
        return json.loads(row[0])

    def update(self, task_id: str, **fields) -> dict:
        """Merge fields into a stored task and return the result."""
        return self.put(self.get(task_id) | fields)

    def list(self) -> list[dict]:
        """Return all tasks, newest first."""
        return [
            json.loads(doc) for (doc,) in self.db.execute("SELECT doc FROM tasks ORDER BY created_at DESC")
        ]
