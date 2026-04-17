"""Mock LLM adapter for tests — no API calls, fully controllable responses."""
from __future__ import annotations

from collections import deque
from typing import Any

from core.agent import Tool
from core.runtime import LLMResponse


class MockAdapter:
    """
    Returns pre-queued LLMResponse objects, or a safe default if the queue
    is empty. Inject into AgentRuntime via MockAdapterFactory for all tests.
    """

    def __init__(self, responses: list[LLMResponse] | None = None) -> None:
        self._queue: deque[LLMResponse] = deque(responses or [])
        self.calls: list[dict] = []   # recorded for assertions

    def queue(self, *responses: LLMResponse) -> "MockAdapter":
        """Chainable: adapter.queue(r1, r2).queue(r3)"""
        self._queue.extend(responses)
        return self

    async def complete(
        self,
        model_id: str,
        system_prompt: str,
        history: list[dict],
        tools: list[Tool],
        seed: int | None,
        temperature: float,
    ) -> LLMResponse:
        self.calls.append({
            "model_id": model_id,
            "history_len": len(history),
            "tools": [t.name for t in tools],
        })
        if self._queue:
            return self._queue.popleft()
        return LLMResponse(
            content="Mock response.",
            tool_calls=[],
            tokens_in=10,
            tokens_out=8,
            cost_usd=0.0,
            stop_reason="end_turn",
        )

    def extend_history(
        self,
        history: list[dict],
        response: LLMResponse,
        tool_results: list[dict],
    ) -> list[dict]:
        new = list(history)
        new.append({"role": "assistant", "content": response.content})
        for tr in tool_results:
            new.append({"role": "user", "content": f"[tool_result:{tr['call_id']}] {tr['content']}"})
        return new
