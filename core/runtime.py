from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable

from core.agent import AgentDef, Tool
from core.cost import CostGuard
from core.environment import Environment
from core.message import Message
from core.router import ModelRouter

log = logging.getLogger(__name__)

MAX_TOOL_ITERATIONS = 10  # Safety cap on the tool-call loop


# ---------------------------------------------------------------------------
# Adapter protocol + response type
# ---------------------------------------------------------------------------

@dataclass
class LLMResponse:
    content: str
    tool_calls: list[dict]   # [{"name": str, "input": dict, "call_id": str}]
    tokens_in: int
    tokens_out: int
    cost_usd: float
    stop_reason: str         # "end_turn" | "tool_use" | "max_tokens" | "stop"


@runtime_checkable
class LLMAdapter(Protocol):
    """Provider-specific bridge. Each adapter handles format conversion internally."""

    async def complete(
        self,
        model_id: str,
        system_prompt: str,
        history: list[dict],
        tools: list[Tool],
        seed: int | None,
        temperature: float,
    ) -> LLMResponse: ...

    def extend_history(
        self,
        history: list[dict],
        response: LLMResponse,
        tool_results: list[dict],   # [{"call_id": str, "content": str}]
    ) -> list[dict]: ...


# ---------------------------------------------------------------------------
# Execution context + output
# ---------------------------------------------------------------------------

@dataclass
class ExecutionContext:
    """Everything an agent needs for one turn."""

    messages: list[Message]
    environment: Environment | None = None
    extra: dict = field(default_factory=dict)
    # extra carries topology-specific runtime state:
    #   {"priority": 3}              Interrupt
    #   {"bid_budget": 150.0}        Market
    #   {"iteration": 4}             Master–Apprentice


@dataclass
class AgentOutput:
    message: Message
    tool_calls_made: list[dict]
    tokens_in: int
    tokens_out: int
    cost_usd: float
    model_id: str


# ---------------------------------------------------------------------------
# AgentRuntime
# ---------------------------------------------------------------------------

class AgentRuntime:
    """
    Executes a single agent turn. Topology-agnostic.

    Responsibilities:
      - Dispatch to the correct LLM provider via ModelRouter
      - Run the tool-call loop to completion
      - Charge CostGuard after each LLM call
      - Log every LLM call for determinism/audit
    """

    def __init__(
        self,
        router: ModelRouter,
        cost_guard: CostGuard,
        adapter_factory: "AdapterFactory | None" = None,
    ) -> None:
        self._router = router
        self._cost_guard = cost_guard
        self._adapter_factory = adapter_factory or DefaultAdapterFactory()
        self._call_log: list[dict] = []

    async def execute(
        self,
        agent: AgentDef,
        context: ExecutionContext,
    ) -> AgentOutput:
        """
        Run one agent turn: call LLM, execute any tool calls, return final output.
        Raises CostCeilingExceeded (from CostGuard) if spending limit is hit.
        """
        provider, model_id = self._router.resolve(agent.model_tier)
        adapter = self._adapter_factory.get(provider)

        history = _build_initial_history(context.messages)
        all_tool_calls: list[dict] = []
        total_tokens_in = 0
        total_tokens_out = 0
        total_cost = 0.0

        for _iteration in range(MAX_TOOL_ITERATIONS + 1):
            response = await adapter.complete(
                model_id=model_id,
                system_prompt=agent.system_prompt,
                history=history,
                tools=list(agent.tools),
                seed=context.extra.get("seed"),
                temperature=context.extra.get("temperature", 0.7),
            )

            total_tokens_in  += response.tokens_in
            total_tokens_out += response.tokens_out
            total_cost       += response.cost_usd
            self._cost_guard.charge(response.cost_usd)

            self._call_log.append({
                "agent_role": agent.role,
                "model":      model_id,
                "tokens_in":  response.tokens_in,
                "tokens_out": response.tokens_out,
                "cost_usd":   response.cost_usd,
                "timestamp":  time.time(),
            })

            if not response.tool_calls or response.stop_reason == "end_turn":
                return AgentOutput(
                    message=Message(
                        sender_role=agent.role,
                        content=response.content,
                    ),
                    tool_calls_made=all_tool_calls,
                    tokens_in=total_tokens_in,
                    tokens_out=total_tokens_out,
                    cost_usd=total_cost,
                    model_id=model_id,
                )

            if _iteration == MAX_TOOL_ITERATIONS:
                log.warning(
                    "Agent %s hit MAX_TOOL_ITERATIONS=%d — returning partial response",
                    agent.role, MAX_TOOL_ITERATIONS,
                )
                return AgentOutput(
                    message=Message(sender_role=agent.role, content=response.content),
                    tool_calls_made=all_tool_calls,
                    tokens_in=total_tokens_in,
                    tokens_out=total_tokens_out,
                    cost_usd=total_cost,
                    model_id=model_id,
                )

            tool_results = await _execute_tools(agent.tools, response.tool_calls)
            all_tool_calls.extend(response.tool_calls)
            history = adapter.extend_history(history, response, tool_results)

        # Unreachable — loop always returns above
        raise RuntimeError("Tool-call loop exited unexpectedly")

    @property
    def call_log(self) -> list[dict]:
        return list(self._call_log)

    def model_versions_used(self) -> dict[str, str]:
        """role → last model_id used. For RunResult.model_versions_used."""
        seen: dict[str, str] = {}
        for entry in self._call_log:
            seen[entry["agent_role"]] = entry["model"]
        return seen


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _build_initial_history(messages: list[Message]) -> list[dict]:
    """Convert Message objects to a simple canonical history list."""
    history = []
    for msg in messages:
        role = "assistant" if msg.sender_role and msg.sender_role != "user" else "user"
        history.append({"role": role, "content": str(msg.content) if msg.content is not None else ""})
    if not history:
        history = [{"role": "user", "content": "Begin."}]
    return history


