import json
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from factory.niches import rank_niches
from factory.generator import make_brief, build_batch
from factory.config import paid_actions_allowed
from factory.router import ProviderRouter
from factory.visuals import generate_covers, render_cover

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
        self.assertTrue(all(d["research_status"] == "needs_sources" for d in drafts))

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

    def test_all_twelve_editorial_packs_have_three_formats_and_source_notes(self):
        pack_dir = ROOT / "docs" / "editorial-packs"
        names = [
            "a01-location-permissions.md", "a02-notification-hygiene.md",
            "a03-fake-login-pages.md", "a04-phone-storage.md",
            "b01-window-seals.md", "b02-unplug-appliances.md",
            "b03-washing-modes.md", "b04-household-dust.md",
            "c01-compare-smartphones.md", "c02-power-bank.md",
            "c03-free-trial.md", "c04-online-seller.md",
        ]
        for name in names:
            path = pack_dir / name
            self.assertTrue(path.exists(), f"Missing editorial pack: {name}")
            content = path.read_text(encoding="utf-8")
            for required in ["Исследовательский бриф", "Источники", "Реестр утверждений",
                             "Статья", "Короткий пост", "Сценарий видео", "Quality gate",
                             "не означает одобрение"]:
                self.assertIn(required.lower(), content.lower())
            self.assertIn("https://", content)
            self.assertIn("ready_for_editor_review", content)
            self.assertNotIn("published", content.split("Финальный статус:")[0].lower())
            claim_rows = [line for line in content.splitlines()
                          if line.startswith("|") and not line.startswith("|---")]
            self.assertGreaterEqual(len(claim_rows), 4, f"Insufficient claim register: {name}")
            self.assertTrue(any("Подтверждено" in row for row in claim_rows),
                            f"No explicitly supported claim in: {name}")
            self.assertTrue(any("Отклонено" in row or "Не подтверждено" in row
                                for row in claim_rows),
                            f"No rejected/unverified claim boundary in: {name}")
            self.assertIn("Рынок: РФ", content, f"Missing RF market scope: {name}")
            self.assertNotIn("требуется проверка / зависит от модели и контекста", content.lower())
            if name == "c04-online-seller.md":
                self.assertIn("594815", content)
                self.assertIn("номер заказа", content.lower())
            if name == "b02-unplug-appliances.md":
                self.assertIn("87.mchs.gov.ru", content)
                self.assertIn("42.mchs.gov.ru", content)
                self.assertIn("отдельной розетке", content.lower())
                self.assertIn("не существует универсального списка", content.lower())
        index = (pack_dir / "README.md").read_text(encoding="utf-8")
        self.assertEqual(index.count(".md)"), 12)

    def test_week_two_channel_pack_is_complete_and_unpublished(self):
        path = ROOT / "docs" / "channel-launch" / "week-2-production-pack.md"
        self.assertTrue(path.exists(), "Missing week 2 production pack")
        content = path.read_text(encoding="utf-8")
        for required in [
            "Dzen article 1", "Dzen article 2", "Dzen article 3",
            "VK community posts", "VK horizontal video script 1",
            "VK horizontal video script 2", "VK vertical clips",
            "claim register", "Bank of Russia", "Google Android Help",
            "ready_for_editor_review", "owner approval"
        ]:
            self.assertIn(required.lower(), content.lower())
        self.assertIn("https://", content)
        self.assertIn("Budget: 0 RUB", content)
        self.assertIn("no auto-publishing", content.lower())
        self.assertNotIn("status: published", content.lower())
        assets = [
            "notifications-flow.svg", "cache-vs-storage.svg",
            "phishing-checklist.svg"
        ]
        asset_dir = ROOT / "docs" / "channel-launch" / "assets"
        for name in assets:
            asset = asset_dir / name
            self.assertTrue(asset.exists(), f"Missing original visual asset: {name}")
            svg = asset.read_text(encoding="utf-8")
            self.assertIn("<svg", svg)
            self.assertIn("<title", svg)

    def test_editorial_quality_gate_has_fact_check_and_human_release(self):
        path = ROOT / "docs" / "operations" / "editorial-quality-gate.md"
        content = path.read_text(encoding="utf-8")
        for required in ["claims register", "первич", "ready_for_editor_review", "approved", "published", "85/100"]:
            self.assertIn(required.lower(), content.lower())
        self.assertIn("[ ]", content)
        self.assertIn("владельцем", content.lower())

    def test_focused_brand_covers_are_valid_original_svg(self):
        asset_dir = ROOT / "docs" / "channel-launch" / "assets"
        names = [
            "cover-notifications.svg", "cover-phone-storage.svg",
            "cover-battery-drain.svg", "cover-phishing-link.svg",
            "cover-app-permissions.svg"
        ]
        for name in names:
            path = asset_dir / name
            self.assertTrue(path.exists(), f"Missing focused brand cover: {name}")
            root = ET.parse(path).getroot()
            self.assertEqual(root.tag, "{http://www.w3.org/2000/svg}svg")
            self.assertIn("viewBox", root.attrib)
            self.assertIn(root.attrib["viewBox"], ["0 0 1200 675", "0 0 512 512", "0 0 1590 400"])
            self.assertTrue(root.find("{http://www.w3.org/2000/svg}title") is not None)
        brand_dir = ROOT / "docs" / "brand"
        for name, expected_viewbox in [
            ("channel-avatar.svg", "0 0 512 512"),
            ("vk-community-cover.svg", "0 0 1590 400"),
        ]:
            path = brand_dir / name
            self.assertTrue(path.exists(), f"Missing brand asset: {name}")
            root = ET.parse(path).getroot()
            self.assertEqual(root.attrib.get("viewBox"), expected_viewbox)
            self.assertTrue(root.find("{http://www.w3.org/2000/svg}title") is not None)

    def test_focused_launch_pack_and_strategy_are_linked(self):
        launch = (ROOT / "docs" / "channel-launch" / "focused-launch-pack.md").read_text(encoding="utf-8")
        for required in ["Dzen profile description", "VK community description", "First release sequence",
                         "cover-notifications.svg", "cover-phone-storage.svg", "owner approves"]:
            self.assertIn(required.lower(), launch.lower())
        for path in [
            ROOT / "docs" / "strategy" / "market-research-and-niche-decision-2026-12.md",
            ROOT / "docs" / "strategy" / "production-and-growth-system.md",
            ROOT / "docs" / "strategy" / "monetization-and-publishing-architecture-2026-12.md",
            ROOT / "docs" / "brand" / "visual-system.md",
        ]:
            self.assertTrue(path.exists(), f"Missing strategic artifact: {path}")
            self.assertGreater(path.stat().st_size, 1000)

    def test_generated_visuals_are_valid_and_escape_untrusted_text(self):
        with tempfile.TemporaryDirectory() as tmp:
            drafts = [
                {"id": "safe-01", "title": "Проверка <ссылки> & пароля", "cluster_id": "B"},
                {"id": "safe-02", "title": "USB-C и выбор зарядки", "cluster_id": "C"},
            ]
            assets = generate_covers(drafts, Path(tmp))
            self.assertEqual(len(assets), 2)
            for asset_id in assets:
                path = Path(tmp) / f"{asset_id}.svg"
                root = ET.parse(path).getroot()
                self.assertEqual(root.tag, "{http://www.w3.org/2000/svg}svg")
                self.assertTrue(root.find("{http://www.w3.org/2000/svg}title") is not None)
            self.assertIn("&lt;ссылки&gt;", (Path(tmp) / "safe-01.svg").read_text(encoding="utf-8"))

    def test_current_experiment_queue_matches_selected_niche(self):
        queue = json.loads((ROOT / "data" / "experiment_queue.json").read_text(encoding="utf-8"))
        self.assertEqual(queue["experiment"], "30-day digital-everyday-life validation")
        self.assertEqual([c["id"] for c in queue["clusters"]], ["A", "B", "C"])
        self.assertTrue(all(len(c["topics"]) == 4 for c in queue["clusters"]))
        self.assertIn("Android", queue["clusters"][0]["name"])
        self.assertIn("безопас", queue["clusters"][1]["name"].lower())
        self.assertIn("электроник", queue["clusters"][2]["name"].lower())
        self.assertEqual(len(queue["clusters"][0]["topic_status"]), 4)
        self.assertIn("needs_sources", queue["clusters"][1]["topic_status"])
        self.assertFalse(queue["rules"]["auto_publish"])


    def test_automated_quality_gate_passes_complete_editorial_fixture(self):
        from factory.quality_gate import evaluate_pack
        fixture = """# Тестовый материал
- Статус: `ready_for_editor_review`
**Финальный статус:** `ready_for_editor_review`

## Источники
- https://support.google.com/android/answer/6179507
- https://developer.android.com/

## Реестр утверждений
| Утверждение | Статус | Доказательство |
|---|---|---|
| Android поддерживает управление разрешениями приложений | Подтверждено | Официальная справка |
| Разрешения можно менять в настройках системы | Подтверждено | Официальная документация |
| Все меню одинаковы на всех устройствах | Отклонено | Зависит от производителя |

## Статья
""" + ("Это тестовый абзац с полезным объяснением и ограничениями. " * 8) + """

## Quality gate
- [x] Проверены факты.
- [x] Проверены ограничения.
- [x] Проверены права на материалы.
- [x] Не означает одобрение до проверки gate.
"""
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "fixture.md"
            path.write_text(fixture, encoding="utf-8")
            result = evaluate_pack(path)
        self.assertTrue(result["eligible"], result["reasons"])
        self.assertEqual(result["status"], "approved")

    def test_automated_quality_gate_fails_closed_on_incomplete_editorial_packs(self):
        from factory.quality_gate import evaluate_all
        result = evaluate_all()
        self.assertEqual(result["total"], 12)
        self.assertEqual(result["eligible_count"], 0)
        self.assertEqual(result["blocked_count"], 12)
        self.assertTrue(all(item["reasons"] for item in result["items"]))

    def test_dzen_staging_bundle_excludes_unapproved_editorial_packs(self):
        from factory.dzen_feed import build
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "dzen"
            result = build(output)
            self.assertEqual(result["approved_article_count"], 0)
            self.assertTrue(result["public_deploy_enabled"])
            self.assertFalse(result["dzen_import_enabled"])
            self.assertTrue(result["base_url_configured"])
            root = ET.parse(output / "rss.xml").getroot()
            self.assertEqual(root.find("channel").findall("item"), [])

    def test_dzen_rss_items_include_generated_png_covers(self):
        from factory.dzen_feed import build
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "dzen"
            result = build(output, articles=[{
                "id": "sample-article",
                "title": "Проверка обложки",
                "article_html": "<p>Проверенный текст.</p>",
            }])
            self.assertEqual(result["approved_article_count"], 1)
            self.assertEqual(result["covers_generated"], 1)
            root = ET.parse(output / "rss.xml").getroot()
            item = root.find("channel").find("item")
            enclosure = item.find("enclosure")
            self.assertIsNotNone(enclosure)
            self.assertEqual(enclosure.attrib["type"], "image/png")
            self.assertGreater(int(enclosure.attrib["length"]), 1000)
            self.assertTrue((output / "assets" / "sample-article.png").exists())
            page = (output / "sample-article" / "index.html").read_text(encoding="utf-8")
            self.assertIn("assets/sample-article.png", page)



if __name__ == "__main__":
    unittest.main()
