import pytest

from core.agent import AgentDef, ModelTier, Tool


async def _echo(**kwargs):
    return kwargs


def test_tool_hash_by_name():
    t1 = Tool("search", "Search the web", {}, _echo)
    t2 = Tool("search", "Different description", {}, _echo)
    assert hash(t1) == hash(t2)
    assert t1 == t2


def test_tool_call_sync_handler():
    def sync_fn(**kw):
        return "sync"
    t = Tool("sync", "sync tool", {}, sync_fn)
    import asyncio
    result = asyncio.get_event_loop().run_until_complete(t.call())
    assert result == "sync"


async def test_tool_call_async_handler():
    t = Tool("async", "async tool", {}, _echo)
    result = await t.call(x=1, y=2)
    assert result == {"x": 1, "y": 2}


def test_agentdef_evolve_creates_new():
    agent = AgentDef(role="reporter", system_prompt="Report.", model_tier=ModelTier.STANDARD)
    updated = agent.evolve(system_prompt="Report differently.")
    assert updated.system_prompt == "Report differently."
    assert agent.system_prompt == "Report."   # original unchanged


def test_agentdef_evolve_preserves_unspecified():
    agent = AgentDef(role="reporter", system_prompt="Report.", model_tier=ModelTier.STANDARD)
    updated = agent.evolve(role="senior_reporter")
    assert updated.role == "senior_reporter"
    assert updated.system_prompt == "Report."
    assert updated.model_tier == ModelTier.STANDARD


def test_agentdef_hash_and_eq():
    a1 = AgentDef(role="r", system_prompt="p", model_tier=ModelTier.FAST)
    a2 = AgentDef(role="r", system_prompt="p", model_tier=ModelTier.FAST)
    assert a1 == a2
    assert hash(a1) == hash(a2)


def test_model_tier_values():
    assert ModelTier.FAST.value == "fast"
    assert ModelTier.STANDARD.value == "standard"
    assert ModelTier.DEEP.value == "deep"
