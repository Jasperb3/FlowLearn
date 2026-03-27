import sys
import pytest
sys.path.insert(0, "/home/j/ai/speechbot/kokoro")

from llm_providers import (
    BUILTIN_PROVIDERS,
    ProviderConfig,
    OllamaProvider,
    LLMProvider,
    _resolve_config,
    get_provider,
    _provider_cache,
)


def setup_function():
    """Clear provider cache before each test."""
    _provider_cache.clear()


def test_builtin_providers_has_expected_entries():
    expected = {"ollama", "openai", "anthropic", "gemini", "groq"}
    assert set(BUILTIN_PROVIDERS.keys()) == expected


def test_builtin_provider_types():
    assert BUILTIN_PROVIDERS["ollama"].type == "ollama"
    assert BUILTIN_PROVIDERS["openai"].type == "openai"
    assert BUILTIN_PROVIDERS["anthropic"].type == "anthropic"
    assert BUILTIN_PROVIDERS["gemini"].type == "gemini"
    assert BUILTIN_PROVIDERS["groq"].type == "openai"


def test_groq_has_base_url():
    assert BUILTIN_PROVIDERS["groq"].base_url == "https://api.groq.com/openai/v1"


def test_resolve_config_returns_correct_builtin():
    config = _resolve_config("ollama")
    assert isinstance(config, ProviderConfig)
    assert config.type == "ollama"
    assert config.api_key_env is None


def test_resolve_config_openai():
    config = _resolve_config("openai")
    assert config.type == "openai"
    assert config.api_key_env == "OPENAI_API_KEY"


def test_resolve_config_unknown_raises():
    with pytest.raises(ValueError, match="Unknown provider"):
        _resolve_config("nonexistent_provider")


def test_get_provider_ollama():
    provider = get_provider("ollama")
    assert isinstance(provider, OllamaProvider)
    assert isinstance(provider, LLMProvider)


def test_get_provider_caches_instance():
    provider1 = get_provider("ollama")
    provider2 = get_provider("ollama")
    assert provider1 is provider2


def test_provider_config_dataclass():
    config = ProviderConfig(type="openai", base_url="http://localhost:8080", api_key_env="MY_KEY")
    assert config.type == "openai"
    assert config.base_url == "http://localhost:8080"
    assert config.api_key_env == "MY_KEY"
