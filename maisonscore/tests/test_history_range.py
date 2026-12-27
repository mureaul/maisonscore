import sqlite3
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

from app import history_logs, history_range_start


class HistoryRangeTests(unittest.TestCase):
    def test_ranges_use_inclusive_calendar_dates(self):
        today = date(2026, 12, 28)

        self.assertIsNone(history_range_start("all", today))
        self.assertEqual(history_range_start("7d", today), date(2026, 12, 22))
        self.assertEqual(history_range_start("30d", today), date(2026, 11, 29))
        self.assertEqual(history_range_start("3m", today), date(2026, 9, 28))
        self.assertEqual(history_range_start("12m", today), date(2025, 12, 28))
        self.assertEqual(history_range_start("12m", date(2024, 2, 29)), date(2023, 2, 28))

    def test_all_history_is_untruncated_and_can_be_filtered_by_member(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            db_path = Path(temp_dir) / "history.sqlite"
            conn = sqlite3.connect(db_path)
            conn.executescript(
                """
                CREATE TABLE members (id INTEGER PRIMARY KEY, name TEXT NOT NULL);
                CREATE TABLE tasks (id INTEGER PRIMARY KEY, icon TEXT);
                CREATE TABLE completion_logs (
                    id INTEGER PRIMARY KEY,
                    member_id INTEGER NOT NULL,
                    task_id INTEGER,
                    task_title TEXT,
                    zone TEXT,
                    status TEXT,
                    points INTEGER,
                    is_initiative INTEGER DEFAULT 0,
                    created_at TEXT,
                    minutes_spent INTEGER
                );
                INSERT INTO members (id, name) VALUES (1, 'Alice'), (2, 'Bob');
                """
            )
            conn.executemany(
                "INSERT INTO completion_logs (id, member_id, task_title, zone, status, points, created_at) "
                "VALUES (?, ?, 'Tâche', 'Maison', 'approved', 1, ?)",
                [
                    (log_id, 1 if log_id % 2 else 2, f"2000-01-{(log_id % 28) + 1:02d}T12:00:00")
                    for log_id in range(1, 106)
                ],
            )
            conn.commit()
            conn.close()

            def open_db():
                connection = sqlite3.connect(db_path)
                connection.row_factory = sqlite3.Row
                return connection

            with patch("app.get_conn", side_effect=open_db):
                all_logs = history_logs(history_range="all", user={"id": 1})["logs"]
            with patch("app.get_conn", side_effect=open_db):
                member_logs = history_logs(history_range="all", mine_only=True, user={"id": 1})["logs"]

        self.assertEqual(len(all_logs), 105)
        self.assertEqual(len(member_logs), 53)
        self.assertTrue(all(log["member_id"] == 1 for log in member_logs))


if __name__ == "__main__":
    unittest.main()
