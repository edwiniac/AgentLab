from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field

from core.agent import ModelTier

log = logging.getLogger(__name__)

# Preferred provider order: try left-to-right until one is available.
PROVIDER_PRIORITY = ["openai", "anthropic", "gemini", "groq"]

DEFAULT_TIER_MAP: dict[ModelTier, dict[str, str]] = {
    ModelTier.FAST: {
        "groq":      "llama-3.1-70b-versatile",
        "gemini":    "gemini-1.5-flash",
        "anthropic": "claude-haiku-4-5-20251001",
        "openai":    "gpt-4o-mini",
    },
    ModelTier.STANDARD: {
        "anthropic": "claude-sonnet-4-6",
        "openai":    "gpt-4o-mini",
        "gemini":    "gemini-1.5-pro",
        "groq":      "llama-3.1-70b-versatile",
    },
    ModelTier.DEEP: {
        "anthropic": "claude-opus-4-7",
        "openai":    "gpt-4o",
        "gemini":    "gemini-1.5-pro",
        "groq":      "llama-3.1-70b-versatile",   # degraded fallback
    },
}

# Tier capability ranking: higher = more capable. Used for degradation logging.
_TIER_RANK = {ModelTier.FAST: 0, ModelTier.STANDARD: 1, ModelTier.DEEP: 2}
_PROVIDER_RANK = {"openai": 3, "anthropic": 2, "gemini": 1, "groq": 0}


@dataclass
class ModelRouter:
    """
    Resolves ModelTier + available providers to a concrete (provider, model_id).

    Falls back gracefully when the preferred provider is unavailable and logs
    WARN when the resolved model is weaker than the requested tier's ideal.
    """

    available_providers: list[str]
    tier_map: dict[ModelTier, dict[str, str]] = field(
        default_factory=lambda: {k: dict(v) for k, v in DEFAULT_TIER_MAP.items()}
    )

    def resolve(self, tier: ModelTier) -> tuple[str, str]:
        """
        Return (provider, model_id) for the given tier.

        Tries providers in PROVIDER_PRIORITY order, skipping unavailable ones.
        Logs WARN when falling back to a weaker provider for the requested tier.
        """
        tier_options = self.tier_map.get(tier, {})
        ideal_provider = next(
            (p for p in PROVIDER_PRIORITY if p in tier_options), None
        )

        for provider in PROVIDER_PRIORITY:
            if provider not in self.available_providers:
                continue
            if provider in tier_options:
                model_id = tier_options[provider]
                if ideal_provider and provider != ideal_provider:
                    log.warning(
                        "ModelRouter degraded: requested %s ideal=%s, using %s/%s",
                        tier.value, ideal_provider, provider, model_id,
                    )
                return provider, model_id

        # Fall back to any available provider not in PROVIDER_PRIORITY (e.g. "mock")
        for provider in self.available_providers:
            if provider in tier_options:
                log.warning("ModelRouter: using non-standard provider %r for tier %s", provider, tier.value)
                return provider, tier_options[provider]

        raise RuntimeError(
            f"No available provider for tier {tier.value}. "
            f"Available: {self.available_providers}. "
            f"Set at least one of: OPENAI_API_KEY, ANTHROPIC_API_KEY, "
            f"GEMINI_API_KEY, GROQ_API_KEY"
        )

    def available_for_tier(self, tier: ModelTier) -> list[tuple[str, str]]:
        """All available (provider, model_id) pairs for a tier, in priority order."""
        options = self.tier_map.get(tier, {})
        return [
            (p, options[p])
            for p in PROVIDER_PRIORITY
            if p in self.available_providers and p in options
        ]

    @classmethod
    def from_env(cls) -> "ModelRouter":
        """Auto-detect available providers from environment variables."""
        available: list[str] = []
        if os.getenv("OPENAI_API_KEY"):     available.append("openai")
        if os.getenv("ANTHROPIC_API_KEY"):  available.append("anthropic")
        if os.getenv("GEMINI_API_KEY"):     available.append("gemini")
        if os.getenv("GROQ_API_KEY"):       available.append("groq")
        if not available:
            log.warning(
                "ModelRouter.from_env: no API keys found. "
                "Set OPENAI_API_KEY, ANTHROPIC_API_KEY, GEMINI_API_KEY, or GROQ_API_KEY."
            )
        return cls(available_providers=available)

    @classmethod
    def mock(cls, provider: str = "mock", model_id: str = "mock-model") -> "ModelRouter":
        """Router that always resolves to (provider, model_id). For testing."""
        tier_map = {tier: {provider: model_id} for tier in ModelTier}
        return cls(available_providers=[provider], tier_map=tier_map)
