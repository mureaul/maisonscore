import unittest
import sqlite3
from datetime import date, timedelta

from app import _optimize_structural_schedule, compute_structural_rebalance_plan


class StructuralRebalanceTests(unittest.TestCase):
    def test_annual_projection_spreads_repeated_monthly_occurrences(self):
        today = date(2026, 1, 1)
        tasks = [
            {
                "id": task_id,
                "frequency": "Mensuel",
                "days_interval": 30,
                "points": 10,
                "start_mmdd": "01-01",
                "end_mmdd": "12-31",
                "next_due": today.isoformat(),
            }
            for task_id in range(1, 5)
        ]

        assigned, before, after = _optimize_structural_schedule(
            fixed_rows=[],
            movable_rows=tasks,
            frequency_map={"Mensuel": 30},
            today=today,
            horizon_end=date(2027, 1, 1),
        )

        self.assertEqual(len(assigned), 4)
        self.assertLess(after["empty_days"], before["empty_days"])
        self.assertLess(after["empty_weeks"], before["empty_weeks"])

    def test_sunday_cap_avoids_adding_load_to_an_unavoidable_overloaded_sunday(self):
        today = date(2026, 1, 1)
        fixed = [{
            "id": 99,
            "frequency": "Unique",
            "days_interval": 0,
            "points": 70,
            "start_mmdd": "01-01",
            "end_mmdd": "12-31",
            "next_due": "2026-01-04",
        }]
        movable = [{
            "id": 1,
            "frequency": "Mensuel",
            "days_interval": 30,
            "points": 40,
            "start_mmdd": "01-01",
            "end_mmdd": "12-31",
            "next_due": today.isoformat(),
        }]

        _, _, after = _optimize_structural_schedule(
            fixed_rows=fixed,
            movable_rows=movable,
            frequency_map={"Mensuel": 30, "Unique": None},
            today=today,
            horizon_end=date(2027, 1, 1),
        )

        self.assertEqual(after["max_sunday_points"], 70)
        self.assertEqual(after["sunday_overflow_points"], 10)

    def test_existing_structural_occurrences_guide_new_task_placement(self):
        today = date(2026, 1, 1)
        fixed = [{
            "id": 1,
            "frequency": "Mensuel",
            "days_interval": 30,
            "points": 10,
            "start_mmdd": "01-01",
            "end_mmdd": "12-31",
            "next_due": today.isoformat(),
        }]
        new_task = [{
            "id": 2,
            "frequency": "Mensuel",
            "days_interval": 30,
            "points": 10,
            "start_mmdd": "01-01",
            "end_mmdd": "12-31",
            "next_due": today.isoformat(),
        }]

        assigned, _, _ = _optimize_structural_schedule(
            fixed_rows=fixed,
            movable_rows=new_task,
            frequency_map={"Mensuel": 30},
            today=today,
            horizon_end=date(2027, 1, 1),
            count_fixed_structural=True,
        )

        self.assertNotEqual(assigned[2], today)

    def test_first_due_stays_within_the_task_activity_window(self):
        today = date(2026, 1, 1)
        seasonal_task = [{
            "id": 1,
            "frequency": "Mensuel",
            "days_interval": 30,
            "points": 10,
            "start_mmdd": "02-01",
            "end_mmdd": "02-28",
            "next_due": today.isoformat(),
        }]

        assigned, _, _ = _optimize_structural_schedule(
            fixed_rows=[],
            movable_rows=seasonal_task,
            frequency_map={"Mensuel": 30},
            today=today,
            horizon_end=date(2027, 1, 1),
        )

        self.assertGreaterEqual(assigned[1], date(2026, 2, 1))
        self.assertLessEqual(assigned[1], date(2026, 2, 28))

    def test_preview_includes_constrained_structural_tasks_only(self):
        conn = sqlite3.connect(":memory:")
        conn.row_factory = sqlite3.Row
        conn.executescript("""
            CREATE TABLE frequencies (name TEXT, days_interval INTEGER);
            CREATE TABLE tasks (
                id INTEGER, title TEXT, zone TEXT, frequency TEXT, points INTEGER,
                start_mmdd TEXT, end_mmdd TEXT, is_constrained INTEGER,
                next_due TEXT, active INTEGER
            );
            INSERT INTO frequencies VALUES ('Mensuel', 30), ('Hebdo', 7);
        """)
        today = date.today()
        rows = [
            (1, "Candidate", "Kitchen", "Mensuel", 20, 0, today.isoformat()),
            (2, "Fixed", "Hall", "Mensuel", 30, 1, (today + timedelta(days=5)).isoformat()),
            (3, "Weekly", "Bath", "Hebdo", 5, 0, today.isoformat()),
        ]
        conn.executemany(
            "INSERT INTO tasks VALUES (?, ?, ?, ?, ?, '01-01', '12-31', ?, ?, 1)",
            rows,
        )

        try:
            plan = compute_structural_rebalance_plan(conn)
        finally:
            conn.close()

        fixed_events = [event for event in plan["timeline"] if event["is_constrained"]]
        self.assertTrue(fixed_events)
        self.assertEqual({event["task_id"] for event in plan["timeline"]}, {1, 2})
        self.assertTrue(all(event["is_constrained"] for event in fixed_events))


if __name__ == "__main__":
    unittest.main()
