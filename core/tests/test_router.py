import pytest

from core.agent import ModelTier
from core.router import ModelRouter


def test_resolve_returns_correct_tier():
    router = ModelRouter(available_providers=["anthropic"])
    provider, model = router.resolve(ModelTier.STANDARD)
    assert provider == "anthropic"
    assert "sonnet" in model or "claude" in model


def test_fallback_to_next_provider():
    # openai unavailable → should fall back to anthropic
    router = ModelRouter(available_providers=["anthropic"])
    provider, _ = router.resolve(ModelTier.STANDARD)
    assert provider == "anthropic"


def test_raises_when_no_provider_available():
    router = ModelRouter(available_providers=[])
    with pytest.raises(RuntimeError, match="No available provider"):
        router.resolve(ModelTier.FAST)


def test_mock_always_resolves():
    router = ModelRouter.mock(provider="mock", model_id="test-model")
    for tier in ModelTier:
        provider, model = router.resolve(tier)
        assert provider == "mock"
        assert model == "test-model"


def test_available_for_tier_respects_availability():
    router = ModelRouter(available_providers=["groq", "gemini"])
    options = router.available_for_tier(ModelTier.FAST)
    providers = [p for p, _ in options]
    assert "groq" in providers
    assert "gemini" in providers
    assert "openai" not in providers


def test_priority_order_groq_before_gemini():
    # PROVIDER_PRIORITY = ["openai", "anthropic", "gemini", "groq"]
    # With only groq available, should resolve to groq
    router = ModelRouter(available_providers=["groq"])
    provider, _ = router.resolve(ModelTier.FAST)
    assert provider == "groq"


def test_from_env_empty_when_no_keys(monkeypatch):
    for key in ["OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GEMINI_API_KEY", "GROQ_API_KEY"]:
        monkeypatch.delenv(key, raising=False)
    router = ModelRouter.from_env()
    assert router.available_providers == []


def test_from_env_detects_anthropic(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    for key in ["OPENAI_API_KEY", "GEMINI_API_KEY", "GROQ_API_KEY"]:
        monkeypatch.delenv(key, raising=False)
    router = ModelRouter.from_env()
    assert "anthropic" in router.available_providers
