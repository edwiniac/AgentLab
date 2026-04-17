import uuid

import pytest

from core.adapters.mock_adapter import MockAdapter
from core.agent import AgentDef, ModelTier
from core.cost import CostCeilingExceeded
from core.eval.harness import EvalHarness
from core.eval.metrics import generic_metrics
from core.eval.store import ResultStore
from core.message import Message
from core.router import ModelRouter
from core.runtime import AgentRuntime, ExecutionContext, LLMResponse, MockAdapterFactory
from core.topology import Problem, RunResult


# ---------------------------------------------------------------------------
# Minimal stub topology for tests
# ---------------------------------------------------------------------------

class StubTopology:
    name = "stub"
    agents = []

    def __init__(self, success: bool = True, cost: float = 0.01):
        self._success = success
        self._cost = cost

    async def run(self, problem, runtime, cost_guard):
        agent = AgentDef(role="stub", system_prompt=".", model_tier=ModelTier.FAST)
        ctx   = ExecutionContext(messages=[Message(sender_role="user", content=problem.payload.get("text", "go"))])
        out   = await runtime.execute(agent, ctx)
        return RunResult(
            run_id=str(uuid.uuid4()),
            topology=self.name,
            problem_id=problem.id,
            success=self._success,
            output=out.message.content,
            cost_usd=out.cost_usd,
            tokens_used=out.tokens_in + out.tokens_out,
            messages=[out.message],
            wall_time_s=0.01,
        )


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

@pytest.fixture
async def tmp_store(tmp_path):
    store = await ResultStore.open(str(tmp_path / "test.db"))
    yield store
    await store.close()


async def test_harness_runs_topology(tmp_store):
    harness = EvalHarness(tmp_store, adapter_factory=MockAdapterFactory(), router=ModelRouter.mock())
    problems = [Problem(id="p1", type="test", payload={"text": "hello"})]
    results = await harness.run_topology(StubTopology(), problems)
    assert len(results) == 1
    assert results[0].success is True


async def test_harness_saves_to_store(tmp_store):
    harness = EvalHarness(tmp_store, adapter_factory=MockAdapterFactory(), router=ModelRouter.mock())
    problems = [Problem(id="p2", type="test", payload={})]
    await harness.run_topology(StubTopology(), problems)
    rows = await tmp_store.query(topology="stub")
    assert len(rows) == 1
    assert rows[0]["problem_id"] == "p2"


async def test_harness_handles_cost_exceeded(tmp_store):
    adapter = MockAdapter([LLMResponse("x", [], 0, 0, 99.0, "end_turn")])
    harness = EvalHarness(tmp_store, adapter_factory=MockAdapterFactory(adapter), router=ModelRouter.mock())
    problems = [Problem(id="p3", type="test", payload={})]
    results = await harness.run_topology(StubTopology(), problems, cost_ceiling=0.01)
    assert results[0].success is False
    assert results[0].error is not None
    assert "CostCeilingExceeded" in results[0].error


async def test_generic_metrics_on_results():
    results = [
        RunResult("r1", "stub", "p1", True,  "ok", 0.01, 100, [], 1.0),
        RunResult("r2", "stub", "p2", False, None, 0.02, 200, [], 2.0),
    ]
    m = generic_metrics(results)
    assert m["task_success_rate"] == 0.5
    assert m["avg_latency_s"] == 1.5
    assert abs(m["total_cost_usd"] - 0.03) < 1e-9
    assert m["n"] == 2


async def test_generic_metrics_empty():
    assert generic_metrics([]) == {}


async def test_store_compare(tmp_store):
    for i, topo in enumerate(["alpha", "beta"]):
        await tmp_store.save(RunResult(
            f"r{i}", topo, f"p{i}", True, None, 0.05, 100, [], 1.0
        ))
    cmp = await tmp_store.compare("alpha", "beta")
    assert "alpha" in cmp
    assert "beta" in cmp
    assert cmp["alpha"]["n"] == 1
