import unittest
from unittest.mock import Mock, patch
from monitor import Monitor, summarize


class MonitorTest(unittest.TestCase):
    def test_summary_active_first_and_completed_filter(self):
        data = {"tasks": [
            {"status": "done", "id": "done", "updated": "2026-12-19T01:00:00Z"},
            {"status": "running", "id": "old", "updated": "2026-12-19T00:00:00Z"},
            {"status": "queued", "id": "queued", "updated": "2026-12-19T01:00:00Z"},
            {"status": "blocked", "id": "blocked", "updated": "2026-12-19T00:00:00Z"},
            {"status": "running", "id": "new", "updated": "2026-12-19T01:00:00Z"},
        ]}
        counts, rows = summarize(data)
        self.assertEqual(counts, {"queued": 1, "running": 2, "done": 1, "blocked": 1})
        self.assertEqual([row["id"] for row in rows], ["blocked", "new", "old", "queued"])
        self.assertEqual(summarize(data, True)[1][-1]["id"], "done")
        self.assertEqual(summarize({"tasks": []}), ({"queued": 0, "running": 0, "done": 0, "blocked": 0}, []))

    def test_refresh_retries_and_preserves_last_successful_snapshot(self):
        monitor = Monitor.__new__(Monitor)
        monitor.root = Mock()
        monitor.path = Mock()
        monitor.poll_id = None
        monitor.snapshot = None
        monitor.last_success = None
        monitor.failure = False
        monitor.render = Mock()
        monitor.footer = Mock()
        snapshot = {"tasks": []}
        with patch("monitor.read_board", side_effect=[snapshot, ValueError("broken"), snapshot]):
            monitor.refresh()
            self.assertIs(monitor.snapshot, snapshot)
            self.assertFalse(monitor.failure)
            monitor.render.assert_called_once()
            monitor.refresh()
            self.assertIs(monitor.snapshot, snapshot)
            self.assertTrue(monitor.failure)
            self.assertIn("last good snapshot", monitor.footer.configure.call_args.kwargs["text"])
            monitor.refresh()
            self.assertFalse(monitor.failure)
            monitor.render.assert_called_once()
            self.assertEqual(monitor.root.after.call_count, 3)
            self.assertEqual(monitor.root.after_cancel.call_count, 2)
