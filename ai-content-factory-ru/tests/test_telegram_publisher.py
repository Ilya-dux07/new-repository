import contextlib
import io
import json
import tempfile
import unittest
import urllib.error
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

from factory import telegram_publisher as tp

NOW = datetime(2026, 12, 30, 9, 30, tzinfo=timezone.utc)
TOKEN = "123456:FAKETOKENabcdefghijklmnopqrstuvwxyz"
CHANNEL = "@test_channel"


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


def jpeg_bytes(width=100, height=100):
    sof_payload = (
        b"\x08"
        + height.to_bytes(2, "big")
        + width.to_bytes(2, "big")
        + b"\x03\x01\x11\x00\x02\x11\x01\x03\x11\x01"
    )
    sof = b"\xff\xc0" + (len(sof_payload) + 2).to_bytes(2, "big") + sof_payload
    return b"\xff\xd8" + sof + b"\xff\xd9"


def webp_bytes(width=100, height=100):
    payload = (
        b"\x00\x00\x00\x00"
        + (width - 1).to_bytes(3, "little")
        + (height - 1).to_bytes(3, "little")
    )
    chunk = b"VP8X" + len(payload).to_bytes(4, "little") + payload
    return b"RIFF" + (4 + len(chunk)).to_bytes(4, "little") + b"WEBP" + chunk


