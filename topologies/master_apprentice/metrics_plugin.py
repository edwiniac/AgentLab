"""Per-topology metrics plugin for the Master-Apprentice topology."""
from __future__ import annotations
from core.topology import RunResult


class MasterApprenticeMetricsPlugin:
    def compute(self, results: list[RunResult]) -> dict:
        if not results:
            return {}
        iters, rules, restated, compressions = [], [], [], []
        approved = 0
        for r in results:
            m = r.topology_metrics or {}
            if m.get("iterations_run") is not None:
                iters.append(float(m["iterations_run"]))
            if m.get("rules_added") is not None:
                rules.append(float(m["rules_added"]))
            if m.get("restatement_count") is not None:
                restated.append(float(m["restatement_count"]))
            if m.get("compressions") is not None:
                compressions.append(float(m["compressions"]))
            if m.get("approved_at_iteration") is not None:
                approved += 1

        def avg(xs):
            return sum(xs) / len(xs) if xs else None

        return {
            "avg_iterations": avg(iters),
            "avg_rules_added": avg(rules),
            "avg_restatements": avg(restated),
            "approval_rate": approved / len(results),
            "avg_compressions": avg(compressions),
        }
