import json
import tempfile
import unittest
from pathlib import Path
from factory.niches import rank_niches
from factory.generator import make_brief, build_batch
from factory.config import paid_actions_allowed
from factory.router import ProviderRouter

ROOT = Path(__file__).resolve().parents[1]

class MVPTests(unittest.TestCase):
    def test_niches_are_ranked(self):
        ranked = rank_niches()
        self.assertGreaterEqual(ranked[0].score(), ranked[-1].score())

    def test_draft_requires_approval(self):
        draft = make_brief("test niche", "test topic", "short_video")
        self.assertEqual(draft["status"], "draft")
        self.assertTrue(draft["human_approval_required"])

    def test_zero_budget_blocks_paid_actions(self):
        self.assertFalse(paid_actions_allowed(0.01))

    def test_unverified_external_provider_is_disabled(self):
        router = ProviderRouter()
        external = next(p for p in router.providers if p.name == "external-llm-placeholder")
        self.assertFalse(external.enabled)
        self.assertFalse(external.commercial_use_checked)

    def test_experiment_queue_generates_all_twelve_topics(self):
        queue = {
            "clusters": [
                {"id": "A", "name": "Digital", "topics": ["A1", "A2", "A3", "A4"]},
                {"id": "B", "name": "Home", "topics": ["B1", "B2", "B3", "B4"]},
                {"id": "C", "name": "Consumer", "topics": ["C1", "C2", "C3", "C4"]}
            ]
        }
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "queue.json"
            path.write_text(json.dumps(queue), encoding="utf-8")
            drafts = build_batch("test niche", path)
        self.assertEqual(len(drafts), 12)
        self.assertEqual({d["cluster_id"] for d in drafts}, {"A", "B", "C"})
        self.assertTrue(all(d["human_approval_required"] for d in drafts))
        self.assertTrue(all(d["metrics"]["impressions"] is None for d in drafts))

    def test_provider_neutral_prompt_pack_is_complete(self):
        names = [
            "00-editorial-system-prompt.md",
            "10-article-prompt.md",
            "20-social-post-prompt.md",
            "30-short-video-prompt.md",
            "40-research-brief-prompt.md",
            "50-fact-check-prompt.md",
            "60-repurpose-approved-content-prompt.md",
        ]
        prompt_files = [ROOT / "docs" / "prompts" / name for name in names]
        for path in prompt_files:
            self.assertTrue(path.exists(), f"Missing prompt: {path}")
            self.assertGreater(path.stat().st_size, 500)
        for path in prompt_files[1:]:
            self.assertIn("00-editorial-system-prompt.md", path.read_text(encoding="utf-8"))
        index = (ROOT / "docs" / "prompts" / "README.md").read_text(encoding="utf-8")
        for name in names:
            self.assertIn(name, index)
        repurpose = (ROOT / "docs" / "prompts" / "60-repurpose-approved-content-prompt.md").read_text(encoding="utf-8")
        self.assertIn("00-editorial-system-prompt.md", repurpose)

    def test_editorial_quality_gate_has_fact_check_and_human_release(self):
        path = ROOT / "docs" / "operations" / "editorial-quality-gate.md"
        content = path.read_text(encoding="utf-8")
        for required in ["claims register", "первич", "ready_for_editor_review", "approved", "published", "85/100"]:
            self.assertIn(required.lower(), content.lower())
        self.assertIn("[ ]", content)
        self.assertIn("владельцем", content.lower())

if __name__ == "__main__":
    unittest.main()
