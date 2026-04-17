from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Awaitable


class ModelTier(Enum):
    FAST     = "fast"      # Groq / Gemini Flash / Claude Haiku — high-frequency, low-stakes
    STANDARD = "standard"  # Claude Sonnet / GPT-4o-mini / Gemini 1.5 Pro
    DEEP     = "deep"      # Claude Opus / GPT-4o — judges, masters, architects


@dataclass
class Tool:
    """A capability an agent may invoke. Handler must be an async callable."""

    name: str
    description: str
    input_schema: dict  # JSON Schema describing handler's keyword arguments
    handler: Callable[..., Awaitable[Any]]

    def __hash__(self) -> int:
        return hash(self.name)

    def __eq__(self, other: object) -> bool:
        if isinstance(other, Tool):
            return self.name == other.name
        return NotImplemented

    async def call(self, **kwargs: Any) -> Any:
        result = self.handler(**kwargs)
        if asyncio.iscoroutine(result):
            return await result
        return result


@dataclass
class AgentDef:
    """
    Role specification for an agent. Immutable in spirit — use evolve() to
    create a modified copy (e.g. Master–Apprentice prompt updates).
    """

    role: str
    system_prompt: str
    model_tier: ModelTier
    tools: tuple[Tool, ...] = ()
    metadata: dict = field(default_factory=dict)
    # metadata carries topology-specific knobs:
    #   max_retries            (Hierarchy, Master–Apprentice)
    #   initial_budget         (Market)
    #   priority_level         (Interrupt)
    #   prompt_compression_n   (Master–Apprentice — compress every N iterations)

    def __hash__(self) -> int:
        return hash((self.role, self.model_tier))

    def __eq__(self, other: object) -> bool:
        if isinstance(other, AgentDef):
            return (
                self.role == other.role
                and self.system_prompt == other.system_prompt
                and self.model_tier == other.model_tier
            )
        return NotImplemented

    def evolve(self, **changes: Any) -> "AgentDef":
        """Return a new AgentDef with specified fields replaced. Original is unchanged."""
        return AgentDef(
            role=changes.get("role", self.role),
            system_prompt=changes.get("system_prompt", self.system_prompt),
            model_tier=changes.get("model_tier", self.model_tier),
            tools=changes.get("tools", self.tools),
            metadata=changes.get("metadata", dict(self.metadata)),
        )
