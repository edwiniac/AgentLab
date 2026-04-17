"""Per-topology metrics plugin for the Adversarial / Tribunal topology."""
from __future__ import annotations

from core.topology import RunResult


class AdversarialMetricsPlugin:
    """
    Native metrics:
      - verdict_distribution: {approve: N, reject: N, conditional: N, unknown: N}
      - avg_argument_rounds: mean rounds across all runs
      - avg_prosecution_strength / avg_defense_strength: mean judge scores
      - vulnerability_catch_rate: fraction of runs where a known CVE/vuln was
        cited in the prosecution key point (proxy for security coverage)
    """

    def __init__(self, known_vulns: dict[str, list[str]] | None = None) -> None:
        # known_vulns: {problem_id: [vuln_keyword, ...]}
        self._known_vulns = known_vulns or {}

    def compute(self, results: list[RunResult]) -> dict:
        if not results:
            return {}

        verdict_dist: dict[str, int] = {"approve": 0, "reject": 0, "conditional": 0, "unknown": 0}
        rounds: list[float] = []
        pro_strengths: list[float] = []
        def_strengths: list[float] = []
        vuln_caught = 0
        vuln_total = 0

        for r in results:
            m = r.topology_metrics or {}
            v = str(m.get("verdict", "unknown")).lower()
            verdict_dist[v if v in verdict_dist else "unknown"] += 1

            if m.get("argument_rounds") is not None:
                rounds.append(float(m["argument_rounds"]))

            if m.get("prosecution_strength") is not None:
                pro_strengths.append(float(m["prosecution_strength"]))
            if m.get("defense_strength") is not None:
                def_strengths.append(float(m["defense_strength"]))

            # Check if known vulnerabilities were caught
            vulns = self._known_vulns.get(r.problem_id, [])
            if vulns:
                vuln_total += 1
                key_point = str(m.get("prosecution_key_point", "")).lower()
                if any(v.lower() in key_point for v in vulns):
                    vuln_caught += 1

        return {
            "verdict_distribution": verdict_dist,
            "avg_argument_rounds": sum(rounds) / len(rounds) if rounds else None,
            "avg_prosecution_strength": sum(pro_strengths) / len(pro_strengths) if pro_strengths else None,
            "avg_defense_strength": sum(def_strengths) / len(def_strengths) if def_strengths else None,
            "vulnerability_catch_rate": vuln_caught / vuln_total if vuln_total > 0 else None,
        }
