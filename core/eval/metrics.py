"""Generic metrics computed over any list of RunResults."""
from __future__ import annotations

import statistics
from typing import Protocol

from core.topology import RunResult


def generic_metrics(results: list[RunResult]) -> dict:
    """Standard measurements applicable to every topology."""
    if not results:
        return {}

    n = len(results)
    latencies = sorted(r.wall_time_s for r in results)
    p95_idx = max(0, int(0.95 * n) - 1)

    return {
        "n":                   n,
        "task_success_rate":   sum(r.success for r in results) / n,
        "avg_latency_s":       statistics.mean(latencies),
        "median_latency_s":    statistics.median(latencies),
        "p95_latency_s":       latencies[p95_idx],
        "total_cost_usd":      sum(r.cost_usd for r in results),
        "avg_cost_usd":        statistics.mean(r.cost_usd for r in results),
        "total_tokens":        sum(r.tokens_used for r in results),
        "avg_tokens":          statistics.mean(r.tokens_used for r in results),
        "avg_messages":        statistics.mean(len(r.messages) for r in results),
        "error_rate":          sum(1 for r in results if r.error is not None) / n,
    }


class TopologyMetricsPlugin(Protocol):
    """
    Per-topology metrics plugin. Each topology implements this to extend
    the generic metrics with domain-specific measurements.

    Example: HierarchyMetricsPlugin adds F1 score and hallucination rate.
             SwarmMetricsPlugin adds trail density and coverage rate.
    """

    def compute(self, results: list[RunResult]) -> dict: ...