class TelegramPublisherTests(unittest.TestCase):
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

    def env(self, **overrides):
        env = {"TELEGRAM_BOT_TOKEN": TOKEN, "TELEGRAM_CHANNEL_ID": CHANNEL}
        env.update(overrides)
        return env

    def write_queue(self, *items):
        self.queue.write_text(
            json.dumps({"items": list(items)}, ensure_ascii=False), encoding="utf-8"
        )

    def call_publish(self, env=None, now=None):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = tp.publish(
                self.queue,
                self.state,
                self.root,
                self.env() if env is None else env,
                NOW if now is None else now,
            )
        return code, out.getvalue()

    def write_png(self, relative="media/cover.png", width=100, height=100):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(png_bytes(width, height))
        return relative

    def test_empty_queue_is_noop_without_credentials_or_api_calls(self):
        self.write_queue()
        with patch.object(tp, "api") as api:
            code, output = self.call_publish(env={})
        self.assertEqual(code, 0)
        api.assert_not_called()
        self.assertIn("NO_APPROVED_ITEMS", output)
        self.assertFalse(self.state.exists())

    def test_missing_or_invalid_credentials_block_before_api(self):
        self.write_queue(self.item())
        cases = [
            {},
            {"TELEGRAM_BOT_TOKEN": "not-a-token", "TELEGRAM_CHANNEL_ID": CHANNEL},
            {"TELEGRAM_BOT_TOKEN": TOKEN, "TELEGRAM_CHANNEL_ID": ""},
            {"TELEGRAM_BOT_TOKEN": TOKEN, "TELEGRAM_CHANNEL_ID": "12345"},
            {"TELEGRAM_BOT_TOKEN": TOKEN, "TELEGRAM_CHANNEL_ID": "-12345"},
            {"TELEGRAM_BOT_TOKEN": TOKEN, "TELEGRAM_CHANNEL_ID": "@abc"},
            {
                "TELEGRAM_BOT_TOKEN": TOKEN,
                "TELEGRAM_CHANNEL_ID": CHANNEL,
                "TELEGRAM_CHANNEL_USERNAME": "bad-name",
            },
        ]
        for env in cases:
            with self.subTest(env=sorted(env)):
                with patch.object(tp, "api") as api:
                    code, output = self.call_publish(env=env)
                self.assertEqual(code, 2)
                self.assertIn("BLOCKED", output)
                api.assert_not_called()
                self.assertFalse(self.state.exists())

    def test_unapproved_quality_gate_and_test_only_items_never_reach_api(self):
        cases = [
            self.item(id="unapproved", approved_by_owner=False),
            self.item(id="draft-status", status="draft"),
            self.item(id="quality", quality_gate_passed=False),
            self.item(id="test-flag", test_only=True),
            self.item(id="test-status", status="test_only"),
            self.item(id="test-mode", publication_mode="draft_test_only"),
            self.item(id="test-mode-2", publication_mode="owner_review"),
            self.item(id="test-flag-string", test_only="true"),
        ]
        for item in cases:
            with self.subTest(item_id=item["id"]):
                self.write_queue(item)
                with patch.object(tp, "api") as api:
                    code, output = self.call_publish()
                self.assertEqual(code, 0)
                api.assert_not_called()
                self.assertFalse(self.state.exists())
                if item["id"] == "quality":
                    self.assertIn("BLOCKED_QUALITY_GATE", output)
                else:
                    self.assertNotIn("PUBLISHED", output)

    def test_future_item_is_not_due_and_due_item_is_published(self):
        future = (NOW + timedelta(days=1)).isoformat()
        self.write_queue(
            self.item(id="future-1", scheduled_at=future, text="Future"),
            self.item(id="due-1", text="Due now"),
        )
        calls = []

        def fake_api(method, params, files, token):
            calls.append((method, dict(params), files, token))
            return {"message_id": 456}

        with patch.object(tp, "api", side_effect=fake_api):
            code, output = self.call_publish()
        self.assertEqual(code, 0)
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][0], "sendMessage")
        self.assertEqual(calls[0][1]["text"], "Due now")
        self.assertIn("NOT_DUE: future-1", output)
        state = json.loads(self.state.read_text(encoding="utf-8"))
        self.assertEqual(list(state["published"]), ["due-1"])

    def test_due_text_post_payload_and_state_record(self):
        self.write_queue(
            self.item(
                text="Useful post",
                parse_mode="html",
                disable_notification=True,
                protect_content=True,
                disable_web_page_preview=True,
            )
        )
        calls = []

        def fake_api(method, params, files, token):
            calls.append((method, dict(params), files, token))
            return {"message_id": 77}

        with patch.object(tp, "api", side_effect=fake_api):
            code, output = self.call_publish()
        self.assertEqual(code, 0)
        self.assertIn("PUBLISHED_API_ACCEPTED: sample-1 https://t.me/test_channel/77", output)
        self.assertEqual(len(calls), 1)
        method, params, files, token = calls[0]
        self.assertEqual(method, "sendMessage")
        self.assertEqual(
            params,
            {
                "chat_id": CHANNEL,
                "text": "Useful post",
                "parse_mode": "HTML",
                "disable_notification": True,
                "protect_content": True,
                "link_preview_options": {"is_disabled": True},
            },
        )
        self.assertIsNone(files)
        self.assertEqual(token, TOKEN)
        state = json.loads(self.state.read_text(encoding="utf-8"))
        record = state["published"]["sample-1"]
        self.assertEqual(record["message_id"], 77)
        self.assertEqual(record["url"], "https://t.me/test_channel/77")
        self.assertEqual(record["verification"], "telegram_api_acknowledged")
        self.assertEqual(record["format"], "telegram_post")
        self.assertEqual(record["method"], "sendMessage")
        self.assertEqual(record["media"], [])
        self.assertEqual(record["scheduled_at"], "2020-01-01T09:27:00+03:00")
        self.assertEqual(record["chat_id"], CHANNEL)
        self.assertIsInstance(record["published_at_unix"], int)
        self.assertFalse(self.state.with_name(self.state.name + ".tmp").exists())

    def test_numeric_channel_and_username_override_url(self):
        self.write_queue(self.item(id="numeric-1"))
        calls = []

        def fake_api(method, params, files, token):
            calls.append(dict(params))
            return {"message_id": 88}

        env = self.env(TELEGRAM_CHANNEL_ID="-1001234567890")
        with patch.object(tp, "api", side_effect=fake_api):
            code, _ = self.call_publish(env=env)
        self.assertEqual(code, 0)
        self.assertEqual(calls[0]["chat_id"], -1001234567890)
        state = json.loads(self.state.read_text(encoding="utf-8"))
        self.assertEqual(
            state["published"]["numeric-1"]["url"],
            "https://t.me/c/1234567890/88",
        )

        self.write_queue(self.item(id="username-1"))
        env = self.env(
            TELEGRAM_CHANNEL_ID="-1001234567890",
            TELEGRAM_CHANNEL_USERNAME="custom_channel",
        )
        with patch.object(tp, "api", side_effect=fake_api):
            code, _ = self.call_publish(env=env)
        self.assertEqual(code, 0)
        state = json.loads(self.state.read_text(encoding="utf-8"))
        self.assertEqual(
            state["published"]["username-1"]["url"],
            "https://t.me/custom_channel/88",
        )

    def test_duplicate_in_state_is_skipped_without_api_calls(self):
        self.write_queue(self.item())
        self.state.write_text(
            json.dumps(
                {
                    "published": {
                        "sample-1": {
                            "message_id": 1,
                            "url": "https://t.me/test_channel/1",
                            "verification": "telegram_api_acknowledged",
                        }
                    }
                }
            ),
            encoding="utf-8",
        )
        before = self.state.read_text(encoding="utf-8")
        with patch.object(tp, "api") as api:
            code, output = self.call_publish()
        self.assertEqual(code, 0)
        self.assertIn("SKIP_DUPLICATE", output)
        api.assert_not_called()
        self.assertEqual(self.state.read_text(encoding="utf-8"), before)

    def test_quarantined_publication_is_not_retried(self):
        self.write_queue(self.item())
        self.state.write_text(
            json.dumps(
                {
                    "published": {
                        "sample-1": {
                            "message_id": None,
                            "url": None,
                            "verification": "quarantined_ambiguous",
                        }
                    }
                }
            ),
            encoding="utf-8",
        )
        before = self.state.read_text(encoding="utf-8")
        with patch.object(tp, "api") as api:
            code, output = self.call_publish()
        self.assertEqual(code, 0)
        self.assertIn("SKIP_QUARANTINED", output)
        api.assert_not_called()
        self.assertEqual(self.state.read_text(encoding="utf-8"), before)

    def test_rejected_api_removes_pending_and_retries_next_run(self):
        self.write_queue(
            self.item(id="item-a", text="First"),
            self.item(id="item-b", text="Second"),
        )

        def failing_api(method, params, files, token):
            if params["text"] == "First":
                return {"message_id": 101}
            raise tp.TelegramRejected("sendMessage: Telegram API 400: Bad Request")

        with patch.object(tp, "api", side_effect=failing_api):
            code, output = self.call_publish()
        self.assertEqual(code, 1)
        self.assertIn("BLOCKED_API: item-b", output)
        state_after_error = json.loads(self.state.read_text(encoding="utf-8"))
        self.assertEqual(list(state_after_error["published"]), ["item-a"])
        self.assertEqual(state_after_error["published"]["item-a"]["message_id"], 101)

        calls = []

        def recovered_api(method, params, files, token):
            calls.append((method, params["text"]))
            return {"message_id": 102}

        with patch.object(tp, "api", side_effect=recovered_api):
            code, _ = self.call_publish()
        self.assertEqual(code, 0)
        self.assertEqual(calls, [("sendMessage", "Second")])
        state = json.loads(self.state.read_text(encoding="utf-8"))
        self.assertEqual(list(state["published"]), ["item-a", "item-b"])
        self.assertEqual(state["published"]["item-b"]["message_id"], 102)

    def test_ambiguous_api_quarantines_and_aborts(self):
        self.write_queue(
            self.item(id="amb-1", text="First"),
            self.item(id="amb-2", text="Second"),
        )

        def ambiguous_api(method, params, files, token):
            raise tp.TelegramAmbiguous("sendMessage: network/HTTP failure (TimeoutError)")

        with patch.object(tp, "api", side_effect=ambiguous_api):
            with self.assertRaises(tp.TelegramAmbiguous):
                with contextlib.redirect_stdout(io.StringIO()):
                    tp.publish(self.queue, self.state, self.root, self.env(), NOW)
        state = json.loads(self.state.read_text(encoding="utf-8"))
        self.assertEqual(list(state["published"]), ["amb-1"])
        record = state["published"]["amb-1"]
        self.assertIsNone(record["message_id"])
        self.assertEqual(record["verification"], "quarantined_ambiguous")
        self.assertIn("do not retry automatically", record["submission_status"])

        self.write_queue(self.item(id="amb-1", text="First"))
        before = self.state.read_text(encoding="utf-8")
        with patch.object(tp, "api") as api:
            code, output = self.call_publish()
        self.assertEqual(code, 0)
        self.assertIn("SKIP_QUARANTINED: amb-1", output)
        api.assert_not_called()
        self.assertEqual(self.state.read_text(encoding="utf-8"), before)

    def test_missing_message_id_quarantines_instead_of_recording_success(self):
        self.write_queue(self.item(id="no-id"))
        with patch.object(tp, "api", return_value={}):
            with self.assertRaises(tp.TelegramAmbiguous):
                with contextlib.redirect_stdout(io.StringIO()):
                    tp.publish(self.queue, self.state, self.root, self.env(), NOW)
        state = json.loads(self.state.read_text(encoding="utf-8"))
        self.assertIsNone(state["published"]["no-id"]["message_id"])
        self.assertEqual(
            state["published"]["no-id"]["verification"], "quarantined_ambiguous"
        )

    def test_invalid_item_fields_are_blocked_by_evaluation(self):
        self.write_png()
        cases = [
            ("sources", [], "BLOCKED_SOURCES"),
            ("sources", ["http://example.com/source"], "BLOCKED_SOURCES"),
            ("sources", ["https://example.com/source", 123], "BLOCKED_SOURCES"),
            ("scheduled_at", "", "BLOCKED_SCHEDULE"),
            ("scheduled_at", "not-a-date", "BLOCKED_SCHEDULE"),
            ("scheduled_at", "2020-01-01T09:27:00", "BLOCKED_SCHEDULE"),
            ("text", "", "BLOCKED_EMPTY_TEXT"),
            ("text", 123, "BLOCKED_TEXT_TYPE"),
            ("text", "x" * 4097, "BLOCKED_TEXT_TOO_LONG"),
            ("format", "vk_post", "BLOCKED_FORMAT"),
            ("parse_mode", "MarkdownV2", "BLOCKED_PARSE_MODE"),
            ("disable_notification", "yes", "BLOCKED_OPTIONS"),
            ("protect_content", 1, "BLOCKED_OPTIONS"),
        ]
        for field, value, reason in cases:
            with self.subTest(field=field, value=str(value)[:40]):
                result = tp.evaluate_item(self.item(**{field: value}), {}, NOW, self.root)
                self.assertEqual(result["decision"], "blocked")
                self.assertIn(reason, result["reasons"])

        bad = self.item(id="bad", sources=[], text="")
        result = tp.evaluate_item(bad, {}, NOW, self.root)
        self.assertEqual(result["decision"], "blocked")
        self.assertIn("BLOCKED_SOURCES", result["reasons"])
        self.assertIn("BLOCKED_EMPTY_TEXT", result["reasons"])

    def test_text_length_boundaries_use_utf16_units(self):
        self.assertEqual(tp.telegram_length("😀"), 2)
        valid = self.item(id="len-4096", text="a" * 4096)
        self.assertEqual(tp.evaluate_item(valid, {}, NOW, self.root)["decision"], "due_ready")
        too_long = self.item(id="len-4097", text="a" * 4097)
        self.assertIn(
            "BLOCKED_TEXT_TOO_LONG",
            tp.evaluate_item(too_long, {}, NOW, self.root)["reasons"],
        )
        emoji_valid = self.item(id="emoji-ok", text="😀" * 2048)
        self.assertEqual(
            tp.evaluate_item(emoji_valid, {}, NOW, self.root)["decision"], "due_ready"
        )
        emoji_long = self.item(id="emoji-bad", text="😀" * 2048 + "a")
        self.assertIn(
            "BLOCKED_TEXT_TOO_LONG",
            tp.evaluate_item(emoji_long, {}, NOW, self.root)["reasons"],
        )
        image = self.write_png()
        caption_ok = self.item(id="cap-ok", text="a" * 1024, images=[image])
        self.assertEqual(
            tp.evaluate_item(caption_ok, {}, NOW, self.root)["decision"], "due_ready"
        )
        caption_bad = self.item(id="cap-bad", text="a" * 1025, images=[image])
        self.assertIn(
            "BLOCKED_CAPTION_TOO_LONG",
            tp.evaluate_item(caption_bad, {}, NOW, self.root)["reasons"],
        )

    def test_image_validation_and_dimension_parsers(self):
        self.assertEqual(tp.image_dimensions(self._write_file("a.png", png_bytes(640, 480))), (640, 480))
        self.assertEqual(tp.image_dimensions(self._write_file("a.jpg", jpeg_bytes(800, 600))), (800, 600))
        self.assertEqual(tp.image_dimensions(self._write_file("a.webp", webp_bytes(300, 400))), (300, 400))
        self.assertIsNone(tp.image_dimensions(self._write_file("bad.png", b"not a png")))

        self.write_png("media/ok.png")
        self.assertEqual(tp.image_errors(["media/ok.png"], self.root), [])
        self.write_png("media/wide.png", 2100, 100)
        self.write_png("media/tall.png", 100, 2100)
        self.write_png("media/bigsum.png", 6000, 5000)
        self.write_png("media/ratio-edge.png", 2000, 100)
        self.write_png("media/invalid.png", 0, 100)
        (self.root / "media" / "empty.png").write_bytes(b"")
        (self.root / "media" / "bad.png").write_bytes(b"not a png")
        (self.root / "media" / "bad.svg").write_bytes(b"<svg/>")
        huge = self.root / "media" / "huge.png"
        with open(huge, "wb") as handle:
            handle.truncate(tp.MAX_PHOTO_BYTES + 1)

        bad_cases = [
            "not-a-list",
            [],
            ["media/missing.png"],
            [str(self.root / "media" / "ok.png")],
            ["../outside.png"],
            ["media/bad.svg"],
            ["media/empty.png"],
            ["media/bad.png"],
            ["media/bigsum.png"],
            ["media/wide.png"],
            ["media/tall.png"],
            ["media/huge.png"],
        ]
        for images in bad_cases:
            with self.subTest(images=str(images)):
                if images == []:
                    self.assertEqual(tp.image_errors(images, self.root), [])
                    continue
                problems = tp.image_errors(images, self.root)
                self.assertTrue(problems, images)
        self.assertEqual(tp.image_errors(["media/ratio-edge.png"], self.root), [])
        self.assertEqual(
            tp.image_errors(["media/ok.png"] * 10, self.root),
            [],
        )
        self.assertTrue(tp.image_errors(["media/ok.png"] * 11, self.root))
        result = tp.evaluate_item(
            self.item(id="bad-media", images=["media/missing.png"]), {}, NOW, self.root
        )
        self.assertIn("BLOCKED_MEDIA", result["reasons"])
        self.assertTrue(result["details"])

    def _write_file(self, relative, content):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        return path

    def test_photo_post_sends_multipart_and_records_state(self):
        image = self.write_png()
        self.write_queue(
            self.item(
                id="photo-1",
                text="Photo caption",
                images=[image],
                parse_mode="HTML",
                disable_notification=True,
                protect_content=True,
            )
        )
        calls = []

        def fake_api(method, params, files, token):
            calls.append((method, dict(params), files, token))
            return {"message_id": 501}

        with patch.object(tp, "api", side_effect=fake_api):
            code, _ = self.call_publish()
        self.assertEqual(code, 0)
        method, params, files, _ = calls[0]
        self.assertEqual(method, "sendPhoto")
        self.assertEqual(
            params,
            {
                "chat_id": CHANNEL,
                "caption": "Photo caption",
                "parse_mode": "HTML",
                "disable_notification": True,
                "protect_content": True,
            },
        )
        self.assertEqual(len(files), 1)
        self.assertEqual(files[0][0], "photo")
        self.assertEqual(files[0][1], (self.root / image).resolve())
        self.assertEqual(files[0][2], "image/png")
        state = json.loads(self.state.read_text(encoding="utf-8"))
        self.assertEqual(state["published"]["photo-1"]["method"], "sendPhoto")
        self.assertEqual(state["published"]["photo-1"]["media"], [image])

    def test_album_post_sends_media_group_with_caption_on_first(self):
        first = self.write_png("media/slide1.png")
        second = self.write_png("media/slide2.png")
        self.write_queue(
            self.item(
                id="album-1",
                text="Album caption",
                images=[first, second],
                parse_mode="HTML",
            )
        )

        def fake_api(method, params, files, token):
            self.assertEqual(method, "sendMediaGroup")
            self.assertEqual(
                params["media"],
                [
                    {
                        "type": "photo",
                        "media": "attach://photo0",
                        "caption": "Album caption",
                        "parse_mode": "HTML",
                    },
                    {"type": "photo", "media": "attach://photo1"},
                ],
            )
            self.assertEqual([entry[0] for entry in files], ["photo0", "photo1"])
            return [{"message_id": 601}, {"message_id": 602}]

        with patch.object(tp, "api", side_effect=fake_api):
            code, _ = self.call_publish()
        self.assertEqual(code, 0)
        state = json.loads(self.state.read_text(encoding="utf-8"))
        record = state["published"]["album-1"]
        self.assertEqual(record["message_id"], 601)
        self.assertEqual(record["message_ids"], [601, 602])
        self.assertEqual(record["method"], "sendMediaGroup")
        self.assertEqual(record["url"], "https://t.me/test_channel/601")

    def test_album_unexpected_result_count_quarantines(self):
        first = self.write_png("media/slide1.png")
        second = self.write_png("media/slide2.png")
        self.write_queue(self.item(id="album-bad", images=[first, second]))
        with patch.object(tp, "api", return_value=[{"message_id": 601}]):
            with self.assertRaises(tp.TelegramAmbiguous):
                with contextlib.redirect_stdout(io.StringIO()):
                    tp.publish(self.queue, self.state, self.root, self.env(), NOW)
        state = json.loads(self.state.read_text(encoding="utf-8"))
        self.assertEqual(
            state["published"]["album-bad"]["verification"], "quarantined_ambiguous"
        )

    def test_poll_sends_native_poll_and_state(self):
        self.write_queue(
            self.item(
                id="poll-1",
                format="telegram_poll",
                text="Poll description",
                parse_mode="HTML",
                poll={
                    "question": "Which option?",
                    "options": ["One", {"text": "Two"}, "Three"],
                    "type": "quiz",
                    "correct_option_ids": [0],
                    "explanation": "Because\nsecond line",
                    "is_anonymous": False,
                    "allows_revoting": True,
                    "open_period": 3600,
                },
            )
        )
        calls = []

        def fake_api(method, params, files, token):
            calls.append((method, dict(params), files, token))
            return {"message_id": 701}

        with patch.object(tp, "api", side_effect=fake_api):
            code, _ = self.call_publish()
        self.assertEqual(code, 0)
        method, params, files, _ = calls[0]
        self.assertEqual(method, "sendPoll")
        self.assertIsNone(files)
        self.assertEqual(
            params,
            {
                "chat_id": CHANNEL,
                "question": "Which option?",
                "options": [{"text": "One"}, {"text": "Two"}, {"text": "Three"}],
                "type": "quiz",
                "description": "Poll description",
                "description_parse_mode": "HTML",
                "is_anonymous": False,
                "allows_revoting": True,
                "correct_option_ids": [0],
                "explanation": "Because\nsecond line",
                "explanation_parse_mode": "HTML",
                "open_period": 3600,
            },
        )
        self.assertNotIn("text", params)
        self.assertNotIn("question_parse_mode", params)
        state = json.loads(self.state.read_text(encoding="utf-8"))
        record = state["published"]["poll-1"]
        self.assertEqual(record["message_id"], 701)
        self.assertEqual(record["format"], "telegram_poll")
        self.assertEqual(record["method"], "sendPoll")

    def test_poll_without_description_and_regular_flags(self):
        self.write_queue(
            self.item(
                id="poll-2",
                format="telegram_poll",
                text="",
                poll={
                    "question": "Pick one",
                    "options": ["A", "B"],
                    "allows_multiple_answers": True,
                    "shuffle_options": True,
                    "members_only": True,
                    "open_period": 60,
                },
            )
        )
        captured = {}

        def fake_api(method, params, files, token):
            captured.update(params)
            return {"message_id": 702}

        with patch.object(tp, "api", side_effect=fake_api):
            code, _ = self.call_publish()
        self.assertEqual(code, 0)
        self.assertNotIn("description", captured)
        self.assertNotIn("description_parse_mode", captured)
        self.assertIs(captured["allows_multiple_answers"], True)
        self.assertIs(captured["shuffle_options"], True)
        self.assertIs(captured["members_only"], True)
        self.assertEqual(captured["type"], "regular")

    def test_poll_validation_errors(self):
        good = {
            "question": "Q",
            "options": ["A", "B"],
            "type": "regular",
        }
        self.assertEqual(tp.poll_errors(good, NOW), [])
        good_quiz = {
            "question": "Q",
            "options": ["A", "B"],
            "type": "quiz",
            "correct_option_ids": [1],
            "explanation": "Line1\nLine2",
        }
        self.assertEqual(tp.poll_errors(good_quiz, NOW), [])

        now_unix = int(NOW.timestamp())
        bad_cases = [
            "not-a-dict",
            {"question": "Q", "options": ["A"], "description": "unsupported"},
            {"options": ["A"]},
            {"question": "x" * 301, "options": ["A"]},
            {"question": "Q", "options": []},
            {"question": "Q", "options": [f"o{i}" for i in range(13)]},
            {"question": "Q", "options": [""]},
            {"question": "Q", "options": ["x" * 101]},
            {"question": "Q", "options": [{"text": "A", "extra": 1}]},
            {"question": "Q", "options": ["A"], "type": "other"},
            {"question": "Q", "options": ["A"], "type": "quiz"},
            {"question": "Q", "options": ["A", "B"], "type": "quiz", "correct_option_ids": [2]},
            {"question": "Q", "options": ["A", "B"], "type": "quiz", "correct_option_ids": [1, 1]},
            {"question": "Q", "options": ["A", "B"], "correct_option_ids": [0]},
            {"question": "Q", "options": ["A"], "explanation": "why"},
            {
                "question": "Q", "options": ["A"], "type": "quiz",
                "correct_option_ids": [0], "explanation": "x" * 201,
            },
            {
                "question": "Q", "options": ["A"], "type": "quiz",
                "correct_option_ids": [0], "explanation": "a\nb\nc\nd",
            },
            {"question": "Q", "options": ["A"], "open_period": 4},
            {"question": "Q", "options": ["A"], "open_period": 2628001},
            {"question": "Q", "options": ["A"], "open_period": True},
            {
                "question": "Q", "options": ["A"],
                "open_period": 60, "close_date": now_unix + 60,
            },
            {"question": "Q", "options": ["A"], "close_date": now_unix + 4},
            {"question": "Q", "options": ["A"], "close_date": now_unix + 2628001},
            {"question": "Q", "options": ["A"], "is_anonymous": "yes"},
            {"question": "Q", "options": ["A"], "members_only": 1},
        ]
        for poll in bad_cases:
            with self.subTest(poll=str(poll)[:80]):
                self.assertTrue(tp.poll_errors(poll, NOW))

        valid_close = {"question": "Q", "options": ["A"], "close_date": now_unix + 3600}
        self.assertEqual(tp.poll_errors(valid_close, NOW), [])

        poll_item = self.item(
            id="poll-bad-desc",
            format="telegram_poll",
            text="x" * 1025,
            poll=good,
        )
        result = tp.evaluate_item(poll_item, {}, NOW, self.root)
        self.assertIn("BLOCKED_TEXT_TOO_LONG", result["reasons"])

        poll_ok_but_image = self.item(
            id="poll-img",
            format="telegram_poll",
            text="",
            poll=good,
            images=[self.write_png()],
        )
        result = tp.evaluate_item(poll_ok_but_image, {}, NOW, self.root)
        self.assertIn("BLOCKED_MEDIA", result["reasons"])

        poll_text_none = self.item(
            id="poll-text-none", format="telegram_poll", text=None, poll=good
        )
        result = tp.evaluate_item(poll_text_none, {}, NOW, self.root)
        self.assertIn("BLOCKED_TEXT_TYPE", result["reasons"])

    def test_malformed_queue_or_state_json_raises_without_api(self):
        self.queue.write_text("{broken", encoding="utf-8")
        with patch.object(tp, "api") as api:
            with self.assertRaises(tp.TelegramError):
                tp.publish(self.queue, self.state, self.root, self.env(), NOW)
        api.assert_not_called()
        self.assertFalse(self.state.exists())

        self.queue.write_text(json.dumps({"items": "not-a-list"}), encoding="utf-8")
        with patch.object(tp, "api") as api:
            with self.assertRaises(tp.TelegramError):
                tp.publish(self.queue, self.state, self.root, self.env(), NOW)
        api.assert_not_called()

        self.queue.write_text(json.dumps({"items": [self.item()]}), encoding="utf-8")
        self.state.write_text("[]", encoding="utf-8")
        with patch.object(tp, "api") as api:
            with self.assertRaises(tp.TelegramError):
                tp.publish(self.queue, self.state, self.root, self.env(), NOW)
        api.assert_not_called()

    def test_state_write_failure_blocks_before_api_call(self):
        self.write_queue(self.item())
        self.state.mkdir(parents=True)
        with patch.object(tp, "api") as api:
            with self.assertRaises(tp.TelegramError):
                with contextlib.redirect_stdout(io.StringIO()):
                    tp.publish(self.queue, self.state, self.root, self.env(), NOW)
        api.assert_not_called()

    def test_build_post_url_and_validators(self):
        self.assertTrue(tp.valid_bot_token(TOKEN))
        self.assertFalse(tp.valid_bot_token("123:short"))
        self.assertFalse(tp.valid_bot_token("99999:short"))
        for bad in ("12345", "-12345", "@abc", "@bad-name", "channel", ""):
            with self.subTest(channel_id=bad):
                self.assertFalse(tp.valid_channel_id(bad))
        for good in ("@test_channel", "-1001234567890"):
            self.assertTrue(tp.valid_channel_id(good))
        self.assertEqual(tp.build_post_url("@test_channel", 5), "https://t.me/test_channel/5")
        self.assertEqual(
            tp.build_post_url("-1001234567890", 5), "https://t.me/c/1234567890/5"
        )
        self.assertEqual(
            tp.build_post_url("-1001234567890", 5, "custom"), "https://t.me/custom/5"
        )
        self.assertIsNone(tp.build_post_url("-12345", 5))
        self.assertIsNone(tp.build_post_url("@test_channel", 5, "bad-name"))


class TelegramApiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.image = self.root / "cover.png"
        self.image.write_bytes(png_bytes())

    def tearDown(self):
        self.tmp.cleanup()

    def _response(self, payload_bytes, status=200):
        response = MagicMock()
        response.__enter__.return_value.read.return_value = payload_bytes
        response.__exit__.return_value = False
        response.status = status
        return response

    def test_api_success_json_and_request_shape(self):
        with patch("urllib.request.urlopen") as urlopen:
            urlopen.return_value = self._response(
                json.dumps({"ok": True, "result": {"message_id": 1}}).encode("utf-8")
            )
            result = tp.api(
                "sendMessage",
                {"chat_id": "@test_channel", "text": "Привет"},
                None,
                TOKEN,
            )
        self.assertEqual(result, {"message_id": 1})
        request = urlopen.call_args.args[0]
        self.assertIn(f"/bot{TOKEN}/sendMessage", request.full_url)
        self.assertEqual(request.get_header("Content-type"), "application/json; charset=utf-8")
        self.assertEqual(json.loads(request.data.decode("utf-8")), {"chat_id": "@test_channel", "text": "Привет"})

    def test_api_multipart_request_shape(self):
        with patch("urllib.request.urlopen") as urlopen:
            urlopen.return_value = self._response(
                json.dumps({"ok": True, "result": {"message_id": 2}}).encode("utf-8")
            )
            result = tp.api(
                "sendPhoto",
                {"chat_id": 123, "caption": "Привет", "disable_notification": True},
                [("photo", self.image, "image/png")],
                TOKEN,
            )
        self.assertEqual(result, {"message_id": 2})
        request = urlopen.call_args.args[0]
        content_type = request.get_header("Content-type")
        self.assertTrue(content_type.startswith("multipart/form-data; boundary="))
        body = request.data
        self.assertIn(b'name="chat_id"', body)
        self.assertIn(b"123", body)
        self.assertIn('name="caption"\r\n\r\nПривет'.encode("utf-8"), body)
        self.assertIn(b'name="disable_notification"\r\n\r\ntrue', body)
        self.assertIn(b'name="photo"; filename="cover.png"', body)
        self.assertIn(b"Content-Type: image/png", body)
        self.assertIn(png_bytes(), body)

    def test_api_rejected_error_redacts_token(self):
        body = json.dumps(
            {
                "ok": False,
                "error_code": 400,
                "description": f"Bad Request: chat not found; token={TOKEN}",
            }
        ).encode("utf-8")
        error = urllib.error.HTTPError(
            f"https://api.telegram.org/bot{TOKEN}/sendMessage", 400, "Bad Request", {}, io.BytesIO(body)
        )
        with patch("urllib.request.urlopen", side_effect=error):
            with self.assertRaises(tp.TelegramRejected) as ctx:
                tp.api("sendMessage", {"chat_id": "@x", "text": "hi"}, None, TOKEN)
        message = str(ctx.exception)
        self.assertIn("Telegram API 400", message)
        self.assertNotIn(TOKEN, message)
        self.assertIn("<redacted>", message)

    def test_api_5xx_and_network_and_malformed_are_ambiguous(self):
        http_error = urllib.error.HTTPError(
            "https://api.telegram.org/bot" + TOKEN + "/sendMessage",
            502,
            "Bad Gateway",
            {},
            io.BytesIO(b"not json"),
        )
        with patch("urllib.request.urlopen", side_effect=http_error):
            with self.assertRaises(tp.TelegramAmbiguous) as ctx:
                tp.api("sendMessage", {"chat_id": "@x", "text": "hi"}, None, TOKEN)
        self.assertNotIn(TOKEN, str(ctx.exception))

        with patch("urllib.request.urlopen", side_effect=urllib.error.URLError("offline")):
            with self.assertRaises(tp.TelegramAmbiguous) as ctx:
                tp.api("sendMessage", {"chat_id": "@x", "text": "hi"}, None, TOKEN)
        self.assertNotIn(TOKEN, str(ctx.exception))

        cases = [
            b"not json",
            b"[]",
            json.dumps({"ok": False, "error_code": 500, "description": "server"}).encode("utf-8"),
            json.dumps({"ok": True}).encode("utf-8"),
        ]
        for payload in cases:
            with self.subTest(payload=payload[:30]):
                with patch("urllib.request.urlopen", return_value=self._response(payload)):
                    with self.assertRaises(tp.TelegramAmbiguous):
                        tp.api("sendMessage", {"chat_id": "@x", "text": "hi"}, None, TOKEN)

    def test_api_ok_false_client_error_is_rejected(self):
        payload = json.dumps(
            {"ok": False, "error_code": 429, "description": "Too Many Requests: retry after 5"}
        ).encode("utf-8")
        with patch("urllib.request.urlopen", return_value=self._response(payload)):
            with self.assertRaises(tp.TelegramRejected) as ctx:
                tp.api("sendMessage", {"chat_id": "@x", "text": "hi"}, None, TOKEN)
        self.assertIn("Telegram API 429", str(ctx.exception))

    def test_api_disallows_unknown_method_without_network(self):
        with patch("urllib.request.urlopen") as urlopen:
            with self.assertRaises(tp.TelegramRejected):
                tp.api("deleteWebhook", {}, None, TOKEN)
        urlopen.assert_not_called()

    def test_sanitize_removes_generic_tokens(self):
        text = f"failed for bot {TOKEN} and 987654:ABCDEFGHIJKLMNOPQRSTUVWXYZabcdef"
        cleaned = tp._sanitize(text, TOKEN)
        self.assertNotIn(TOKEN, cleaned)
        self.assertNotIn("987654:ABCDEFGHIJKLMNOPQRSTUVWXYZabcdef", cleaned)


if __name__ == "__main__":
    unittest.main()