async def _execute_tools(
    tools: tuple[Tool, ...],
    calls: list[dict],
) -> list[dict]:
    results = []
    tool_map = {t.name: t for t in tools}
    for call in calls:
        tool = tool_map.get(call["name"])
        if tool is None:
            results.append({"call_id": call["call_id"], "content": f"Unknown tool: {call['name']}"})
            continue
        try:
            output = await tool.call(**call["input"])
            results.append({"call_id": call["call_id"], "content": str(output)})
        except Exception as exc:
            log.warning("Tool %s raised: %s", call["name"], exc)
            results.append({"call_id": call["call_id"], "content": f"Error: {exc}"})
    return results


# ---------------------------------------------------------------------------
# Adapter factory + built-in adapters
# ---------------------------------------------------------------------------

class AdapterFactory(Protocol):
    def get(self, provider: str) -> LLMAdapter: ...


class DefaultAdapterFactory:
    """Lazily instantiates real provider adapters from environment API keys."""

    _cache: dict[str, LLMAdapter]

    def __init__(self) -> None:
        self._cache = {}

    def get(self, provider: str) -> LLMAdapter:
        if provider not in self._cache:
            self._cache[provider] = _build_adapter(provider)
        return self._cache[provider]


def _build_adapter(provider: str) -> LLMAdapter:
    import os
    if provider == "anthropic":
        from core.adapters.anthropic_adapter import AnthropicAdapter
        return AnthropicAdapter(api_key=os.environ["ANTHROPIC_API_KEY"])
    if provider == "openai":
        from core.adapters.openai_adapter import OpenAIAdapter
        return OpenAIAdapter(api_key=os.environ["OPENAI_API_KEY"])
    if provider == "groq":
        from core.adapters.groq_adapter import GroqAdapter
        return GroqAdapter(api_key=os.environ["GROQ_API_KEY"])
    if provider == "gemini":
        from core.adapters.gemini_adapter import GeminiAdapter
        return GeminiAdapter(api_key=os.environ["GEMINI_API_KEY"])
    if provider == "mock":
        from core.adapters.mock_adapter import MockAdapter
        return MockAdapter()
    raise ValueError(f"Unknown provider: {provider!r}")


class MockAdapterFactory:
    """Returns a single MockAdapter for all providers. For testing."""

    def __init__(self, adapter: "LLMAdapter | None" = None) -> None:
        from core.adapters.mock_adapter import MockAdapter
        self._adapter = adapter or MockAdapter()

    def get(self, provider: str) -> LLMAdapter:
        return self._adapter
