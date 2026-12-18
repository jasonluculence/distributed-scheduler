import unittest

from server import Lab, Step


class Scenario(unittest.TestCase):
    def setUp(self):
        self.lab = Lab()
        self.addCleanup(self.lab.directory.cleanup)
        self.act("submit")

    def act(self, action, worker="A", **kw):
        return self.lab.step(Step(action=action, worker=worker, **kw))

    def test_late(self):
        self.act("claim")
        self.act("advance")
        self.act("claim", "B")
        self.assertFalse(self.act("done")["events"][0]["ok"])
        job = self.act("done", "B")["jobs"][0]
        self.assertEqual((job["attempts"], job["result"]), (2, "25"))

    def test_renewal(self):
        self.act("claim")
        self.act("advance", seconds=15)
        self.act("heartbeat")
        self.act("advance", seconds=15)
        self.assertNotIn("B", self.act("claim", "B")["workers"])

    def test_invalid(self):
        with self.assertRaises(ValueError):
            self.act("done")
        with self.assertRaises(ValueError):
            self.act("submit", values=[9])
