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
                status TEXT, task_id INTEGER, created_at TEXT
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


if __name__ == "__main__":
    unittest.main()
