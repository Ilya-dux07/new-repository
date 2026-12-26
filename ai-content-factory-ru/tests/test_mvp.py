import unittest
from factory.niches import rank_niches
from factory.generator import make_brief
from factory.config import paid_actions_allowed
from factory.router import ProviderRouter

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

if __name__ == "__main__":
    unittest.main()
