import os
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient
from server import app
from worker import process_one


class Durable(TestCase):
    def test_restart(self):
        with TemporaryDirectory() as tmp, patch.dict(
            os.environ, APP_DB=tmp + "/queue.db", QUEUE_WORKERS="0"
        ):
            with TestClient(app) as client:
                job = {"id": "daily", "operation": "squares", "values": [3,4]}
                self.assertEqual(client.post("/api/jobs", json=job).status_code, 200)
                self.assertEqual(client.post("/api/jobs", json=job).status_code, 200)
                self.assertEqual(client.post("/api/jobs", json=dict(job,values=[])).status_code,422)
            with TestClient(app) as client:
                self.assertTrue(process_one(app.state.queue, "consumer"))
                self.assertFalse(process_one(app.state.queue, "consumer"))
                snapshot = client.get("/api/jobs").json()
                self.assertEqual(snapshot["jobs"][0]["result"],"25")
                self.assertEqual(len(snapshot["events"]),3)
                self.assertNotIn("token", snapshot["jobs"][0])
