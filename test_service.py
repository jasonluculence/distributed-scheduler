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


    def test_replacement_process_handles_another_job(self):
        import time
        with TemporaryDirectory() as tmp, patch.dict(os.environ,APP_DB=tmp+"/jobs.db",QUEUE_WORKERS="1"):
            with TestClient(app) as client:
                original=app.state.workers[0]
                original.terminate()
                original.wait(timeout=5)
                body=dict(id="sweep",operation="latency",values=[40,50,140,300],budget=100,priority=2)
                self.assertEqual(client.post("/api/jobs",json=body).status_code,200)
                for _ in range(100):
                    snapshot=client.get("/api/jobs").json()
                    if snapshot["jobs"][0]["state"]=="done":
                        break
                    time.sleep(.1)
                self.assertGreaterEqual(snapshot["restarts"],1)
                self.assertIn('"over_budget": 2',snapshot["jobs"][0]["result"])
                self.assertEqual(client.post("/api/jobs",json=dict(body,priority=0)).status_code,400)
                self.assertEqual(client.post("/api/jobs",json=dict(body,values=[-1])).status_code,400)

    def test_aging(self):
        from scheduler import Queue
        with TemporaryDirectory() as tmp:
            now=100
            q=Queue(tmp+"/queue.db",lambda:now)
            q.submit("normal",[1])
            now+=1
            q.submit("urgent",[2],2)
            first=q.claim()
            self.assertEqual(first["id"],"urgent")
            self.assertTrue(q.update(first["id"],first["token"],"done"))
            now+=61
            q.submit("later",[3],2)
            self.assertEqual(q.claim()["id"],"normal")

    def test_reclaim_keeps_original_rank(self):
        from scheduler import Queue
        with TemporaryDirectory() as tmp:
            now=100
            q=Queue(tmp+"/queue.db",lambda:now)
            q.submit("normal",[1])
            q.submit("urgent",[2],2)
            original=q.claim()
            now+=31
            retry=q.claim()
            self.assertEqual(retry["id"],"urgent")
            self.assertNotEqual(retry["token"],original["token"])
            self.assertFalse(q.update("urgent",original["token"],"done"))

    def test_legacy_migration(self):
        import sqlite3
        from scheduler import Queue
        with TemporaryDirectory() as tmp:
            path=tmp+"/queue.db"
            db=sqlite3.connect(path)
            db.execute("CREATE TABLE jobs(id TEXT PRIMARY KEY,payload TEXT,state TEXT,attempts INTEGER,due REAL,token TEXT,result TEXT)")
            db.execute("INSERT INTO jobs VALUES ('old','[1]','ready',0,0,NULL,NULL)")
            db.commit()
            db.close()
            self.assertEqual(Queue(path).claim()["id"],"old")
