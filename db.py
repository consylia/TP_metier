"""Couche d'accès aux données SQLite du gestionnaire de tâches."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

DB_PATH = Path(__file__).resolve().parent / "tasks.db"


@contextmanager
def connection() -> Iterator[sqlite3.Connection]:
    """Fournit une connexion commitée automatiquement et toujours fermée."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    """Crée la table et ses index si besoin."""
    with connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS tasks (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                title       TEXT    NOT NULL,
                description TEXT    NOT NULL DEFAULT '',
                due_date    TEXT,
                priority    TEXT    NOT NULL DEFAULT 'medium'
                            CHECK (priority IN ('low', 'medium', 'high')),
                completed   INTEGER NOT NULL DEFAULT 0 CHECK (completed IN (0, 1)),
                created_at  TEXT    NOT NULL DEFAULT (datetime('now')),
                updated_at  TEXT    NOT NULL DEFAULT (datetime('now'))
            )
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_tasks_completed ON tasks(completed)"
        )


def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "title": row["title"],
        "description": row["description"],
        "due_date": row["due_date"],
        "priority": row["priority"],
        "completed": bool(row["completed"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def list_tasks(status: str = "all", query: str = "") -> list[dict[str, Any]]:
    """Retourne les tâches filtrées, triées par statut, priorité et échéance."""
    sql = "SELECT * FROM tasks WHERE 1 = 1"
    params: list[Any] = []

    if status == "active":
        sql += " AND completed = 0"
    elif status == "done":
        sql += " AND completed = 1"

    if query:
        sql += " AND (LOWER(title) LIKE ? OR LOWER(description) LIKE ?)"
        like = f"%{query.lower()}%"
        params.extend([like, like])

    sql += """
        ORDER BY completed ASC,
                 CASE priority WHEN 'high' THEN 0 WHEN 'medium' THEN 1 ELSE 2 END ASC,
                 CASE WHEN due_date IS NULL THEN 1 ELSE 0 END ASC,
                 due_date ASC,
                 id DESC
    """

    with connection() as conn:
        rows = conn.execute(sql, params).fetchall()
    return [_row_to_dict(row) for row in rows]


def get_task(task_id: int) -> dict[str, Any] | None:
    with connection() as conn:
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
    return _row_to_dict(row) if row else None


def create_task(data: dict[str, Any]) -> dict[str, Any]:
    with connection() as conn:
        cursor = conn.execute(
            """
            INSERT INTO tasks (title, description, due_date, priority, completed)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                data["title"],
                data["description"],
                data["due_date"],
                data["priority"],
                int(data["completed"]),
            ),
        )
        task_id = cursor.lastrowid
    return get_task(task_id)


def update_task(task_id: int, changes: dict[str, Any]) -> dict[str, Any] | None:
    if not changes:
        return get_task(task_id)

    assignments = ", ".join(f"{field} = ?" for field in changes)
    values = [int(value) if field == "completed" else value for field, value in changes.items()]

    with connection() as conn:
        cursor = conn.execute(
            f"UPDATE tasks SET {assignments}, updated_at = datetime('now') WHERE id = ?",
            [*values, task_id],
        )
        if cursor.rowcount == 0:
            return None
    return get_task(task_id)


def delete_task(task_id: int) -> bool:
    with connection() as conn:
        cursor = conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
    return cursor.rowcount > 0
