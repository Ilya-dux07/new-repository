import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from factory import vk_publisher


class VKPublisherSafetyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.queue = root / "vk-queue.json"
        self.state = root / "vk-state.json"
        self.old_queue = vk_publisher.QUEUE
        self.old_state = vk_publisher.STATE
        vk_publisher.QUEUE = self.queue
        vk_publisher.STATE = self.state

    def tearDown(self):
        vk_publisher.QUEUE = self.old_queue
        vk_publisher.STATE = self.old_state
        self.tmp.cleanup()

    def item(self, **overrides):
        item = {
            "id": "sample-1",
            "status": "approved",
            "approved_by_owner": True,
            "quality_gate_passed": True,
            "scheduled_at": "2020-01-01T09:17:00+03:00",
            "text": "Useful post",
            "sources": ["https://docs.example.com/source"],
        }
        item.update(overrides)
        return item

    def test_empty_queue_is_noop_without_credentials_or_api_calls(self):
        self.queue.write_text(json.dumps({"items": []}), encoding="utf-8")
        with patch.dict(os.environ, {}, clear=True), patch.object(vk_publisher, "api") as api:
            self.assertEqual(vk_publisher.publish(), 0)
            api.assert_not_called()

    def test_missing_group_token_blocks_nonempty_queue_before_api_calls(self):
        self.queue.write_text(json.dumps({"items": [self.item()]}), encoding="utf-8")
        with patch.dict(os.environ, {"VK_GROUP_ID": "123"}, clear=True), patch.object(vk_publisher, "api") as api:
            self.assertEqual(vk_publisher.publish(), 2)
            api.assert_not_called()

    def test_unapproved_item_never_reaches_vk_api(self):
        self.queue.write_text(json.dumps({"items": [self.item(approved_by_owner=False)]}), encoding="utf-8")
        env = {"VK_GROUP_TOKEN": "placeholder", "VK_GROUP_ID": "123"}
        with patch.dict(os.environ, env, clear=True), patch.object(vk_publisher, "api") as api:
            self.assertEqual(vk_publisher.publish(), 0)
            api.assert_not_called()

    def test_quality_gate_failure_never_reaches_vk_api(self):
        self.queue.write_text(json.dumps({"items": [self.item(quality_gate_passed=False)]}), encoding="utf-8")
        env = {"VK_GROUP_TOKEN": "placeholder", "VK_GROUP_ID": "123"}
        with patch.dict(os.environ, env, clear=True), patch.object(vk_publisher, "api") as api:
            self.assertEqual(vk_publisher.publish(), 0)
            api.assert_not_called()

    def test_future_item_is_not_published(self):
        future = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
        self.queue.write_text(json.dumps({"items": [self.item(scheduled_at=future)]}), encoding="utf-8")
        env = {"VK_GROUP_TOKEN": "placeholder", "VK_GROUP_ID": "123"}
        with patch.dict(os.environ, env, clear=True), patch.object(vk_publisher, "api") as api:
            self.assertEqual(vk_publisher.publish(), 0)
            api.assert_not_called()

    def test_due_text_post_publishes_without_user_token_or_cover(self):
        self.queue.write_text(json.dumps({"items": [self.item()]}), encoding="utf-8")
        env = {"VK_GROUP_TOKEN": "placeholder", "VK_GROUP_ID": "123"}
        def fake_api(method, params, token):
            self.assertEqual(method, "wall.post")
            self.assertEqual(params["owner_id"], -123)
            self.assertNotIn("attachments", params)
            return {"post_id": 456}
        with patch.dict(os.environ, env, clear=True), patch.object(vk_publisher, "api", side_effect=fake_api):
            self.assertEqual(vk_publisher.publish(), 0)
        state = json.loads(self.state.read_text(encoding="utf-8"))
        self.assertIn("sample-1", state["published"])
        self.assertEqual(state["published"]["sample-1"]["url"], "https://vk.ru/wall-123_456")

    def test_cover_requires_user_token_and_blocks_without_creating_post(self):
        item = self.item(cover="covers/test.png")
        self.queue.write_text(json.dumps({"items": [item]}), encoding="utf-8")
        env = {"VK_GROUP_TOKEN": "placeholder", "VK_GROUP_ID": "123"}
        with patch.dict(os.environ, env, clear=True), patch.object(vk_publisher, "api") as api:
            self.assertEqual(vk_publisher.publish(), 0)
            api.assert_not_called()

    def write_queue(self, *items):
        self.queue.write_text(json.dumps({"items": list(items)}, ensure_ascii=False), encoding="utf-8")

    def env(self):
        return {"VK_GROUP_TOKEN": "placeholder", "VK_GROUP_ID": "123"}

    def test_duplicate_in_state_is_skipped_without_api_calls(self):
        self.write_queue(self.item())
        self.state.write_text(
            json.dumps({"published": {"sample-1": {"post_id": 1, "url": "https://vk.ru/wall-123_1"}}}),
            encoding="utf-8",
        )
        before = self.state.read_text(encoding="utf-8")
        with patch.dict(os.environ, self.env(), clear=True), patch.object(vk_publisher, "api") as api:
            self.assertEqual(vk_publisher.publish(), 0)
            api.assert_not_called()
        self.assertEqual(self.state.read_text(encoding="utf-8"), before)

    def test_quarantined_publication_is_not_retried(self):
        self.write_queue(self.item())
        quarantine = {
            "published": {
                "sample-1": {
                    "post_id": None,
                    "url": None,
                    "submission_status": "wall.post accepted but read-back verification failed; do not retry automatically",
                    "published_at_unix": 1,
                    "scheduled_at": "2020-01-01T09:17:00+03:00",
                    "attachment": None,
                }
            }
        }
        self.state.write_text(json.dumps(quarantine), encoding="utf-8")
        with patch.dict(os.environ, self.env(), clear=True), patch.object(vk_publisher, "api") as api:
            self.assertEqual(vk_publisher.publish(), 0)
            api.assert_not_called()

    def test_only_due_approved_item_is_sent_with_expected_wall_post_payload(self):
        future = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
        self.write_queue(
            self.item(id="future-1", scheduled_at=future),
            self.item(id="unapproved-1", approved_by_owner=False),
            self.item(id="due-1"),
        )
        calls = []

        def fake_api(method, params, token):
            calls.append((method, dict(params), token))
            return {"post_id": 77}

        with patch.dict(os.environ, self.env(), clear=True), patch.object(
            vk_publisher, "api", side_effect=fake_api
        ):
            self.assertEqual(vk_publisher.publish(), 0)

        self.assertEqual(len(calls), 1)
        method, params, _ = calls[0]
        self.assertEqual(method, "wall.post")
        self.assertEqual(
            params,
            {"owner_id": -123, "from_group": 1, "message": "Useful post"},
        )
        state = json.loads(self.state.read_text(encoding="utf-8"))
        self.assertEqual(list(state["published"]), ["due-1"])

    def test_missing_or_non_https_sources_block_item(self):
        bad_sources = [[], ["http://example.com/source"], ["https://example.com/source", 123]]
        for index, sources in enumerate(bad_sources):
            with self.subTest(sources=sources):
                self.write_queue(self.item(id=f"bad-source-{index}", sources=sources))
                with patch.dict(os.environ, self.env(), clear=True), patch.object(
                    vk_publisher, "api"
                ) as api:
                    self.assertEqual(vk_publisher.publish(), 0)
                    api.assert_not_called()
                self.assertFalse(self.state.exists())

    def test_invalid_or_naive_schedule_blocks_item(self):
        bad_values = ["", "not-a-date", "2020-01-01T09:17:00"]
        for index, value in enumerate(bad_values):
            with self.subTest(scheduled_at=value):
                self.write_queue(self.item(id=f"bad-schedule-{index}", scheduled_at=value))
                with patch.dict(os.environ, self.env(), clear=True), patch.object(
                    vk_publisher, "api"
                ) as api:
                    self.assertEqual(vk_publisher.publish(), 0)
                    api.assert_not_called()
                self.assertFalse(self.state.exists())

    def test_successful_publication_records_acknowledgement_fields(self):
        self.write_queue(self.item(id="ack-1", scheduled_at="2020-01-01T09:17:00+03:00"))
        with patch.dict(os.environ, self.env(), clear=True), patch.object(
            vk_publisher, "api", return_value={"post_id": 456}
        ):
            self.assertEqual(vk_publisher.publish(), 0)
        state = json.loads(self.state.read_text(encoding="utf-8"))
        record = state["published"]["ack-1"]
        self.assertEqual(record["post_id"], 456)
        self.assertEqual(record["url"], "https://vk.ru/wall-123_456")
        self.assertEqual(record["verification"], "wall.post_acknowledged")
        self.assertEqual(record["scheduled_at"], "2020-01-01T09:17:00+03:00")
        self.assertIsNone(record["attachment"])
        self.assertIsInstance(record["published_at_unix"], int)

    def test_missing_post_id_raises_and_does_not_record_publication(self):
        self.write_queue(self.item())
        with patch.dict(os.environ, self.env(), clear=True), patch.object(
            vk_publisher, "api", return_value={}
        ):
            with self.assertRaises(vk_publisher.VKError):
                vk_publisher.publish()
        self.assertFalse(self.state.exists())

    def test_state_is_saved_per_item_and_rerun_recovers_after_error(self):
        self.write_queue(
            self.item(id="item-a", text="First post"),
            self.item(id="item-b", text="Second post"),
        )

        def failing_api(method, params, token):
            if params["message"] == "First post":
                return {"post_id": 101}
            raise vk_publisher.VKError("wall.post: network/HTTP failure (TimeoutError)")

        with patch.dict(os.environ, self.env(), clear=True), patch.object(
            vk_publisher, "api", side_effect=failing_api
        ):
            with self.assertRaises(vk_publisher.VKError):
                vk_publisher.publish()

        state_after_error = json.loads(self.state.read_text(encoding="utf-8"))
        self.assertEqual(list(state_after_error["published"]), ["item-a"])
        self.assertEqual(state_after_error["published"]["item-a"]["post_id"], 101)

        calls = []

        def recovered_api(method, params, token):
            calls.append((method, params["message"]))
            return {"post_id": 102}

        with patch.dict(os.environ, self.env(), clear=True), patch.object(
            vk_publisher, "api", side_effect=recovered_api
        ):
            self.assertEqual(vk_publisher.publish(), 0)

        self.assertEqual(calls, [("wall.post", "Second post")])
        state_after_recovery = json.loads(self.state.read_text(encoding="utf-8"))
        self.assertEqual(list(state_after_recovery["published"]), ["item-a", "item-b"])
        self.assertEqual(state_after_recovery["published"]["item-a"]["post_id"], 101)
        self.assertEqual(state_after_recovery["published"]["item-b"]["post_id"], 102)


if __name__ == "__main__":
    unittest.main()
