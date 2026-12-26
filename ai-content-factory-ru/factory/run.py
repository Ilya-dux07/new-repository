from datetime import datetime, timezone
from pathlib import Path
import json

from .niches import rank_niches
from .generator import build_batch, load_experiment_queue
from .router import ProviderRouter
from .config import CONFIG

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT.parent / "docs" / "data" / "latest.json"
QUEUE_PATH = ROOT / "data" / "experiment_queue.json"

def run():
    ranked = rank_niches()
    winner = ranked[0]
    clusters = load_experiment_queue(QUEUE_PATH)
    drafts = build_batch(winner.name, QUEUE_PATH)
    result = {
        "project": "AI Content Factory RU",
        "version": "0.2.0",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "mode": "zero_budget_structured_editorial_mvp",
        "notice": "Это редакционные черновики по очереди эксперимента, а не автоматически проверенные публикации. Оценки ниш — гипотезы. Каждый материал требует проверки фактов и одобрения владельца.",
        "budget": {"max_paid_spend_rub": CONFIG.max_paid_spend_rub, "paid_api_calls_enabled": False},
        "selected_niche": winner.to_dict(),
        "niche_ranking": [item.to_dict() for item in ranked],
        "experiment": {
            "name": "14-day zero-budget niche validation",
            "cluster_count": len(clusters),
            "drafts_per_cluster": {c.get("id"): len(c.get("topics", [])) for c in clusters},
            "total_queue_topics": sum(len(c.get("topics", [])) for c in clusters),
            "published_count": 0,
            "status": "drafts_ready_for_human_review"
        },
        "provider_router": ProviderRouter().status(),
        "drafts": drafts,
        "metrics": {
            "draft_count": len(drafts), "published_count": 0,
            "revenue_rub": 0, "analytics_available": False
        },
    }
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Created {len(drafts)} structured drafts across {len(clusters)} experiment clusters.")
    return result

if __name__ == "__main__":
    run()
