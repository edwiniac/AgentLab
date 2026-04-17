import pytest

from core.adapters.mock_adapter import MockAdapter
from core.agent import AgentDef, ModelTier
from core.cost import CostCeilingExceeded, CostGuard
from core.message import Message
from core.router import ModelRouter
from core.runtime import AgentRuntime, ExecutionContext, LLMResponse, MockAdapterFactory


def _make_runtime(adapter=None, ceiling=5.0):
    adapter = adapter or MockAdapter()
    router  = ModelRouter.mock()
    guard   = CostGuard(ceiling_usd=ceiling)
    return AgentRuntime(
        router=router,
        cost_guard=guard,
        adapter_factory=MockAdapterFactory(adapter),
    ), guard


def _agent(role="tester"):
    return AgentDef(role=role, system_prompt="Test.", model_tier=ModelTier.FAST)


def _ctx(text="Go."):
    return ExecutionContext(messages=[Message(sender_role="user", content=text)])


async def test_execute_returns_agent_output():
    runtime, _ = _make_runtime()
    out = await runtime.execute(_agent(), _ctx())
    assert out.message.sender_role == "tester"
    assert out.message.content == "Mock response."


async def test_execute_charges_cost_guard():
    adapter = MockAdapter([
        LLMResponse("hi", [], 100, 50, 0.01, "end_turn")
    ])
    runtime, guard = _make_runtime(adapter)
    await runtime.execute(_agent(), _ctx())
    assert abs(guard.spent - 0.01) < 1e-9


async def test_cost_ceiling_raises():
    adapter = MockAdapter([
        LLMResponse("hi", [], 1000, 500, 2.00, "end_turn")
    ])
    runtime, _ = _make_runtime(adapter, ceiling=1.00)
    with pytest.raises(CostCeilingExceeded):
        await runtime.execute(_agent(), _ctx())


async def test_tool_call_loop():
    async def fetch_data(query: str):
        return f"data for {query}"

    from core.agent import Tool
    tool = Tool(
        name="fetch",
        description="Fetch data",
        input_schema={"type": "object", "properties": {"query": {"type": "string"}}},
        handler=fetch_data,
    )
    agent = AgentDef(role="r", system_prompt="s", model_tier=ModelTier.FAST, tools=(tool,))

    # First call returns a tool_use, second returns end_turn
    adapter = MockAdapter([
        LLMResponse("", [{"name": "fetch", "input": {"query": "alerts"}, "call_id": "c1"}], 10, 5, 0.0, "tool_use"),
        LLMResponse("Here is the data.", [], 10, 5, 0.0, "end_turn"),
    ])
    runtime, _ = _make_runtime(adapter)
    out = await runtime.execute(agent, _ctx())

    assert out.message.content == "Here is the data."
    assert len(out.tool_calls_made) == 1
    assert out.tool_calls_made[0]["name"] == "fetch"


async def test_call_log_records_model():
    runtime, _ = _make_runtime()
    await runtime.execute(_agent("scout"), _ctx())
    assert runtime.call_log[0]["agent_role"] == "scout"
    assert runtime.call_log[0]["model"] == "mock-model"


async def test_model_versions_used():
    runtime, _ = _make_runtime()
    await runtime.execute(_agent("judge"), _ctx())
    versions = runtime.model_versions_used()
    assert "judge" in versions
