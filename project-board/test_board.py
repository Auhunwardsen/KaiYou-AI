from concurrent.futures import ThreadPoolExecutor
import copy
import http.client
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from board import change_task, make_server, publish_overview, read_board, validate, write_guard


SAMPLE = {"schema_version": 1, "tasks": [{
    "id": "sample", "title": "Sample", "owner": "Local", "status": "queued",
    "detail": "", "updated": "2026-12-18T18:05:00Z",
}]}


class BoardTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "progress.json"
        self.path.write_text(json.dumps(SAMPLE), encoding="utf-8")

    def test_update_and_invalid_update_leaves_snapshot_intact(self):
        change_task(self.path, "sample", {"status": "running", "detail": "Rendering"})
        change_task(self.path, "another", {"title": "Another", "owner": "Local"}, add=True)
        before = self.path.read_bytes()
        with self.assertRaisesRegex(ValueError, "limit 120"):
            change_task(self.path, "sample", {"title": "x" * 121})
        self.assertEqual(self.path.read_bytes(), before)
        result = read_board(self.path)["tasks"]
        self.assertEqual([task["status"] for task in result], ["running", "queued"])
        self.assertEqual(result[0]["detail"], "Rendering")

    def test_invalid_display_text(self):
        for field in ("title", "owner", "detail"):
            for value in ("bad\0text", "\ud800"):
                sample = copy.deepcopy(SAMPLE)
                sample["tasks"][0][field] = value
                self.path.write_text(json.dumps(sample), encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "invalid text"):
                    read_board(self.path)

    def test_deeply_nested_file_is_a_read_error(self):
        self.path.write_bytes(b"[" * 5000 + b"]" * 5000)
        with self.assertRaises(ValueError):
            read_board(self.path)

    def test_strict_schema_and_concurrent_writes(self):
        sample = copy.deepcopy(SAMPLE)
        sample["tasks"].append(dict(sample["tasks"][0]))
        with self.assertRaisesRegex(ValueError, "duplicate id"):
            validate(sample)
        with write_guard(self.path):
            with self.assertRaisesRegex(ValueError, "holds the board lock"):
                change_task(self.path, "sample", {"status": "done"})
        self.assertEqual(read_board(self.path), SAMPLE)

    def test_overview_keeps_task_text_in_one_table_row(self):
        with patch("board.PROGRESS", self.path):
            change_task(self.path, "sample", {
                "title": "Review | results",
                "owner": "[Local]",
                "detail": "<b>raw</b> & *literal*\n`code`\t| next",
                "status": "done",
            })
        report = self.path.with_name("STATUS.md").read_text(encoding="utf-8")
        self.assertIn("**1 of 1 completed**", report)
        rows = [line for line in report.splitlines() if line.startswith("| Review")]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].count("|"), 5)
        self.assertIn("Review &#124; results | &#91;Local&#93;", rows[0])
        self.assertIn("&lt;b&gt;raw&lt;/b&gt; &amp; &#42;literal&#42; &#96;code&#96; &#124; next", rows[0])

    def test_overview_and_snapshot_stay_consistent_across_writers(self):
        publishing = threading.Event()
        complete_publish = threading.Event()

        def wait_to_publish(path, snapshot):
            publishing.set()
            if not complete_publish.wait(timeout=5):
                raise TimeoutError("test did not release the Markdown publisher")
            publish_overview(path, snapshot)

        with patch("board.PROGRESS", self.path), ThreadPoolExecutor(max_workers=1) as executor:
            with patch("board.publish_overview", side_effect=wait_to_publish):
                first = executor.submit(change_task, self.path, "sample", {"status": "running"})
                try:
                    self.assertTrue(publishing.wait(timeout=5))
                    with self.assertRaisesRegex(ValueError, "holds the board lock"):
                        change_task(self.path, "another", {"title": "Another", "owner": "Local"}, add=True)
                finally:
                    complete_publish.set()
                first.result(timeout=5)
            change_task(self.path, "another", {"title": "Another", "owner": "Local"}, add=True)

        self.assertEqual([task["id"] for task in read_board(self.path)["tasks"]], ["sample", "another"])
        report = self.path.with_name("STATUS.md").read_text(encoding="utf-8")
        self.assertIn("## Running\n", report)
        self.assertIn("| Sample | Local |", report)
        self.assertIn("## Queued\n", report)
        self.assertIn("| Another | Local |", report)

    def test_running_cap_keeps_queue_and_history(self):
        for i in range(15):
            change_task(self.path, f"task-{i}", {"status":"running","title":"Task","owner":"Agent"}, add=True)
        with self.assertRaisesRegex(ValueError, "15 production"):
            change_task(self.path, "sample", {"status":"running"})
        change_task(self.path, "task-0", {"detail":"still running"})
        change_task(self.path, "task-0", {"status":"done"})
        change_task(self.path, "sample", {"status":"running"})
        self.assertEqual(len(read_board(self.path)["tasks"]), 16)

    def test_local_http_routes(self):
        with make_server(0, self.path) as server:
            self.assertEqual(server.server_address[0], "127.0.0.1")
            worker = threading.Thread(target=server.serve_forever)
            worker.start()
            try:
                host = f"127.0.0.1:{server.server_port}"
                client = http.client.HTTPConnection(host, timeout=3)
                for route in ("/", "/board.css", "/board.js", "/progress.json"):
                    client.request("GET", route)
                    response = client.getresponse()
                    payload = response.read()
                    self.assertEqual(response.status, 200)
                    self.assertEqual(response.getheader("Cache-Control"), "no-store")
                    if route == "/progress.json":
                        self.assertEqual(json.loads(payload), SAMPLE)
                client.request("GET", "/README.md")
                response = client.getresponse()
                self.assertEqual(response.status, 404)
                response.read()
                client.request("GET", "/progress.json", headers={"Host": "project-board.invalid"})
                response = client.getresponse()
                self.assertEqual(response.status, 403)
                response.read()
                self.path.write_text("invalid", encoding="utf-8")
                client.request("GET", "/progress.json")
                response = client.getresponse()
                self.assertEqual(response.status, 503)
                response.read()
                client.close()
            finally:
                server.shutdown()
                worker.join()
