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
            if method == "wall.post":
                self.assertEqual(params["owner_id"], -123)
                self.assertNotIn("attachments", params)
                return {"post_id": 456}
            if method == "wall.getById":
                return [{"id": 456}]
            self.fail(f"Unexpected VK method: {method}")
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


if __name__ == "__main__":
    unittest.main()
