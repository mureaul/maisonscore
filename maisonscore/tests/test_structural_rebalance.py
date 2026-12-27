import unittest
import sqlite3
from datetime import date, timedelta

from app import (
    _optimize_structural_schedule,
    _projected_due_dates_for_period,
    _recurrence_dates_in_range,
    compute_structural_rebalance_plan,
)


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

    def test_long_frequency_tasks_are_balanced_across_months(self):
        today = date(2026, 1, 1)
        tasks = [
            {
                "id": task_id,
                "frequency": frequency,
                "days_interval": interval,
                "points": 20,
                "start_mmdd": "01-01",
                "end_mmdd": "12-31",
                "next_due": today.isoformat(),
            }
            for task_id, frequency, interval in [
                (1, "Trimestriel", 90),
                (2, "Trimestriel", 90),
                (3, "Trimestriel", 90),
                (4, "Semestriel", 182),
                (5, "Semestriel", 182),
                (6, "Annuel", 365),
            ]
        ]

        assigned, _, _ = _optimize_structural_schedule(
            fixed_rows=[],
            movable_rows=tasks,
            frequency_map={
                "Trimestriel": 90,
                "Semestriel": 182,
                "Annuel": 365,
            },
            today=today,
            horizon_end=date(2027, 1, 1),
        )

        def monthly_load_squared(due_dates):
            loads = {}
            for task in tasks:
                due = due_dates[task["id"]]
                while due <= date(2027, 1, 1):
                    month = (due.year, due.month)
                    loads[month] = loads.get(month, 0) + task["points"]
                    due += timedelta(days=task["days_interval"])
            return sum(points ** 2 for points in loads.values())

        original_dates = {task["id"]: today for task in tasks}
        self.assertLess(monthly_load_squared(assigned), monthly_load_squared(original_dates))
        self.assertEqual(set(assigned), {1, 2, 3, 4, 5, 6})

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

    def test_rebalance_preserves_occurrences_and_scores_in_protected_periods(self):
        today = date(2026, 1, 1)
        task = {
            "id": 1,
            "frequency": "Mensuel",
            "days_interval": 30,
            "points": 10,
            "start_mmdd": "01-01",
            "end_mmdd": "12-31",
            "next_due": "2026-02-01",
        }
        protected_windows = [
            {
                "kind": "score",
                "start": date(2026, 1, 1),
                "end": date(2026, 1, 31),
                "today": today,
                "history_start": today,
            },
            {
                "kind": "planning",
                "start": date(2026, 1, 1),
                "end": date(2026, 1, 31),
                "today": today,
                "history_start": today,
            },
        ]

        assigned, _, _ = _optimize_structural_schedule(
            fixed_rows=[],
            movable_rows=[task],
            frequency_map={"Mensuel": 30},
            today=today,
            horizon_end=date(2027, 1, 1),
            protected_windows=protected_windows,
        )
        new_due = assigned[1]

        original_score_occurrences = _projected_due_dates_for_period(
            task["next_due"], 30, "01-01", "12-31",
            date(2026, 1, 1), date(2026, 1, 31), today, today,
        )
        new_score_occurrences = _projected_due_dates_for_period(
            new_due.isoformat(), 30, "01-01", "12-31",
            date(2026, 1, 1), date(2026, 1, 31), today, today,
        )
        original_planning_occurrences = _recurrence_dates_in_range(
            date.fromisoformat(task["next_due"]), 30, "01-01", "12-31",
            date(2026, 1, 1), date(2026, 1, 31),
        )
        new_planning_occurrences = _recurrence_dates_in_range(
            new_due, 30, "01-01", "12-31",
            date(2026, 1, 1), date(2026, 1, 31),
        )

        self.assertEqual(len(new_score_occurrences), len(original_score_occurrences))
        self.assertEqual(len(new_planning_occurrences), len(original_planning_occurrences))

    def test_preview_rebalances_long_frequencies_and_keeps_constraints_fixed(self):
        conn = sqlite3.connect(":memory:")
        conn.row_factory = sqlite3.Row
        conn.executescript("""
            CREATE TABLE frequencies (name TEXT, days_interval INTEGER);
            CREATE TABLE completion_logs (task_id INTEGER, created_at TEXT, status TEXT);
            CREATE TABLE tasks (
                id INTEGER, title TEXT, zone TEXT, frequency TEXT, points INTEGER,
                start_mmdd TEXT, end_mmdd TEXT, is_constrained INTEGER,
                next_due TEXT, active INTEGER
            );
            INSERT INTO frequencies VALUES
                ('Mensuel', 30), ('Hebdo', 7), ('Trimestriel', 90),
                ('Semestriel', 182), ('Annuel', 365), ('Ponctuel', NULL);
        """)
        today = date.today()
        rows = [
            (1, "Candidate", "Kitchen", "Mensuel", 20, 0, today.isoformat()),
            (2, "Fixed", "Hall", "Mensuel", 30, 1, (today + timedelta(days=5)).isoformat()),
            (3, "Weekly", "Bath", "Hebdo", 5, 0, today.isoformat()),
            (4, "Quarterly", "Kitchen", "Trimestriel", 15, 0, today.isoformat()),
            (5, "Semiannual", "Hall", "Semestriel", 20, 0, today.isoformat()),
            (6, "Annual fixed", "Bath", "Annuel", 25, 1, (today + timedelta(days=10)).isoformat()),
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
        self.assertEqual(plan["eligible_count"], 3)
        self.assertEqual(
            {item["task_id"] for item in plan["schedule"]},
            {1, 4, 5},
        )
        self.assertIn(
            "Ponctuel",
            {item["frequency"] for item in plan["frequency_rows"]},
        )
        self.assertEqual(
            {event["task_id"] for event in plan["timeline"]},
            {1, 2, 3, 4, 5, 6},
        )
        self.assertEqual({event["task_id"] for event in fixed_events}, {2, 6})
        weekly_events = [event for event in plan["timeline"] if event["task_id"] == 3]
        self.assertTrue(weekly_events)
        self.assertNotIn(3, {item["task_id"] for item in plan["schedule"]})


if __name__ == "__main__":
    unittest.main()
