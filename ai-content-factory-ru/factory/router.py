from dataclasses import dataclass
from .config import CONFIG

@dataclass
class Provider:
    name: str
    tasks: tuple
    mode: str
    commercial_use_checked: bool
    enabled: bool = False

class ProviderRouter:
    """Safe-by-default: no external provider is enabled in MVP 0.1."""
    def __init__(self):
        self.providers = [
            Provider("local-template", ("text", "outline", "plan"), "mock", True, True),
            Provider("external-llm-placeholder", ("text",), "api", False, False),
        ]

    def choose(self, task_type):
        for provider in self.providers:
            if provider.enabled and task_type in provider.tasks:
                return provider
        return None

    def status(self):
        return {
            "mode": CONFIG.provider_mode,
            "max_paid_spend_rub": CONFIG.max_paid_spend_rub,
            "providers": [
                {"name": p.name, "tasks": list(p.tasks), "mode": p.mode,
                 "enabled": p.enabled, "commercial_use_checked": p.commercial_use_checked}
                for p in self.providers
            ],
        }
