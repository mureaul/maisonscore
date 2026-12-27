import calendar
import sqlite3
import unittest
from datetime import date, timedelta

from app import compute_potential_breakdown_for_date


class MonthlyHistoryProjectionTests(unittest.TestCase):
    def test_future_month_uses_structural_due_override_and_reports_base_load(self):
        conn = sqlite3.connect(":memory:")
        conn.row_factory = sqlite3.Row
        conn.executescript("""
            CREATE TABLE app_settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
            INSERT INTO app_settings VALUES ('child_bonus_potential_percent', '100');
            CREATE TABLE frequencies (name TEXT, days_interval INTEGER);
            INSERT INTO frequencies VALUES ('Annuel', 365);
            CREATE TABLE completion_logs (
                status TEXT, task_id INTEGER, created_at TEXT, points INTEGER
            );
            CREATE TABLE tasks (
                id INTEGER, title TEXT, zone TEXT, frequency TEXT, points INTEGER,
                child_bonus INTEGER, icon TEXT, start_mmdd TEXT, end_mmdd TEXT,
                next_due TEXT, active INTEGER
            );
        """)
        today = date.today()
        next_month_start = date(
            today.year + (today.month == 12),
            today.month % 12 + 1,
            1,
        )
        month_end = date(
            next_month_start.year,
            next_month_start.month,
            calendar.monthrange(next_month_start.year, next_month_start.month)[1],
        )
        original_due = month_end + timedelta(days=40)
        override_due = (next_month_start + timedelta(days=3)).isoformat()
        conn.execute(
            """
            INSERT INTO tasks VALUES
                (1, 'Annual task', 'Hall', 'Annuel', 10, 5, 'broom',
                 '01-01', '12-31', ?, 1)
            """,
            (original_due.isoformat(),),
        )

        try:
            baseline = compute_potential_breakdown_for_date(
                conn,
                "month",
                month_end,
            )
            smoothed = compute_potential_breakdown_for_date(
                conn,
                "month",
                month_end,
                due_overrides={1: override_due},
            )
        finally:
            conn.close()

        self.assertEqual(baseline["base_points"], 0)
        self.assertEqual(smoothed["base_points"], 10)
        self.assertEqual(smoothed["potential_points"], 15)

    def test_inactive_task_overdue_score_is_marked_for_compensation(self):
        conn = sqlite3.connect(":memory:")
        conn.row_factory = sqlite3.Row
        year = date.today().year - 1
        conn.executescript("""
            CREATE TABLE app_settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
            INSERT INTO app_settings VALUES ('child_bonus_potential_percent', '100');
            CREATE TABLE frequencies (name TEXT, days_interval INTEGER);
            INSERT INTO frequencies VALUES ('Mensuel', 30);
            CREATE TABLE completion_logs (
                status TEXT, task_id INTEGER, created_at TEXT, points INTEGER
            );
            CREATE TABLE tasks (
                id INTEGER, title TEXT, zone TEXT, frequency TEXT, points INTEGER,
                child_bonus INTEGER, icon TEXT, start_mmdd TEXT, end_mmdd TEXT,
                next_due TEXT, active INTEGER
            );
        """)
        conn.execute(
            "INSERT INTO tasks VALUES (1, 'Inactive task', 'Hall', 'Mensuel', 10, 0, 'broom', '01-01', '12-31', ?, 0)",
            (date(year, 1, 1).isoformat(),),
        )
        conn.executemany(
            "INSERT INTO completion_logs VALUES ('approved', ?, ?, ?)",
            [
                (99, f"{year}-01-01T12:00:00+00:00", 0),
                (1, f"{year}-12-27T12:00:00+00:00", 10),
            ],
        )

        try:
            breakdown = compute_potential_breakdown_for_date(
                conn,
                "year",
                date(year, 12, 31),
            )
        finally:
            conn.close()

        task = next(
            task for group in breakdown["by_frequency"] for task in group["tasks"]
            if task["id"] == 1
        )
        self.assertEqual(task["completed_points"], 10)
        self.assertEqual(
            task["compensation_points"],
            (task["occurrences"] - 1) * task["points"],
        )


if __name__ == "__main__":
    unittest.main()
