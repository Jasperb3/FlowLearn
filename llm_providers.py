"""
Multi-provider LLM abstraction layer.
Provides a unified interface for Ollama, OpenAI-compatible, Anthropic, and Gemini providers.
"""
import os
from typing import Generator, Optional
from dataclasses import dataclass


@dataclass
class ProviderConfig:
    """Configuration for a named provider instance."""
    type: str  # "ollama", "openai", "anthropic", "gemini"
    base_url: Optional[str] = None  # For OpenAI-compatible APIs (Groq, Together, etc.)
    api_key_env: Optional[str] = None  # Environment variable name for API key


# Built-in provider configs. Users can add more via voice_config.json provider_configs.
BUILTIN_PROVIDERS = {
    "ollama": ProviderConfig(type="ollama"),
    "openai": ProviderConfig(type="openai", api_key_env="OPENAI_API_KEY"),
    "anthropic": ProviderConfig(type="anthropic", api_key_env="ANTHROPIC_API_KEY"),
    "gemini": ProviderConfig(type="gemini", api_key_env="GEMINI_API_KEY"),
    "groq": ProviderConfig(type="openai", base_url="https://api.groq.com/openai/v1", api_key_env="GROQ_API_KEY"),
}


class LLMProvider:
    """Base class for LLM providers."""

    def chat(self, messages: list, model: str, stream: bool = False):
        """Send messages and return response text, or yield chunks if stream=True."""
        raise NotImplementedError

    def list_models(self) -> list[str]:
        """Return available model names."""
        raise NotImplementedError


class OllamaProvider(LLMProvider):
    def chat(self, messages, model, stream=False):
        from ollama import chat as ollama_chat
        if stream:
            def gen():
                for chunk in ollama_chat(model=model, messages=messages, stream=True, keep_alive=600):
                    content = chunk.message.content or ""
                    if content:
                        yield content
            return gen()
        else:
            response = ollama_chat(model=model, messages=messages, keep_alive=120)
            return response.message.content

    def list_models(self):
        from ollama import list as ollama_list
        return sorted([m.model for m in ollama_list().models])


class OpenAICompatibleProvider(LLMProvider):
    def __init__(self, base_url=None, api_key=None):
        from openai import OpenAI
        kwargs = {}
        if base_url:
            kwargs["base_url"] = base_url
        if api_key:
            kwargs["api_key"] = api_key
        self._client = OpenAI(**kwargs)

    def chat(self, messages, model, stream=False):
        if stream:
            def gen():
                response = self._client.chat.completions.create(
                    model=model, messages=messages, stream=True
                )
                for chunk in response:
                    if chunk.choices and chunk.choices[0].delta.content:
                        yield chunk.choices[0].delta.content
            return gen()
        else:
            response = self._client.chat.completions.create(
                model=model, messages=messages
            )
            return response.choices[0].message.content

    def list_models(self):
        try:
            models = self._client.models.list()
            return sorted([m.id for m in models.data])
        except Exception:
            return []


class AnthropicProvider(LLMProvider):
    def __init__(self, api_key=None):
        from anthropic import Anthropic
        self._client = Anthropic(api_key=api_key) if api_key else Anthropic()

    def chat(self, messages, model, stream=False):
        # Anthropic uses system message separately
        system = ""
        chat_messages = []
        for m in messages:
            if m["role"] == "system":
                system += m["content"] + "\n"
            else:
                chat_messages.append(m)

        if stream:
            def gen():
                with self._client.messages.stream(
                    model=model,
                    messages=chat_messages,
                    system=system.strip() if system else None,
                    max_tokens=4096,
                ) as stream_obj:
                    for text in stream_obj.text_stream:
                        yield text
            return gen()
        else:
            response = self._client.messages.create(
                model=model,
                messages=chat_messages,
                system=system.strip() if system else None,
                max_tokens=4096,
            )
            return response.content[0].text

    def list_models(self):
        return [
            "claude-sonnet-4-20250514",
            "claude-haiku-4-5-20251001",
            "claude-opus-4-20250514",
        ]


class GeminiProvider(LLMProvider):
    def __init__(self, api_key=None):
        import google.generativeai as genai
        if api_key:
            genai.configure(api_key=api_key)
        self._genai = genai

    def chat(self, messages, model, stream=False):
        gen_model = self._genai.GenerativeModel(model)
        # Convert messages format
        history = []
        last_content = ""
        for m in messages:
            role = "user" if m["role"] == "user" else "model"
            if m == messages[-1]:
                last_content = m["content"]
            else:
                history.append({"role": role, "parts": [m["content"]]})

        chat_session = gen_model.start_chat(history=history)

        if stream:
            def gen():
                response = chat_session.send_message(last_content, stream=True)
                for chunk in response:
                    if chunk.text:
                        yield chunk.text
            return gen()
        else:
            response = chat_session.send_message(last_content)
            return response.text

    def list_models(self):
        try:
            models = self._genai.list_models()
            return sorted([
                m.name.replace("models/", "")
                for m in models
                if "generateContent" in (m.supported_generation_methods or [])
            ])
        except Exception:
            return ["gemini-2.0-flash", "gemini-2.5-pro"]


# --- Provider registry ---

_provider_cache: dict[str, LLMProvider] = {}


def _resolve_config(name: str) -> ProviderConfig:
    """Look up provider config from builtins or voice_config.json."""
    if name in BUILTIN_PROVIDERS:
        return BUILTIN_PROVIDERS[name]
    # Check user-defined providers in voice_config
    from voice_config import get_voice_config
    cfg = get_voice_config()
    if hasattr(cfg, 'provider_configs') and cfg.provider_configs and name in cfg.provider_configs:
        pc = cfg.provider_configs[name]
        return ProviderConfig(
            type=pc.get("type", "openai"),
            base_url=pc.get("base_url"),
            api_key_env=pc.get("api_key_env"),
        )
    raise ValueError(f"Unknown provider: {name}")


def get_provider(name: str) -> LLMProvider:
    """Get or create a provider instance by name."""
    if name in _provider_cache:
        return _provider_cache[name]

    config = _resolve_config(name)
    api_key = os.environ.get(config.api_key_env) if config.api_key_env else None

    if config.type == "ollama":
        provider = OllamaProvider()
    elif config.type == "openai":
        provider = OpenAICompatibleProvider(base_url=config.base_url, api_key=api_key)
    elif config.type == "anthropic":
        provider = AnthropicProvider(api_key=api_key)
    elif config.type == "gemini":
        provider = GeminiProvider(api_key=api_key)
    else:
        raise ValueError(f"Unknown provider type: {config.type}")

    _provider_cache[name] = provider
    return provider


def list_available_providers() -> dict[str, list[str]]:
    """Return dict of {provider_name: [model_names]} for all available providers."""
    result = {}
    all_names = list(BUILTIN_PROVIDERS.keys())

    # Add user-defined providers
    try:
        from voice_config import get_voice_config
        cfg = get_voice_config()
        if hasattr(cfg, 'provider_configs') and cfg.provider_configs:
            all_names.extend(cfg.provider_configs.keys())
    except Exception:
        pass

    for name in all_names:
        try:
            provider = get_provider(name)
            models = provider.list_models()
            result[name] = models
        except Exception:
            # Provider SDK not installed or not configured — skip
            continue

    return result
