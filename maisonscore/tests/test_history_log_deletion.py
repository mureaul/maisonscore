import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import delete_log


class HistoryLogDeletionTests(unittest.TestCase):
    def test_admin_delete_removes_one_history_entry(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            db_path = Path(temp_dir) / "history.sqlite"
            conn = sqlite3.connect(db_path)
            conn.execute("CREATE TABLE completion_logs (id INTEGER PRIMARY KEY)")
            conn.execute("INSERT INTO completion_logs (id) VALUES (41)")
            conn.commit()
            conn.close()

            with patch("app.get_conn", side_effect=lambda: sqlite3.connect(db_path)):
                result = delete_log(41, admin={"role": "admin"})

            conn = sqlite3.connect(db_path)
            remaining = conn.execute("SELECT COUNT(*) FROM completion_logs").fetchone()[0]
            conn.close()

        self.assertEqual(result, {"ok": True, "deleted": 1})
        self.assertEqual(remaining, 0)


if __name__ == "__main__":
    unittest.main()
