"""Per-topology metrics plugin for the Blackboard / Peer Council topology."""
from __future__ import annotations

from core.topology import RunResult


class BlackboardMetricsPlugin:
    def compute(self, results: list[RunResult]) -> dict:
        if not results:
            return {}

        propositions: list[float] = []
        domains: list[float] = []
        coverages: list[float] = []
        rounds: list[float] = []

        for r in results:
            m = r.topology_metrics or {}
            if m.get("propositions_total") is not None:
                propositions.append(float(m["propositions_total"]))
            if m.get("domains_represented") is not None:
                domains.append(float(m["domains_represented"]))
            if m.get("domain_coverage") is not None:
                coverages.append(float(m["domain_coverage"]))
            if m.get("rounds_run") is not None:
                rounds.append(float(m["rounds_run"]))

        def avg(xs: list[float]) -> float | None:
            return sum(xs) / len(xs) if xs else None

        return {
            "avg_propositions": avg(propositions),
            "avg_domains_represented": avg(domains),
            "avg_domain_coverage": avg(coverages),
            "avg_rounds_to_convergence": avg(rounds),
            "pathway_validity_rate": sum(1 for r in results if r.success) / len(results),
        }
