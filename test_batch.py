import unittest
import tempfile
from concurrent.futures import ThreadPoolExecutor
from scheduler import Queue
from worker import process_batch


class Batch(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.now = 100
        self.q = Queue(tmp.name+"/queue.db", lambda:self.now)
        for i in range(20):
            self.q.submit(str(i),[i])

    def test_claim_race(self):
        with ThreadPoolExecutor(4) as pool:
            groups = list(pool.map(lambda i:self.q.claim_many(str(i),8),range(4)))
        ids = [job["id"] for group in groups for job in group]
        self.assertEqual(len(ids),20)
        self.assertEqual(len(set(ids)),20)

    def test_expired_sibling(self):
        a,b = self.q.claim_many("w",2)
        self.now += 10
        self.q.update(a["id"],a["token"],"heartbeat")
        self.now += 20
        results=self.q.finish_many([dict(id=j["id"], token=j["token"], action="done") for j in (a,b)])
        self.assertEqual(results,[True,False])
        self.assertEqual(self.q.claim()["id"],b["id"])

    def test_rollback(self):
        a,b = self.q.claim_many("w",2)
        with self.assertRaises(ValueError):
            self.q.finish_many([dict(id=j["id"],token=j["token"],action=action)
                                for j,action in [(a,"done"),(b,"invalid")]])
        self.assertEqual(self.q.status(a["id"])["state"],"leased")

    def test_mixed_failure(self):
        self.q.submit("invalid",{"operation":"unknown","values":[1]},2)
        self.assertTrue(process_batch(self.q,"w",8))
        self.assertEqual(self.q.status("invalid")["state"],"ready")
        self.assertEqual(self.q.status("0")["state"],"done")
        self.assertEqual(self.q.status("7")["state"],"ready")
        for size in [0,33]:
            with self.assertRaises(ValueError):
                self.q.claim_many("w",size)
