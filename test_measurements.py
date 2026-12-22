import json
from pathlib import Path
from unittest import TestCase


class Evidence(TestCase):
    def test_workload_matrix(self):
        data=json.loads(Path("results/reliability.json").read_text())
        self.assertEqual(data["recovered"],8)
        for workers in (1,4):
            for size in (1,8):
                rows=[r for r in data["runs"] if r["workers"]==workers and r["size"]==size]
                self.assertEqual(len(rows),4)
                for row in rows:
                    self.assertEqual(row["jobs"],600)
                    self.assertAlmostEqual(row["elapsed_seconds"],row["ready_seconds"]+row["drain_seconds"])
