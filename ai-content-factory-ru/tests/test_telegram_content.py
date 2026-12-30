import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from factory import telegram_content as tc

VALID_TEXT = "Практический разбор для Telegram канала\n" * 8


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


class TelegramContentGateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def card(self, **overrides):
        card = {
            "id": "tg-1",
            "status": "draft_test_only",
            "publication_mode": "test_only",
            "approved_by_owner": False,
            "format": "telegram_post",
            "rubric": "Практическое применение ИИ",
            "audience": "Предприниматели и специалисты",
            "problem": "Нужно быстрее готовить рабочие материалы",
            "goal": "Показать практический прием",
            "key_idea": "Сначала задача и критерий результата, потом инструмент",
            "benefit": "Меньше ручной рутины",
            "cta": "Сохраните чек-лист",
            "sources": ["https://docs.example.com/source"],
            "cover_required": False,
            "title": "Практика работы с ИИ",
            "text": VALID_TEXT,
        }
        card.update(overrides)
        return card

    def poll_card(self, **overrides):
        poll = {
            "question": "Что проверяете перед публикацией",
            "options": ["Факты", "Дубли", "Источники"],
            "type": "regular",
            "open_period": 86400,
        }
        kwargs = {
            "format": "telegram_poll",
            "text": "Короткое описание опроса для проверки аудитории\n" * 8,
            "poll": poll,
        }
        kwargs.update(overrides)
        return self.card(**kwargs)

    def assert_blocked(self, card, fragment):
        result = tc.evaluate_telegram_material(card, root=self.root)
        self.assertEqual(result["status"], "blocked", result)
        self.assertFalse(result["publication_allowed"])
        joined = "\n".join(result["reasons"])
        self.assertIn(fragment, joined, result["reasons"])
        return result

    def test_valid_post_and_poll_cards_pass_gate_without_publish_permission(self):
        result = tc.evaluate_telegram_material(self.card(), root=self.root)
        self.assertEqual(result["status"], "ready_for_owner_review", result["reasons"])
        self.assertTrue(result["eligible"])
        self.assertFalse(result["publication_allowed"])

        poll_result = tc.evaluate_telegram_material(self.poll_card(), root=self.root)
        self.assertEqual(poll_result["status"], "ready_for_owner_review", poll_result["reasons"])

    def test_file_path_input_uses_stem_as_id(self):
        path = self.root / "tg-file-card.json"
        path.write_text(json.dumps(self.card(), ensure_ascii=False), encoding="utf-8")
        result = tc.evaluate_telegram_material(path)
        self.assertEqual(result["id"], "tg-file-card")
        self.assertEqual(result["status"], "ready_for_owner_review", result["reasons"])

    def test_required_card_fields_rubric_and_sources(self):
        self.assert_blocked(self.card(goal=""), "не заполнено поле goal")
        self.assert_blocked(self.card(rubric="Неизвестная"), "Неизвестная рубрика")
        self.assert_blocked(self.card(sources=[]), "HTTPS-источников")
        self.assert_blocked(self.card(sources=["http://example.com/a"]), "HTTPS-источников")
        self.assert_blocked(self.card(sources=[123]), "HTTPS-источников")
        self.assert_blocked(self.card(cover_required=None), "обложка/карусель")
        empty = self.card()
        empty.pop("cover_required")
        self.assert_blocked(empty, "обложка/карусель")

    def test_formats_video_and_cover_rules(self):
        self.assert_blocked(self.card(format="vk_post"), "Недопустимый формат")
        self.assert_blocked(self.card(format="short_video"), "видео")
        self.assert_blocked(self.card(video_allowed=True), "Видео запрещено")
        self.assert_blocked(self.card(carousel_slides=4), "не может быть больше 3")
        self.assert_blocked(
            self.card(carousel_slides=2, cover_required=False), "обложка обязательна"
        )
        self.assert_blocked(self.card(format="telegram_poll", cover_required=True), "не поддерживает изображения")
        self.assert_blocked(self.card(title="x" * 121), "длиннее 120")
        self.assert_blocked(self.card(title="Шок! Секрет, который скрывают"), "кликбейт")
        self.assert_blocked(self.card(parse_mode="Markdown"), "parse_mode")
        self.assertTrue(
            tc.validate_telegram_card(self.card(parse_mode="HTML"), root=self.root) == []
        )

    def test_text_limits_humanizer_and_forbidden_topics(self):
        self.assert_blocked(self.card(text="Коротко"), "короче 300")
        self.assert_blocked(self.card(text="а" * 2201), "длиннее 2200")
        self.assert_blocked(self.card(text=VALID_TEXT + " — тире"), "длинное тире")
        self.assert_blocked(self.card(text=VALID_TEXT + " ёлка"), "буква ё/Ё")
        self.assert_blocked(self.card(text=VALID_TEXT + "точка.\n"), "точка в конце строки")
        self.assert_blocked(self.card(text=VALID_TEXT + "**жирный**"), "markdown")
        self.assert_blocked(self.card(text=VALID_TEXT + "политическая агитация"), "запрещённая тематика")
        self.assert_blocked(self.card(text=VALID_TEXT + "видео и клипы"), "видео/клипам")
        self.assert_blocked(self.card(text=""), "Пустой текст")

    def test_images_and_caption_limits(self):
        image = self.root / "media" / "cover.png"
        image.parent.mkdir(parents=True)
        image.write_bytes(png_bytes())
        valid_image = self.card(images=["media/cover.png"], text="Подпись " + "а" * 1016)
        self.assertEqual(
            tc.validate_telegram_card(valid_image, root=self.root),
            [],
        )
        too_long_caption = self.card(images=["media/cover.png"], text="а" * 1025)
        self.assert_blocked(too_long_caption, "длиннее 1024")
        missing = self.card(images=["media/missing.png"])
        self.assert_blocked(missing, "media/missing.png")
        self.assert_blocked(missing, "does not exist")
        too_many = self.card(
            images=["media/cover.png"] * 4,
        )
        self.assert_blocked(too_many, "до 3 изображений")

    def test_poll_card_validation(self):
        self.assert_blocked(self.poll_card(text="Коротко"), "Описание опроса короче 300")
        self.assert_blocked(self.poll_card(text="а" * 1025), "длиннее 1024")
        self.assert_blocked(self.poll_card(poll={"options": ["A"]}), "Опрос:")
        bad_humanizer_poll = {
            "question": "Вопрос",
            "options": ["Вариант — с тире"],
            "type": "regular",
        }
        self.assert_blocked(self.poll_card(poll=bad_humanizer_poll), "длинное тире")
        video_poll = {
            "question": "Смотреть видео",
            "options": ["Да", "Нет"],
            "type": "regular",
        }
        self.assert_blocked(self.poll_card(poll=video_poll), "видео/клипам")

    def test_gate_rejects_preapproved_and_production_flags(self):
        self.assert_blocked(self.card(approved_by_owner=True), "approved_by_owner должен быть false")
        self.assert_blocked(self.card(status="approved"), "Недопустимый статус")
        self.assert_blocked(self.card(publication_mode="production"), "publication_mode production")
        nested = self.card(publication_card={"approved_by_owner": True})
        self.assert_blocked(nested, "approved_by_owner должен быть false")

    def test_nested_publication_card_is_merged(self):
        nested = self.card(publication_card={"rubric": "Новости и новые инструменты"})
        result = tc.evaluate_telegram_material(nested, root=self.root)
        self.assertEqual(result["status"], "ready_for_owner_review", result["reasons"])
        nested_bad = self.card(publication_card={"sources": []})
        self.assert_blocked(nested_bad, "HTTPS-источников")

    def test_plan_validation_and_duplicate_ids(self):
        plan = {
            "id": "plan-1",
            "status": "test_only",
            "test_only": True,
            "auto_publish": False,
            "publication_allowed": False,
            "items": [
                self.card(id="tg-post-1"),
                self.poll_card(id="tg-poll-1"),
            ],
        }
        result = tc.evaluate_telegram_plan(plan, root=self.root)
        self.assertTrue(result["eligible"], result["reasons"])
        self.assertFalse(result["publication_allowed"])
        self.assertEqual(len(result["items"]), 2)

        duplicate = dict(plan)
        duplicate["items"] = [self.card(id="same"), self.poll_card(id="same")]
        duplicate_result = tc.evaluate_telegram_plan(duplicate, root=self.root)
        self.assertFalse(duplicate_result["eligible"])
        self.assertIn("Дублирующийся id", "\n".join(duplicate_result["reasons"]))

        auto = dict(plan)
        auto["auto_publish"] = True
        auto_result = tc.evaluate_telegram_plan(auto, root=self.root)
        self.assertFalse(auto_result["eligible"])
        self.assertIn("Автопубликация тестового плана запрещена", "\n".join(auto_result["reasons"]))

        empty = dict(plan)
        empty["items"] = []
        self.assertFalse(tc.evaluate_telegram_plan(empty, root=self.root)["eligible"])

    def test_repository_telegram_test_plan_passes_gate(self):
        plan_path = tc.ROOT / "data" / "telegram-plans" / "2026-12-30_test.json"
        result = tc.evaluate_telegram_plan(plan_path)
        self.assertTrue(result["eligible"], result["reasons"])
        self.assertEqual(len(result["items"]), 3)
        self.assertEqual(
            {item["id"]: item["status"] for item in result["items"]},
            {
                "tg-post-2027-01-05-ai-letter": "ready_for_owner_review",
                "tg-poll-2027-01-06-prompt-parts": "ready_for_owner_review",
                "tg-post-2027-01-07-prompt-four-parts": "ready_for_owner_review",
            },
        )

    def test_cli_plan_json_blocked_and_invalid(self):
        plan = {
            "id": "plan-cli",
            "status": "test_only",
            "test_only": True,
            "auto_publish": False,
            "publication_allowed": False,
            "items": [self.card(id="tg-post-cli")],
        }
        plan_path = self.root / "plan.json"
        plan_path.write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")

        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = tc.main([str(plan_path), "--root", str(self.root), "--json"])
        self.assertEqual(code, 0)
        parsed = json.loads(out.getvalue())
        self.assertEqual(parsed[0]["kind"], "plan")
        self.assertTrue(parsed[0]["result"]["eligible"])

        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = tc.main([str(plan_path), "--root", str(self.root)])
        self.assertEqual(code, 0)
        self.assertIn("[OK]", out.getvalue())

        blocked = self.root / "blocked.json"
        blocked.write_text(
            json.dumps(self.card(id="tg-blocked", text="Коротко"), ensure_ascii=False),
            encoding="utf-8",
        )
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = tc.main([str(blocked), "--root", str(self.root)])
        self.assertEqual(code, 1)
        self.assertIn("[BLOCKED]", out.getvalue())

        bad = self.root / "bad.json"
        bad.write_text("{broken", encoding="utf-8")
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            code = tc.main([str(bad), "--root", str(self.root)])
        self.assertEqual(code, 2)
        self.assertIn("CONTENT_GATE_ERROR", err.getvalue())


if __name__ == "__main__":
    unittest.main()
