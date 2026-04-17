"""Shared fixtures for core tests."""
import pytest

from core.adapters.mock_adapter import MockAdapter
from core.agent import AgentDef, ModelTier, Tool
from core.cost import CostGuard
from core.message import Message
from core.router import ModelRouter
from core.runtime import AgentRuntime, ExecutionContext, MockAdapterFactory


async def _noop(**kwargs):
    return "ok"


@pytest.fixture
def dummy_tool():
    return Tool(
        name="noop",
        description="Does nothing.",
        input_schema={"type": "object", "properties": {}},
        handler=_noop,
    )


@pytest.fixture
def simple_agent(dummy_tool):
    return AgentDef(
        role="tester",
        system_prompt="You are a test agent.",
        model_tier=ModelTier.FAST,
        tools=(dummy_tool,),
    )


@pytest.fixture
def mock_adapter():
    return MockAdapter()


@pytest.fixture
def mock_runtime(mock_adapter):
    router = ModelRouter.mock()
    guard  = CostGuard(ceiling_usd=5.0)
    return AgentRuntime(
        router=router,
        cost_guard=guard,
        adapter_factory=MockAdapterFactory(mock_adapter),
    )


@pytest.fixture
def basic_context():
    return ExecutionContext(messages=[Message(sender_role="user", content="Hello.")])
