"""
PheromoneEnvironment — Environment extension for Swarm topology.

Adds pheromone trail density tracking on top of InMemoryEnvironment.
Decay is handled by the background DecayTask (see decay.py), not here.
"""
from __future__ import annotations

import math
from typing import Any

from core.environment import InMemoryEnvironment

TRAIL_KEY_PREFIX = "trails:"


class PheromoneEnvironment(InMemoryEnvironment):
    """
    InMemoryEnvironment plus pheromone-aware helpers.

    Pheromone trails are stored as append-only logs under "trails:<service>" keys.
    Each entry: {"region": str, "anomaly_type": str|None, "evidence": str, "score": float}

    Decay: the DecayTask calls decay_trails() periodically to reduce trail intensities.
    New appends are not affected by decay (decay only modifies the "intensity" state key).
    """

    INTENSITY_KEY_PREFIX = "intensity:"

    async def get_trail_density(self, service: str) -> float:
        """Sum of scores for all trails on a service."""
        trails = await self.read_log(f"{TRAIL_KEY_PREFIX}{service}")
        return sum(t.get("score", 0.0) for t in trails if isinstance(t, dict))

    async def get_total_density(self) -> float:
        """Sum of scores across all trail keys."""
        snap = await self.snapshot()
        total = 0.0
        for key, entries in snap["logs"].items():
            if key.startswith(TRAIL_KEY_PREFIX):
                total += sum(
                    e.get("score", 0.0) for e in entries if isinstance(e, dict)
                )
        return total

    async def get_high_density_regions(self, threshold: float = 0.5) -> list[dict]:
        """Return all trail entries with score >= threshold, sorted by score desc."""
        snap = await self.snapshot()
        hot = []
        for key, entries in snap["logs"].items():
            if key.startswith(TRAIL_KEY_PREFIX):
                service = key[len(TRAIL_KEY_PREFIX):]
                for e in entries:
                    if isinstance(e, dict) and e.get("score", 0.0) >= threshold:
                        hot.append({"service": service, **e})
        hot.sort(key=lambda x: x.get("score", 0.0), reverse=True)
        return hot

    async def all_trail_services(self) -> list[str]:
        """All service keys that have trail entries."""
        snap = await self.snapshot()
        return [
            key[len(TRAIL_KEY_PREFIX):]
            for key in snap["logs"]
            if key.startswith(TRAIL_KEY_PREFIX)
        ]

    async def trail_summary(self) -> str:
        """Human-readable summary of all trails — for Analyst agent input."""
        snap = await self.snapshot()
        lines = []
        for key, entries in sorted(snap["logs"].items()):
            if not key.startswith(TRAIL_KEY_PREFIX):
                continue
            service = key[len(TRAIL_KEY_PREFIX):]
            high = [e for e in entries if isinstance(e, dict) and e.get("score", 0.0) >= 0.5]
            all_entries = [e for e in entries if isinstance(e, dict)]
            lines.append(f"\n=== {service} ({len(high)}/{len(all_entries)} high-score trails) ===")
            for e in sorted(all_entries, key=lambda x: x.get("score", 0.0), reverse=True)[:10]:
                score = e.get("score", 0.0)
                region = e.get("region", "?")
                anomaly = e.get("anomaly_type") or "null_trace"
                evidence = (e.get("evidence") or "")[:120]
                lines.append(f"  [{score:.2f}] {region} | {anomaly}: {evidence}")
        return "\n".join(lines) if lines else "No trails recorded."

    async def coverage_rate(self, total_regions: int) -> float:
        """Fraction of regions that were explored (have any trail entry, even null)."""
        if total_regions == 0:
            return 0.0
        snap = await self.snapshot()
        explored_regions: set[str] = set()
        for key, entries in snap["logs"].items():
            if key.startswith(TRAIL_KEY_PREFIX):
                for e in entries:
                    if isinstance(e, dict) and "region" in e:
                        explored_regions.add(e["region"])
        return len(explored_regions) / total_regions
