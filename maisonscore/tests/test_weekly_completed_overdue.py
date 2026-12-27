import sqlite3
import unittest
from datetime import date
from unittest.mock import patch

from app import compute_potential_breakdown_for_date


class FrozenDate(date):
    @classmethod
    def today(cls):
        return cls(2026, 12, 28)


class WeeklyCompletedOverdueTests(unittest.TestCase):
    def test_completed_previous_week_occurrence_is_not_carried_into_week(self):
        conn = sqlite3.connect(":memory:")
        conn.row_factory = sqlite3.Row
        conn.executescript(
            """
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
            INSERT INTO tasks VALUES
                (1, 'Tête de loup', 'Chambre', 'Mensuel', 10, 0, 'broom',
                 '01-01', '12-31', '2026-12-27', 1);
            INSERT INTO completion_logs VALUES
                ('approved', 1, '2026-12-27T21:52:32+00:00', 10);
            """
        )

        try:
            with patch("app.date", FrozenDate):
                weekly = compute_potential_breakdown_for_date(
                    conn, "week", FrozenDate(2026, 12, 28)
                )
                monthly = compute_potential_breakdown_for_date(
                    conn, "month", FrozenDate(2026, 12, 28)
                )
                yearly = compute_potential_breakdown_for_date(
                    conn, "year", FrozenDate(2026, 12, 28)
                )
        finally:
            conn.close()

        def find_task(breakdown):
            return next(
                task
                for group in breakdown["by_frequency"]
                for task in group["tasks"]
                if task["id"] == 1
            )

        weekly_task = find_task(weekly)
        self.assertEqual(weekly_task["occurrences"], 0)
        self.assertEqual(weekly_task["completed_points"], 0)

        for breakdown in (monthly, yearly):
            task = find_task(breakdown)
            self.assertEqual(task["due_dates"], [{"date": "2026-12-27", "source": "actual"}])
            self.assertEqual(task["completed_points"], 10)

    def test_overdue_occurrences_not_shown_in_planning_are_compensated(self):
        conn = sqlite3.connect(":memory:")
        conn.row_factory = sqlite3.Row
        conn.executescript(
            """
            CREATE TABLE app_settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
            INSERT INTO app_settings VALUES ('child_bonus_potential_percent', '10');
            CREATE TABLE frequencies (name TEXT, days_interval INTEGER);
            INSERT INTO frequencies VALUES ('Quotidien', 1);
            CREATE TABLE completion_logs (
                status TEXT, task_id INTEGER, created_at TEXT, points INTEGER
            );
            CREATE TABLE tasks (
                id INTEGER, title TEXT, zone TEXT, frequency TEXT, points INTEGER,
                child_bonus INTEGER, icon TEXT, start_mmdd TEXT, end_mmdd TEXT,
                next_due TEXT, active INTEGER
            );
            INSERT INTO tasks VALUES
                (1, 'Faire le lit', 'Chambre de léo', 'Quotidien', 10, 5, 'broom',
                 '01-01', '12-31', '2026-12-24', 1);
            INSERT INTO completion_logs VALUES
                ('approved', 99, '2026-12-24T10:00:00+00:00', 0),
                ('approved', 1, '2026-12-26T10:00:00+00:00', 15),
                ('approved', 1, '2026-12-27T10:00:00+00:00', 15);
            """
        )

        try:
            with patch("app.date", FrozenDate):
                breakdown = compute_potential_breakdown_for_date(
                    conn, "month", FrozenDate(2026, 12, 28)
                )
        finally:
            conn.close()

        task = next(
            task
            for group in breakdown["by_frequency"]
            for task in group["tasks"]
            if task["id"] == 1
        )
        self.assertEqual(task["occurrences"], 8)
        self.assertEqual(task["subtotal"], 84)
        self.assertEqual(task["completed_points"], 30)
        self.assertEqual(task["compensation_points"], 21)


if __name__ == "__main__":
    unittest.main()
