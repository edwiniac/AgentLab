"""Per-topology metrics plugin for the Market / Auction topology."""
from __future__ import annotations

from core.topology import RunResult


class MarketMetricsPlugin:
    """
    Native metrics:
      - avg_market_failure_rate: fraction of auctions that needed generalist fallback
      - avg_specialist_win_rate: fraction of tasks won by specialist (not generalist) agents
      - avg_tasks_resolved: mean tasks completed per run
      - budget_gini: Gini coefficient of final budgets (inequality measure — monopoly detection)
    """

    def compute(self, results: list[RunResult]) -> dict:
        if not results:
            return {}

        failure_rates: list[float] = []
        specialist_rates: list[float] = []
        resolved_fractions: list[float] = []
        gini_values: list[float] = []

        for r in results:
            m = r.topology_metrics or {}
            total = m.get("tasks_total", 0)
            if total > 0:
                failure_rates.append(m.get("market_failures", 0) / total)
                resolved_fractions.append(m.get("tasks_resolved", 0) / total)

            swr = m.get("specialist_win_rate")
            if swr is not None:
                specialist_rates.append(float(swr))

            budgets = list((m.get("final_budgets") or {}).values())
            if len(budgets) > 1:
                gini_values.append(_gini(budgets))

        def avg(xs: list[float]) -> float | None:
            return sum(xs) / len(xs) if xs else None

        return {
            "avg_market_failure_rate": avg(failure_rates),
            "avg_specialist_win_rate": avg(specialist_rates),
            "avg_tasks_resolved_fraction": avg(resolved_fractions),
            "avg_budget_gini": avg(gini_values),
        }


def _gini(values: list[float]) -> float:
    """Gini coefficient — 0 = perfect equality, 1 = one agent has everything."""
    n = len(values)
    if n <= 1:
        return 0.0
    sorted_vals = sorted(max(0.0, v) for v in values)
    total = sum(sorted_vals)
    if total == 0:
        return 0.0
    cum = 0.0
    for i, v in enumerate(sorted_vals):
        cum += (2 * (i + 1) - n - 1) * v
    return cum / (n * total)
