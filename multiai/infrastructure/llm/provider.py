"""Where models come from."""

from functools import lru_cache
from typing import Any

from pydantic_ai.models import Model

from .claude_cli import claude_cli_model


class SubscriptionProvider:
    """The local `claude` CLI, billed to your Claude plan."""

    def model(self, name: str, effort: str) -> Model:
        return claude_cli_model(name, effort)


class ApiProvider:
    """The Anthropic API, using ANTHROPIC_API_KEY."""

    def model(self, name: str, effort: str) -> Model:
        return _api_model(name, effort)


@lru_cache(maxsize=16)  # Each one holds an HTTP connection pool.
def _api_model(name: str, effort: str) -> Model:
    from pydantic_ai.models.anthropic import AnthropicModel, AnthropicModelSettings

    settings: Any = AnthropicModelSettings(anthropic_effort=effort)  # type: ignore[typeddict-item]
    return AnthropicModel(name, settings=settings)


PROVIDERS = {'subscription': SubscriptionProvider, 'api': ApiProvider}
