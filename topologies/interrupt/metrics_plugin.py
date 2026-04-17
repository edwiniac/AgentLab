"""Per-topology metrics plugin for the Interrupt-driven topology."""
from __future__ import annotations
from core.topology import RunResult


class InterruptMetricsPlugin:
    def compute(self, results: list[RunResult]) -> dict:
        if not results:
            return {}
        triaged, p1s, preemptions = [], [], []
        for r in results:
            m = r.topology_metrics or {}
            if m.get("alerts_triaged") is not None:
                triaged.append(float(m["alerts_triaged"]))
            if m.get("p1_alerts") is not None:
                p1s.append(float(m["p1_alerts"]))
            if m.get("preemptions") is not None:
                preemptions.append(float(m["preemptions"]))

        def avg(xs):
            return sum(xs) / len(xs) if xs else None

        return {
            "avg_alerts_triaged": avg(triaged),
            "avg_p1_alerts": avg(p1s),
            "avg_preemptions": avg(preemptions),
            "p1_response_rate": sum(1 for r in results if r.success and (r.topology_metrics or {}).get("p1_alerts", 0) > 0) / len(results),
        }
