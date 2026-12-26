import json
import os
import tempfile
import unittest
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

    def test_empty_queue_is_noop_without_credentials_or_api_calls(self):
        self.queue.write_text(json.dumps({"items": []}), encoding="utf-8")
        with patch.dict(os.environ, {}, clear=True), patch.object(vk_publisher, "api") as api:
            self.assertEqual(vk_publisher.publish(), 0)
            api.assert_not_called()

    def test_missing_credentials_blocks_nonempty_queue_before_api_calls(self):
        self.queue.write_text(json.dumps({"items": [{
            "id": "sample-1", "status": "approved", "approved_by_owner": True,
            "text": "test", "cover": "assets/cover.jpg"
        }]}), encoding="utf-8")
        with patch.dict(os.environ, {}, clear=True), patch.object(vk_publisher, "api") as api:
            self.assertEqual(vk_publisher.publish(), 2)
            api.assert_not_called()

    def test_unapproved_item_never_reaches_vk_api(self):
        self.queue.write_text(json.dumps({"items": [{
            "id": "sample-2", "status": "ready_for_editor_review",
            "approved_by_owner": False, "text": "test", "cover": "assets/cover.jpg"
        }]}), encoding="utf-8")
        env = {"VK_GROUP_TOKEN": "placeholder", "VK_USER_TOKEN": "placeholder", "VK_GROUP_ID": "123"}
        with patch.dict(os.environ, env, clear=True), patch.object(vk_publisher, "api") as api:
            self.assertEqual(vk_publisher.publish(), 0)
            api.assert_not_called()


if __name__ == "__main__":
    unittest.main()
