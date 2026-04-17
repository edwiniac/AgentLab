"""Hierarchy-specific eval metrics."""
from __future__ import annotations

import re
from typing import Any

from core.topology import RunResult


class HierarchyMetricsPlugin:
    """
    Native metrics for the Hierarchy topology.

    generic_metrics handles latency, cost, success rate.
    This plugin adds: F1, hallucination rate, revision stats.
    """

    def __init__(self, ground_truth_facts: dict[str, list[str]] | None = None) -> None:
        # ground_truth_facts: {problem_id: [fact1, fact2, ...]}
        self._ground_truth = ground_truth_facts or {}

    def compute(self, results: list[RunResult]) -> dict:
        if not results:
            return {}

        revision_counts = [
            r.topology_metrics.get("revision_count", 0) for r in results
        ]
        kill_fees = [
            r.topology_metrics.get("kill_fee_count", 0) for r in results
        ]
        fc_pass_rates = [
            r.topology_metrics.get("fact_check_pass_rate")
            for r in results
            if r.topology_metrics.get("fact_check_pass_rate") is not None
        ]

        metrics: dict[str, Any] = {
            "avg_revision_count":       sum(revision_counts) / len(revision_counts),
            "max_revision_count":       max(revision_counts),
            "kill_fee_rate":            sum(1 for k in kill_fees if k > 0) / len(kill_fees),
            "avg_fact_check_pass_rate": (sum(fc_pass_rates) / len(fc_pass_rates)) if fc_pass_rates else None,
        }

        # F1 score if ground truth is available
        f1_scores = []
        for r in results:
            if r.problem_id in self._ground_truth and r.output:
                facts = self._ground_truth[r.problem_id]
                f1 = _compute_f1(str(r.output), facts)
                f1_scores.append(f1)
        if f1_scores:
            metrics["avg_f1"] = sum(f1_scores) / len(f1_scores)
            metrics["min_f1"] = min(f1_scores)

        return metrics


def _compute_f1(report_text: str, ground_truth_facts: list[str]) -> float:
    """
    Soft F1: for each ground-truth fact, check if key terms appear in the report.
    This is a proxy metric — a proper F1 would need an NLI model.
    """
    if not ground_truth_facts:
        return 1.0

    report_lower = report_text.lower()
    hits = 0
    for fact in ground_truth_facts:
        keywords = [w for w in re.findall(r"\b\w{4,}\b", fact.lower()) if w not in _STOP_WORDS]
        if not keywords:
            continue
        matched = sum(1 for kw in keywords if kw in report_lower)
        if matched / len(keywords) >= 0.5:
            hits += 1

    precision = hits / len(ground_truth_facts) if ground_truth_facts else 1.0
    recall    = hits / len(ground_truth_facts) if ground_truth_facts else 1.0
    if precision + recall == 0:
        return 0.0
    return 2 * precision * recall / (precision + recall)


_STOP_WORDS = {
    "that", "this", "with", "from", "have", "been", "were", "they",
    "their", "there", "what", "when", "which", "will", "also", "into",
    "over", "after", "during", "about", "between",
}
