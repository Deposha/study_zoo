import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class Storage:
    def __init__(self, path: str) -> None:
        self.path = Path(path)
        self.init_db()

    def connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.path)

    def init_db(self) -> None:
        with closing(self.connect()) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS quiz_results (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    username TEXT,
                    animal_key TEXT NOT NULL,
                    answers_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS feedback (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    username TEXT,
                    message TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            conn.commit()

    def save_result(
        self,
        user_id: int,
        username: str | None,
        animal_key: str,
        answers: list[dict[str, Any]],
    ) -> None:
        with closing(self.connect()) as conn:
            conn.execute(
                """
                INSERT INTO quiz_results (user_id, username, animal_key, answers_json, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    user_id,
                    username,
                    animal_key,
                    json.dumps(answers, ensure_ascii=False),
                    datetime.now(timezone.utc).isoformat(),
                ),
            )
            conn.commit()

    def save_feedback(self, user_id: int, username: str | None, message: str) -> None:
        with closing(self.connect()) as conn:
            conn.execute(
                """
                INSERT INTO feedback (user_id, username, message, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (user_id, username, message, datetime.now(timezone.utc).isoformat()),
            )
            conn.commit()
