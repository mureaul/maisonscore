import unittest
from datetime import date

from app import planning_due_for_task


class PlanningOccurrenceTests(unittest.TestCase):
    def test_early_validation_closes_nearby_quarterly_occurrence(self):
        today = date(2026, 12, 27)
        next_due = "2027-03-28"
        history_start = date(2026, 1, 1)

        self.assertEqual(
            planning_due_for_task(
                next_due,
                "Trimestriel",
                90,
                today,
                history_start_date=history_start,
            ),
            date(2026, 12, 28),
        )
        self.assertIsNone(
            planning_due_for_task(
                next_due,
                "Trimestriel",
                90,
                today,
                last_validated_at="2026-12-27T21:54:32+00:00",
                history_start_date=history_start,
            )
        )

    def test_completion_outside_early_window_does_not_close_next_occurrence(self):
        due = planning_due_for_task(
            "2027-03-28",
            "Trimestriel",
            90,
            date(2026, 12, 27),
            last_validated_at="2026-12-20T21:54:32+00:00",
            history_start_date=date(2026, 1, 1),
        )

        self.assertEqual(due, date(2026, 12, 28))


if __name__ == "__main__":
    unittest.main()
