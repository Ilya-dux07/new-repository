from datetime import datetime, timezone
from pathlib import Path
import json

from .niches import rank_niches
from .generator import build_batch, load_experiment_queue
from .router import ProviderRouter
from .visuals import generate_covers
from .config import CONFIG

ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = ROOT.parent
OUTPUT = REPO_ROOT / "docs" / "data" / "latest.json"
QUEUE_PATH = ROOT / "data" / "experiment_queue.json"
COVER_OUTPUT = REPO_ROOT / "docs" / "assets" / "generated-covers"

def run():
    ranked = rank_niches()
    winner = ranked[0]
    clusters = load_experiment_queue(QUEUE_PATH)
    drafts = build_batch(winner.name, QUEUE_PATH)
    visual_assets = generate_covers(drafts, COVER_OUTPUT)
    for draft in drafts:
        draft["visual_asset"] = visual_assets.get(draft["id"])
    result = {
        "project": "AI Content Factory RU",
        "version": "0.3.0",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "mode": "zero_budget_structured_editorial_mvp",
        "notice": "Это структурированные редакционные черновики по очереди эксперимента, а не готовые фактчекинговые публикации. Ранжирование ниш — гипотезы, не измерение спроса. Каждый материал требует источников, редакторской проверки и одобрения владельца.",
        "budget": {"max_paid_spend_rub": CONFIG.max_paid_spend_rub, "paid_api_calls_enabled": False},
        "selected_niche": winner.to_dict(),
        "niche_ranking": [item.to_dict() for item in ranked],
        "experiment": {
            "name": "30-day digital-everyday-life validation",
            "cluster_count": len(clusters),
            "drafts_per_cluster": {c.get("id"): len(c.get("topics", [])) for c in clusters},
            "total_queue_topics": sum(len(c.get("topics", [])) for c in clusters),
            "published_count": 0,
            "status": "drafts_ready_for_human_review"
        },
        "visuals": {
            "generated_count": len(visual_assets),
            "mode": "original_programmatic_svg",
            "rights_note": "Original vector covers; no third-party images, logos or music."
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
    print(f"Created {len(drafts)} structured drafts and {len(visual_assets)} original SVG covers across {len(clusters)} clusters.")
    return result

if __name__ == "__main__":
    run()
