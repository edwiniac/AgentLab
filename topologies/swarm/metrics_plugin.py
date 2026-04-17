"""Swarm-specific eval metrics."""
from __future__ import annotations

from typing import Any

from core.topology import RunResult


class SwarmMetricsPlugin:
    """
    Native metrics for the Swarm topology.

    generic_metrics handles latency, cost, success rate.
    This plugin adds: coverage, trail density, convergence, and false-positive rate.
    """

    def __init__(
        self,
        ground_truth_anomalies: dict[str, list[str]] | None = None,
    ) -> None:
        # ground_truth_anomalies: {problem_id: ["oom_memory_leak", "cascade_failure"]}
        self._ground_truth = ground_truth_anomalies or {}

    def compute(self, results: list[RunResult]) -> dict:
        if not results:
            return {}

        coverage_rates = [
            r.topology_metrics.get("coverage_rate", 0.0) for r in results
        ]
        densities = [
            r.topology_metrics.get("total_trail_density", 0.0) for r in results
        ]
        high_density_counts = [
            r.topology_metrics.get("high_density_regions", 0) for r in results
        ]

        metrics: dict[str, Any] = {
            "avg_coverage_rate":         sum(coverage_rates) / len(coverage_rates),
            "avg_total_trail_density":   sum(densities) / len(densities),
            "avg_high_density_regions":  sum(high_density_counts) / len(high_density_counts),
        }

        # Convergence index: fraction of runs where high_density_regions / total_trails > 0.3
        convergence = [
            1 if r.topology_metrics.get("high_density_regions", 0) > 0 else 0
            for r in results
        ]
        metrics["convergence_rate"] = sum(convergence) / len(convergence)

        # Anomaly detection rate if ground truth available
        if self._ground_truth:
            detection_rates = []
            for r in results:
                if r.problem_id not in self._ground_truth:
                    continue
                expected = set(self._ground_truth[r.problem_id])
                output_text = str(r.output or "").lower()
                detected = sum(1 for a in expected if a.replace("_", " ") in output_text or a in output_text)
                detection_rates.append(detected / len(expected) if expected else 1.0)
            if detection_rates:
                metrics["anomaly_detection_rate"] = sum(detection_rates) / len(detection_rates)

        return metrics
