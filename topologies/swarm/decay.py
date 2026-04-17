"""Background pheromone decay task for Swarm topology."""
from __future__ import annotations

import asyncio
import logging

from topologies.swarm.environment_ext import PheromoneEnvironment, TRAIL_KEY_PREFIX

log = logging.getLogger(__name__)


class DecayTask:
    """
    Background asyncio task that reduces pheromone trail scores over time.

    Decay model: exponential. Each tick multiplies every trail's score by (1 - decay_rate).
    Trails with score < 0.01 are considered evaporated (but remain in the log for audit).

    This prevents false-trail lock-in: early high-confidence trails that are later
    contradicted by null-traces from other scouts will fade, preventing runaway convergence.
    """

    def __init__(
        self,
        env: PheromoneEnvironment,
        tick_interval_s: float = 10.0,
        decay_rate: float = 0.15,
    ) -> None:
        self._env = env
        self._tick = tick_interval_s
        self._rate = decay_rate
        self._task: asyncio.Task | None = None
        self._running = False

    def start(self) -> None:
        if self._task is None or self._task.done():
            self._running = True
            self._task = asyncio.create_task(self._run(), name="pheromone-decay")

    def stop(self) -> None:
        self._running = False
        if self._task and not self._task.done():
            self._task.cancel()

    async def wait(self) -> None:
        if self._task:
            try:
                await self._task
            except asyncio.CancelledError:
                pass

    async def _run(self) -> None:
        while self._running:
            await asyncio.sleep(self._tick)
            if not self._running:
                break
            await self._decay_tick()

    async def _decay_tick(self) -> None:
        """Apply one decay step to all pheromone intensity state keys."""
        snap = await self._env.snapshot()
        for key, entries in snap["logs"].items():
            if not key.startswith(TRAIL_KEY_PREFIX):
                continue
            service = key[len(TRAIL_KEY_PREFIX):]
            intensity_key = f"{PheromoneEnvironment.INTENSITY_KEY_PREFIX}{service}"

            current_intensity = await self._env.read(intensity_key) or 0.0
            if current_intensity <= 0.0:
                # Compute from raw trail scores
                current_intensity = sum(
                    e.get("score", 0.0) for e in entries if isinstance(e, dict)
                )

            new_intensity = current_intensity * (1.0 - self._rate)
            await self._env.write(intensity_key, new_intensity)

            if current_intensity > 0.01 and new_intensity < 0.01:
                log.debug("Pheromone evaporated for service=%s", service)
