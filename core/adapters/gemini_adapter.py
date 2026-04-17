"""Google Gemini adapter."""
from __future__ import annotations

import logging
from typing import Any

from core.agent import Tool
from core.runtime import LLMResponse

log = logging.getLogger(__name__)

PRICING: dict[str, dict[str, float]] = {
    "gemini-1.5-flash": {"in": 0.075, "out": 0.30},
    "gemini-1.5-pro":   {"in": 1.25,  "out": 5.00},
}
_DEFAULT_PRICING = {"in": 1.25, "out": 5.00}


class GeminiAdapter:
    def __init__(self, api_key: str) -> None:
        import google.generativeai as genai
        genai.configure(api_key=api_key)
        self._genai = genai

    async def complete(
        self,
        model_id: str,
        system_prompt: str,
        history: list[dict],
        tools: list[Tool],
        seed: int | None,
        temperature: float,
    ) -> LLMResponse:
        import asyncio
        import google.generativeai as genai

        tool_specs = []
        for t in tools:
            tool_specs.append(
                genai.protos.Tool(
                    function_declarations=[
                        genai.protos.FunctionDeclaration(
                            name=t.name,
                            description=t.description,
                            parameters=_schema_to_gemini(t.input_schema),
                        )
                    ]
                )
            )

        model = genai.GenerativeModel(
            model_name=model_id,
            system_instruction=system_prompt,
            tools=tool_specs or None,
        )

        gemini_history = _to_gemini_history(history[:-1])
        last_msg = history[-1]["content"] if history else "Begin."

        chat = model.start_chat(history=gemini_history)
        config = genai.types.GenerationConfig(temperature=temperature, max_output_tokens=4096)

        response = await asyncio.to_thread(
            chat.send_message, last_msg, generation_config=config
        )

        content_text = ""
        tool_calls = []
        for part in response.parts:
            if hasattr(part, "text") and part.text:
                content_text += part.text
            if hasattr(part, "function_call") and part.function_call.name:
                fc = part.function_call
                tool_calls.append({
                    "name":    fc.name,
                    "input":   dict(fc.args),
                    "call_id": fc.name,   # Gemini doesn't provide call IDs
                })

        usage = response.usage_metadata
        tokens_in  = usage.prompt_token_count if usage else 0
        tokens_out = usage.candidates_token_count if usage else 0

        pricing = PRICING.get(model_id, _DEFAULT_PRICING)
        cost = tokens_in / 1_000_000 * pricing["in"] + tokens_out / 1_000_000 * pricing["out"]

        return LLMResponse(
            content=content_text,
            tool_calls=tool_calls,
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            cost_usd=cost,
            stop_reason="tool_use" if tool_calls else "end_turn",
        )

    def extend_history(
        self,
        history: list[dict],
        response: LLMResponse,
        tool_results: list[dict],
    ) -> list[dict]:
        new = list(history)
        new.append({"role": "model", "content": response.content})
        results_text = "; ".join(f"{tr['call_id']}: {tr['content']}" for tr in tool_results)
        new.append({"role": "user", "content": f"[tool_results] {results_text}"})
        return new


def _to_gemini_history(history: list[dict]) -> list[dict]:
    result = []
    for msg in history:
        role = "model" if msg["role"] == "assistant" else "user"
        result.append({"role": role, "parts": [{"text": str(msg["content"])}]})
    return result


def _schema_to_gemini(schema: dict) -> Any:
    """Best-effort conversion of JSON Schema → Gemini Schema proto."""
    import google.generativeai as genai
    type_map = {
        "string":  genai.protos.Type.STRING,
        "integer": genai.protos.Type.INTEGER,
        "number":  genai.protos.Type.NUMBER,
        "boolean": genai.protos.Type.BOOLEAN,
        "array":   genai.protos.Type.ARRAY,
        "object":  genai.protos.Type.OBJECT,
    }
    props = {}
    for k, v in schema.get("properties", {}).items():
        props[k] = genai.protos.Schema(
            type=type_map.get(v.get("type", "string"), genai.protos.Type.STRING),
            description=v.get("description", ""),
        )
    return genai.protos.Schema(
        type=genai.protos.Type.OBJECT,
        properties=props,
        required=schema.get("required", []),
    )
