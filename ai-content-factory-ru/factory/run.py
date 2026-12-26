from datetime import datetime, timezone
from pathlib import Path
import json

from .niches import rank_niches
from .generator import build_batch
from .router import ProviderRouter
from .config import CONFIG

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT.parent / "docs" / "data" / "latest.json"

def run():
    ranked = rank_niches()
    winner = ranked[0]
    result = {
        "project": "AI Content Factory RU",
        "version": "0.1.0",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "mode": "zero_budget_template_mvp",
        "notice": "Нишевые оценки — гипотезы, не результаты живого исследования. Тексты — шаблонные черновики, не готовый к публикации ИИ-контент.",
        "budget": {"max_paid_spend_rub": CONFIG.max_paid_spend_rub, "paid_api_calls_enabled": False},
        "selected_niche": winner.to_dict(),
        "niche_ranking": [item.to_dict() for item in ranked],
        "provider_router": ProviderRouter().status(),
        "drafts": build_batch(winner.name),
        "metrics": {"draft_count": 3, "published_count": 0, "revenue_rub": 0},
    }
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Created 3 drafts for: {winner.name}")
    return result

if __name__ == "__main__":
    run()
