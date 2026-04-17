from __future__ import annotations

import asyncio
from typing import Any, AsyncIterator, Protocol, runtime_checkable


@runtime_checkable
class Environment(Protocol):
    """
    Shared mutable state for Blackboard and Swarm topologies.

    Blackboard: agents append propositions; subscribe() drives event-driven activation.
    Swarm:      agents append pheromone traces; write() is used by the background decay
                process (not agents). Swarm agents call read() to perceive local state.

    The distinction between append and write is intentional:
      append → immutable log (propositions, pheromone trails — never deleted in-run)
      write  → mutable slot (pheromone intensity after decay, consensus flag)
    """

    async def read(self, key: str) -> Any: ...
    async def append(self, key: str, entry: Any) -> None: ...
    async def write(self, key: str, value: Any) -> None: ...
    async def subscribe(self, key: str) -> AsyncIterator[Any]: ...
    async def snapshot(self) -> dict: ...


class InMemoryEnvironment:
    """
    Single-process in-memory environment. Used in tests and single-process
    topology runs. Swap for a Redis-backed implementation for multi-process.
    """

    def __init__(self) -> None:
        self._state: dict[str, Any] = {}
        self._logs: dict[str, list[Any]] = {}
        self._queues: dict[str, list[asyncio.Queue]] = {}
        self._lock = asyncio.Lock()

    async def read(self, key: str) -> Any:
        return self._state.get(key)

    async def append(self, key: str, entry: Any) -> None:
        async with self._lock:
            if key not in self._logs:
                self._logs[key] = []
            self._logs[key].append(entry)
            for q in self._queues.get(key, []):
                await q.put(entry)

    async def write(self, key: str, value: Any) -> None:
        async with self._lock:
            self._state[key] = value

    async def subscribe(self, key: str) -> AsyncIterator[Any]:  # type: ignore[override]
        q: asyncio.Queue = asyncio.Queue()
        async with self._lock:
            if key not in self._queues:
                self._queues[key] = []
            self._queues[key].append(q)
        try:
            while True:
                entry = await q.get()
                yield entry
        finally:
            async with self._lock:
                try:
                    self._queues[key].remove(q)
                except ValueError:
                    pass

    async def snapshot(self) -> dict:
        async with self._lock:
            return {
                "state": dict(self._state),
                "logs": {k: list(v) for k, v in self._logs.items()},
            }

    async def log_length(self, key: str) -> int:
        return len(self._logs.get(key, []))

    async def read_log(self, key: str) -> list[Any]:
        return list(self._logs.get(key, []))
