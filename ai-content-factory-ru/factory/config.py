from dataclasses import dataclass
import os

@dataclass(frozen=True)
class Config:
    max_paid_spend_rub: float = float(os.getenv("MAX_PAID_SPEND_RUB", "0"))
    provider_mode: str = os.getenv("PROVIDER_MODE", "mock")

CONFIG = Config()

def paid_actions_allowed(estimated_cost_rub: float) -> bool:
    # Fail closed: zero budget means no paid provider calls.
    return estimated_cost_rub > 0 and CONFIG.max_paid_spend_rub > 0 and estimated_cost_rub <= CONFIG.max_paid_spend_rub
