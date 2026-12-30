import contextlib
import io
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from factory import telegram_diagnostics as td
from factory import telegram_publisher as tp

NOW = datetime(2026, 12, 30, 9, 30, tzinfo=timezone.utc)
TOKEN = "123456:FAKETOKENabcdefghijklmnopqrstuvwxyz"


def png_bytes(width=100, height=100):
    return (
        b"\x89PNG\r\n\x1a\n"
        + (13).to_bytes(4, "big")
        + b"IHDR"
        + width.to_bytes(4, "big")
        + height.to_bytes(4, "big")
        + b"\x08\x02\x00\x00\x00"
        + b"\x00\x00\x00\x00"
    )


class TelegramDiagnosticsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.queue = self.root / "publish" / "telegram-queue.json"
        self.state = self.root / "publish" / "telegram-published-state.json"
        self.queue.parent.mkdir(parents=True)

    def tearDown(self):
        self.tmp.cleanup()

    def item(self, **overrides):
        item = {
            "id": "sample-1",
            "status": "approved",
            "approved_by_owner": True,
            "quality_gate_passed": True,
            "scheduled_at": "2020-01-01T09:27:00+03:00",
            "format": "telegram_post",
            "text": "Useful post",
            "sources": ["https://docs.example.com/source"],
        }
        item.update(overrides)
        return item

    def write_queue(self, *items):
        self.queue.write_text(
            json.dumps({"items": list(items)}, ensure_ascii=False), encoding="utf-8"
        )

    def write_state(self, published):
        self.state.write_text(
            json.dumps({"published": published}, ensure_ascii=False), encoding="utf-8"
        )

    def test_empty_missing_files_report_is_read_only(self):
        with patch("urllib.request.urlopen", side_effect=AssertionError("network call")):
            report = td.inspect(
                self.queue, self.state, now=NOW, env={}, root=self.root
            )
        self.assertEqual(report["summary"]["total_items"], 0)
        self.assertEqual(report["summary"]["state_total"], 0)
        self.assertEqual(report["items"], [])
        self.assertIsNone(report["next_scheduled"])
        self.assertFalse(report["credentials"]["telegram_bot_token_present"])
        text = td.format_report(report)
        self.assertIn("Очередь пуста", text)
        self.assertIn("Telegram API не вызывается", text)

    def test_report_classifies_items_and_never_prints_credentials(self):
        image = self.root / "media" / "cover.png"
        image.parent.mkdir(parents=True)
        image.write_bytes(png_bytes())
        future = (NOW + timedelta(days=1)).isoformat()
        self.write_queue(
            self.item(id="due-1", text="Due", images=["media/cover.png"]),
            self.item(id="future-1", scheduled_at=future, text="Future"),
            self.item(id="blocked-unapproved", approved_by_owner=False),
            self.item(id="blocked-test", test_only=True),
            self.item(id="blocked-media", images=["media/missing.png"]),
            self.item(id="published-1"),
            self.item(id="quarantined-1"),
        )
        self.write_state(
            {
                "published-1": {
                    "message_id": 10,
                    "url": "https://t.me/test_channel/10",
                    "verification": "telegram_api_acknowledged",
                },
                "quarantined-1": {
                    "message_id": None,
                    "url": None,
                    "verification": "quarantined_ambiguous",
                },
            }
        )
        env = {
            "TELEGRAM_BOT_TOKEN": TOKEN,
            "TELEGRAM_CHANNEL_ID": "@test_channel",
            "TELEGRAM_CHANNEL_USERNAME": "test_channel",
        }
        with patch("urllib.request.urlopen", side_effect=AssertionError("network call")):
            report = td.inspect(self.queue, self.state, now=NOW, env=env, root=self.root)
        summary = report["summary"]
        self.assertEqual(summary["total_items"], 7)
        self.assertEqual(summary["state_total"], 2)
        self.assertEqual(summary["published_in_queue"], 1)
        self.assertEqual(summary["quarantined_in_queue"], 1)
        self.assertEqual(summary["due_ready"], 1)
        self.assertEqual(summary["not_due"], 1)
        self.assertEqual(summary["blocked"], 3)
        self.assertEqual(summary["fatal"], 0)
        self.assertEqual(report["next_scheduled"]["id"], "due-1")
        decisions = {item["id"]: item["decision"] for item in report["items"]}
        self.assertEqual(decisions["due-1"], "due_ready")
        self.assertEqual(decisions["future-1"], "not_due")
        self.assertEqual(decisions["blocked-unapproved"], "blocked")
        self.assertEqual(decisions["blocked-test"], "blocked")
        self.assertEqual(decisions["blocked-media"], "blocked")
        self.assertEqual(decisions["published-1"], "published")
        self.assertEqual(decisions["quarantined-1"], "quarantined")
        self.assertTrue(report["credentials"]["telegram_bot_token_valid"])
        self.assertTrue(report["credentials"]["telegram_channel_id_valid"])
        self.assertTrue(report["credentials"]["telegram_channel_username_valid"])
        serialized = json.dumps(report, ensure_ascii=False)
        rendered = td.format_report(report)
        self.assertNotIn(TOKEN, serialized)
        self.assertNotIn(TOKEN, rendered)
        self.assertIn("ГОТОВ К ПУБЛИКАЦИИ", rendered)
        self.assertIn("КАРАНТИН", rendered)
        self.assertIn("BLOCKED_MEDIA", rendered)
        self.assertIn("media/missing.png", rendered)

    def test_invalid_token_is_reported_without_its_value(self):
        invalid = "123:short-secret"
        report = td.inspect(
            self.queue,
            self.state,
            now=NOW,
            env={"TELEGRAM_BOT_TOKEN": invalid, "TELEGRAM_CHANNEL_ID": "bad"},
            root=self.root,
        )
        self.assertTrue(report["credentials"]["telegram_bot_token_present"])
        self.assertFalse(report["credentials"]["telegram_bot_token_valid"])
        self.assertFalse(report["credentials"]["telegram_channel_id_valid"])
        rendered = td.format_report(report)
        self.assertIn("формат некорректен", rendered)
        self.assertNotIn(invalid, rendered)

    def test_custom_root_is_used_for_image_validation(self):
        image = self.root / "media" / "cover.png"
        image.parent.mkdir(parents=True)
        image.write_bytes(png_bytes())
        self.write_queue(self.item(id="with-image", images=["media/cover.png"]))
        report_ok = td.inspect(self.queue, self.state, now=NOW, env={}, root=self.root)
        self.assertEqual(report_ok["items"][0]["decision"], "due_ready")
        other_root = self.root / "other"
        other_root.mkdir()
        report_bad = td.inspect(self.queue, self.state, now=NOW, env={}, root=other_root)
        self.assertEqual(report_bad["items"][0]["decision"], "blocked")
        self.assertIn("BLOCKED_MEDIA", report_bad["items"][0]["reasons"])

    def test_fatal_items_are_counted(self):
        self.write_queue("not-an-object", {"status": "approved"})
        report = td.inspect(self.queue, self.state, now=NOW, env={}, root=self.root)
        self.assertEqual(report["summary"]["fatal"], 2)
        self.assertEqual(report["summary"]["blocked"], 2)

    def test_invalid_json_raises_diagnostics_error(self):
        self.queue.write_text("{broken", encoding="utf-8")
        with self.assertRaises(td.DiagnosticsError):
            td.inspect(self.queue, self.state, now=NOW, env={}, root=self.root)

        self.queue.write_text(json.dumps({"items": []}), encoding="utf-8")
        self.state.write_text("{broken", encoding="utf-8")
        with self.assertRaises(td.DiagnosticsError):
            td.inspect(self.queue, self.state, now=NOW, env={}, root=self.root)

        self.state.write_text(json.dumps({"published": []}), encoding="utf-8")
        with self.assertRaises(td.DiagnosticsError):
            td.inspect(self.queue, self.state, now=NOW, env={}, root=self.root)

    def test_cli_json_text_and_error_exit_codes(self):
        self.write_queue(self.item(id="cli-1"))
        with patch.dict(
            "os.environ",
            {"TELEGRAM_BOT_TOKEN": TOKEN, "TELEGRAM_CHANNEL_ID": "@test_channel"},
            clear=True,
        ), patch("urllib.request.urlopen", side_effect=AssertionError("network call")):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = td.main(
                    [
                        "--queue", str(self.queue),
                        "--state", str(self.state),
                        "--root", str(self.root),
                        "--json",
                    ]
                )
            self.assertEqual(code, 0)
            report = json.loads(out.getvalue())
            self.assertEqual(report["summary"]["due_ready"], 1)
            self.assertNotIn(TOKEN, out.getvalue())

            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = td.main(
                    [
                        "--queue", str(self.queue),
                        "--state", str(self.state),
                        "--root", str(self.root),
                    ]
                )
            self.assertEqual(code, 0)
            self.assertIn("Telegram Publisher diagnostics", out.getvalue())
            self.assertIn("ГОТОВ К ПУБЛИКАЦИИ", out.getvalue())
            self.assertNotIn(TOKEN, out.getvalue())

        self.queue.write_text("{broken", encoding="utf-8")
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            code = td.main(["--queue", str(self.queue), "--state", str(self.state)])
        self.assertEqual(code, 2)
        self.assertIn("DIAGNOSTICS_ERROR", err.getvalue())


if __name__ == "__main__":
    unittest.main()
