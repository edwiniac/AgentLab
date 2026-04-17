"""EvalHarness — runs a topology over a problem set and writes results to the store."""
from __future__ import annotations

import logging
import time
import uuid
from typing import TYPE_CHECKING

from core.cost import CostGuard, CostCeilingExceeded
from core.eval.metrics import generic_metrics, TopologyMetricsPlugin
from core.eval.store import ResultStore
from core.router import ModelRouter
from core.runtime import AgentRuntime, MockAdapterFactory
from core.topology import Problem, RunResult, Topology

if TYPE_CHECKING:
    from core.runtime import AdapterFactory

log = logging.getLogger(__name__)


class EvalHarness:
    """
    Runs a topology over a list of Problems, collects RunResults, and persists
    them to the ResultStore.

    Usage:
        store  = await ResultStore.open("results.db")
        harness = EvalHarness(store)
        results = await harness.run_topology(my_topology, problems, cost_ceiling=0.50)
        print(generic_metrics(results))
    """

    def __init__(
        self,
        store: ResultStore,
        adapter_factory: "AdapterFactory | None" = None,
        router: ModelRouter | None = None,
    ) -> None:
        self._store = store
        self._adapter_factory = adapter_factory
        self._router = router

    async def run_topology(
        self,
        topology: Topology,
        problems: list[Problem],
        cost_ceiling: float = 1.00,
    ) -> list[RunResult]:
        results: list[RunResult] = []

        for problem in problems:
            result = await self._run_one(topology, problem, cost_ceiling)
            await self._store.save(result)
            results.append(result)
            log.info(
                "topology=%s problem=%s success=%s cost=$%.4f latency=%.1fs",
                topology.name, problem.id, result.success,
                result.cost_usd, result.wall_time_s,
            )

        return results

    async def _run_one(
        self,
        topology: Topology,
        problem: Problem,
        cost_ceiling: float,
    ) -> RunResult:
        cost_guard = CostGuard(ceiling_usd=cost_ceiling)
        router = self._router if self._router is not None else ModelRouter.from_env()
        runtime = AgentRuntime(
            router=router,
            cost_guard=cost_guard,
            adapter_factory=self._adapter_factory,
        )

        t0 = time.monotonic()
        try:
            result = await topology.run(problem, runtime, cost_guard)
        except CostCeilingExceeded as exc:
            elapsed = time.monotonic() - t0
            log.error("Cost ceiling exceeded for %s/%s: %s", topology.name, problem.id, exc)
            result = RunResult(
                run_id=str(uuid.uuid4()),
                topology=topology.name,
                problem_id=problem.id,
                success=False,
                output=None,
                cost_usd=cost_guard.spent,
                tokens_used=0,
                messages=[],
                wall_time_s=elapsed,
                error=f"CostCeilingExceeded: {exc}",
            )
        except Exception as exc:
            elapsed = time.monotonic() - t0
            log.exception("Topology %s failed on problem %s", topology.name, problem.id)
            result = RunResult(
                run_id=str(uuid.uuid4()),
                topology=topology.name,
                problem_id=problem.id,
                success=False,
                output=None,
                cost_usd=cost_guard.spent,
                tokens_used=0,
                messages=[],
                wall_time_s=elapsed,
                error=str(exc),
            )

        result.model_versions_used.update(runtime.model_versions_used())
        return result

    async def run_and_report(
        self,
        topology: Topology,
        problems: list[Problem],
        metrics_plugin: TopologyMetricsPlugin | None = None,
        cost_ceiling: float = 1.00,
    ) -> dict:
        """Run topology and return combined generic + topology-specific metrics."""
        results = await self.run_topology(topology, problems, cost_ceiling)
        report = {"generic": generic_metrics(results)}
        if metrics_plugin:
            report["topology_specific"] = metrics_plugin.compute(results)
        return report
