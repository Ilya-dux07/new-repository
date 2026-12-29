import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from factory import vk_diagnostics


class VKDiagnosticsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.queue = root / "vk-queue.json"
        self.state = root / "vk-state.json"

    def tearDown(self):
        self.tmp.cleanup()

    def item(self, **overrides):
        item = {
            "id": "ready-1",
            "status": "approved",
            "approved_by_owner": True,
            "quality_gate_passed": True,
            "scheduled_at": "2026-12-29T09:17:00+03:00",
            "text": "Useful post",
            "sources": ["https://docs.example.com/source"],
        }
        item.update(overrides)
        return item

    def write_queue(self, *items):
        self.queue.write_text(json.dumps({"items": list(items)}, ensure_ascii=False), encoding="utf-8")

    def test_empty_queue_and_missing_state_are_reported_without_errors(self):
        report = vk_diagnostics.inspect(
            self.queue,
            self.state,
            now=datetime(2026, 12, 29, 6, 30, tzinfo=timezone.utc),
            env={},
        )
        self.assertEqual(report["summary"]["total_items"], 0)
        self.assertEqual(report["summary"]["state_total"], 0)
        self.assertFalse(report["credentials"]["vk_group_token_present"])
        self.assertIn("Очередь пуста", vk_diagnostics.format_report(report))

    def test_classifies_published_quarantine_due_future_and_blocked(self):
        self.write_queue(
            self.item(id="due-1"),
            self.item(id="future-1", scheduled_at="2027-01-01T09:17:00+03:00"),
            self.item(
                id="blocked-1",
                approved_by_owner=False,
                quality_gate_passed=False,
                text="   ",
                sources=["http://insecure.example.com"],
                scheduled_at="bad-date",
                cover="covers/test.png",
            ),
            self.item(id="published-1"),
            self.item(id="quarantine-1"),
        )
        self.state.write_text(
            json.dumps(
                {
                    "published": {
                        "published-1": {
                            "post_id": 5,
                            "url": "https://vk.ru/wall-123_5",
                            "verification": "wall.post_acknowledged",
                        },
                        "quarantine-1": {
                            "post_id": None,
                            "url": None,
                            "submission_status": "accepted but not confirmed; do not retry",
                        },
                    }
                }
            ),
            encoding="utf-8",
        )
        report = vk_diagnostics.inspect(
            self.queue,
            self.state,
            now=datetime(2026, 12, 29, 6, 30, tzinfo=timezone.utc),
            env={"VK_GROUP_TOKEN": "placeholder", "VK_GROUP_ID": "123"},
        )
        by_id = {item["id"]: item for item in report["items"]}
        self.assertEqual(by_id["due-1"]["decision"], "due_ready")
        self.assertEqual(by_id["future-1"]["decision"], "not_due")
        self.assertEqual(by_id["published-1"]["decision"], "published")
        self.assertEqual(by_id["published-1"]["post_url"], "https://vk.ru/wall-123_5")
        self.assertEqual(by_id["quarantine-1"]["decision"], "quarantined")
        self.assertEqual(by_id["blocked-1"]["decision"], "blocked")
        self.assertEqual(
            set(by_id["blocked-1"]["reasons"]),
            {
                "BLOCKED_UNAPPROVED",
                "BLOCKED_QUALITY_GATE",
                "BLOCKED_EMPTY_TEXT",
                "BLOCKED_SOURCES",
                "BLOCKED_SCHEDULE",
                "BLOCKED_COVER_TOKEN",
            },
        )
        self.assertEqual(
            report["summary"],
            {
                "total_items": 5,
                "state_total": 2,
                "published_in_queue": 1,
                "quarantined_in_queue": 1,
                "due_ready": 1,
                "not_due": 1,
                "blocked": 1,
                "fatal": 0,
            },
        )
        self.assertEqual(report["next_scheduled"]["id"], "due-1")

    def test_token_value_never_appears_in_report_or_formatted_output(self):
        self.write_queue(self.item())
        secret = "do-not-print-this-token"
        report = vk_diagnostics.inspect(
            self.queue,
            self.state,
            now=datetime(2026, 12, 29, 6, 30, tzinfo=timezone.utc),
            env={"VK_GROUP_TOKEN": secret, "VK_GROUP_ID": "123"},
        )
        self.assertTrue(report["credentials"]["vk_group_token_present"])
        self.assertTrue(report["credentials"]["vk_group_id_valid"])
        self.assertNotIn(secret, json.dumps(report, ensure_ascii=False))
        self.assertNotIn(secret, vk_diagnostics.format_report(report))

    def test_invalid_structure_raises_diagnostics_error(self):
        self.queue.write_text(json.dumps({"items": {"not": "a-list"}}), encoding="utf-8")
        with self.assertRaises(vk_diagnostics.DiagnosticsError):
            vk_diagnostics.inspect(self.queue, self.state, env={})
        self.queue.write_text("{broken json", encoding="utf-8")
        with self.assertRaises(vk_diagnostics.DiagnosticsError):
            vk_diagnostics.inspect(self.queue, self.state, env={})


if __name__ == "__main__":
    unittest.main()
