"""OpenAI adapter."""
from __future__ import annotations

import json
import logging

from core.agent import Tool
from core.runtime import LLMResponse

log = logging.getLogger(__name__)

PRICING: dict[str, dict[str, float]] = {
    "gpt-4o-mini": {"in": 0.15,  "out": 0.60},
    "gpt-4o":      {"in": 2.50,  "out": 10.00},
}
_DEFAULT_PRICING = {"in": 2.50, "out": 10.00}


class OpenAIAdapter:
    def __init__(self, api_key: str) -> None:
        from openai import AsyncOpenAI
        self._client = AsyncOpenAI(api_key=api_key)

    async def complete(
        self,
        model_id: str,
        system_prompt: str,
        history: list[dict],
        tools: list[Tool],
        seed: int | None,
        temperature: float,
    ) -> LLMResponse:
        messages = [{"role": "system", "content": system_prompt}] + history

        tool_specs = [
            {
                "type": "function",
                "function": {
                    "name": t.name,
                    "description": t.description,
                    "parameters": t.input_schema,
                },
            }
            for t in tools
        ]

        kwargs: dict = dict(
            model=model_id,
            messages=messages,
            temperature=temperature,
            max_tokens=4096,
        )
        if seed is not None:
            kwargs["seed"] = seed
        if tool_specs:
            kwargs["tools"] = tool_specs

        response = await self._client.chat.completions.create(**kwargs)
        choice = response.choices[0]
        msg = choice.message

        tool_calls = []
        if msg.tool_calls:
            for tc in msg.tool_calls:
                tool_calls.append({
                    "name":    tc.function.name,
                    "input":   json.loads(tc.function.arguments),
                    "call_id": tc.id,
                })

        pricing = PRICING.get(model_id, _DEFAULT_PRICING)
        cost = (
            response.usage.prompt_tokens     / 1_000_000 * pricing["in"]
            + response.usage.completion_tokens / 1_000_000 * pricing["out"]
        )

        return LLMResponse(
            content=msg.content or "",
            tool_calls=tool_calls,
            tokens_in=response.usage.prompt_tokens,
            tokens_out=response.usage.completion_tokens,
            cost_usd=cost,
            stop_reason=choice.finish_reason or "stop",
        )

    def extend_history(
        self,
        history: list[dict],
        response: LLMResponse,
        tool_results: list[dict],
    ) -> list[dict]:
        new = list(history)
        assistant_msg: dict = {"role": "assistant", "content": response.content}
        if response.tool_calls:
            assistant_msg["tool_calls"] = [
                {
                    "id":       c["call_id"],
                    "type":     "function",
                    "function": {"name": c["name"], "arguments": json.dumps(c["input"])},
                }
                for c in response.tool_calls
            ]
        new.append(assistant_msg)
        for tr in tool_results:
            new.append({"role": "tool", "tool_call_id": tr["call_id"], "content": tr["content"]})
        return new
