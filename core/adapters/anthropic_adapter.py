"""Anthropic Claude adapter."""
from __future__ import annotations

import json
import logging
from typing import Any

from core.agent import Tool
from core.runtime import LLMResponse

log = logging.getLogger(__name__)

PRICING: dict[str, dict[str, float]] = {
    "claude-haiku-4-5-20251001": {"in": 0.80,  "out": 4.00},
    "claude-sonnet-4-6":         {"in": 3.00,  "out": 15.00},
    "claude-opus-4-7":           {"in": 15.00, "out": 75.00},
}
_DEFAULT_PRICING = {"in": 3.00, "out": 15.00}


class AnthropicAdapter:
    def __init__(self, api_key: str) -> None:
        import anthropic
        self._client = anthropic.AsyncAnthropic(api_key=api_key)

    async def complete(
        self,
        model_id: str,
        system_prompt: str,
        history: list[dict],
        tools: list[Tool],
        seed: int | None,
        temperature: float,
    ) -> LLMResponse:
        import anthropic

        tool_specs = [
            {
                "name": t.name,
                "description": t.description,
                "input_schema": t.input_schema,
            }
            for t in tools
        ]

        kwargs: dict[str, Any] = dict(
            model=model_id,
            system=system_prompt,
            messages=_to_anthropic_history(history),
            max_tokens=4096,
            temperature=temperature,
        )
        if tool_specs:
            kwargs["tools"] = tool_specs

        response = await self._client.messages.create(**kwargs)

        content_text = ""
        tool_calls = []
        for block in response.content:
            if block.type == "text":
                content_text += block.text
            elif block.type == "tool_use":
                tool_calls.append({
                    "name":    block.name,
                    "input":   block.input,
                    "call_id": block.id,
                })

        pricing = PRICING.get(model_id, _DEFAULT_PRICING)
        cost = (
            response.usage.input_tokens  / 1_000_000 * pricing["in"]
            + response.usage.output_tokens / 1_000_000 * pricing["out"]
        )

        return LLMResponse(
            content=content_text,
            tool_calls=tool_calls,
            tokens_in=response.usage.input_tokens,
            tokens_out=response.usage.output_tokens,
            cost_usd=cost,
            stop_reason=response.stop_reason or "end_turn",
        )

    def extend_history(
        self,
        history: list[dict],
        response: LLMResponse,
        tool_results: list[dict],
    ) -> list[dict]:
        new = list(history)
        assistant_content: list[dict] = []
        if response.content:
            assistant_content.append({"type": "text", "text": response.content})
        for call in response.tool_calls:
            assistant_content.append({
                "type":  "tool_use",
                "id":    call["call_id"],
                "name":  call["name"],
                "input": call["input"],
            })
        new.append({"role": "assistant", "content": assistant_content})

        tool_result_content = [
            {
                "type":        "tool_result",
                "tool_use_id": tr["call_id"],
                "content":     tr["content"],
            }
            for tr in tool_results
        ]
        new.append({"role": "user", "content": tool_result_content})
        return new


def _to_anthropic_history(history: list[dict]) -> list[dict]:
    """Convert canonical history dicts to Anthropic message format."""
    result = []
    for msg in history:
        role = msg["role"]
        content = msg["content"]
        if isinstance(content, str):
            result.append({"role": role, "content": [{"type": "text", "text": content}]})
        else:
            result.append({"role": role, "content": content})
    return result
