"""Providers by name. Adding one means writing an adapter and naming it here."""

from ai_factory.config import Settings
from ai_factory.llm.anthropic import AnthropicProvider
from ai_factory.llm.base import LLMProvider
from ai_factory.llm.ollama import OllamaProvider
from ai_factory.llm.openai_compatible import OpenAICompatibleProvider
from ai_factory.preferences import ProviderName


def create_provider(name: ProviderName, settings: Settings) -> LLMProvider:
    if name == "ollama":
        return OllamaProvider(settings.ollama_url)
    if name == "openai":
        return OpenAICompatibleProvider(
            settings.openai_base_url, settings.openai_api_key.get_secret_value()
        )
    return AnthropicProvider()
