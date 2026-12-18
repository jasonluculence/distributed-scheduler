import io
import json
import unittest
from concurrent.futures import ThreadPoolExecutor
from tempfile import TemporaryDirectory
from threading import Thread
from types import SimpleNamespace
from unittest.mock import Mock

from scheduler import Handler, Queue, rpc, server
from worker import drain


class TestQueue(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = tmp.name + "/jobs.db"
        self.now = 100
        self.q = Queue(self.path, lambda: self.now)
        self.q.submit("a", [3, 4])

    def test_restart_and_duplicates(self):
        q = Queue(self.path)
        q.submit("a", [3, 4])
        with self.assertRaises(ValueError):
            q.submit("a", [1])
        self.assertEqual(q.claim()["id"], "a")
        self.assertIsNone(q.claim())

    def test_race(self):
        with ThreadPoolExecutor(8) as pool:
            self.assertEqual(
                sum(map(bool, pool.map(lambda _: self.q.claim(), range(16)))), 1
            )

    def test_stale_completion(self):
        old = self.q.claim()["token"]
        self.now += 30
        self.assertFalse(self.q.update("a", old, "done"))
        new = self.q.claim()["token"]
        self.assertFalse(self.q.update("a", old, "done"))
        self.assertTrue(self.q.update("a", new, "done"))

    def test_heartbeat(self):
        token = self.q.claim()["token"]
        self.now += 20
        self.q.update("a", token, "heartbeat")
        self.now += 20
        self.assertIsNone(self.q.claim())

    def test_retry(self):
        for i in range(3):
            token = self.q.claim()["token"]
            self.q.update("a", token, "fail")
            self.assertIsNone(self.q.claim())
            self.now += 2 ** (i + 1)
        self.assertEqual(self.q.status("a")["state"], "dead")

    def test_crashes(self):
        for _ in range(3):
            self.assertTrue(self.q.claim())
            self.now += 31
        self.assertIsNone(self.q.claim())
        self.assertEqual(self.q.status("a")["state"], "dead")

    def test_http_in_memory(self):
        def request(route, **fields):
            body = json.dumps(fields).encode()
            header = f"POST /{route} HTTP/1.0\r\nContent-Length: {len(body)}\r\n\r\n"
            socket = Mock()
            socket.makefile.return_value = io.BytesIO(header.encode() + body)
            Handler(socket, ("127.0.0.1", 1), SimpleNamespace(queue=self.q))
            response = b"".join(call.args[0] for call in socket.sendall.call_args_list)
            self.assertIn(b"200 OK", response)
            return json.loads(response.split(b"\r\n\r\n")[1])

        job = request("claim")
        self.assertTrue(
            request("update", id="a", token=job["token"], action="done", result=25)
        )
        self.assertEqual(request("status", id="a")["state"], "done")

    def test_transport(self):
        with server(self.path, 0) as http:
            t = Thread(target=http.serve_forever)
            t.start()
            try:
                port = http.server_port
                drain(port)
                self.assertEqual(rpc("status", port, id="a")["result"], "25")
            finally:
                http.shutdown()
                t.join()
