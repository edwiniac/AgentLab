"""
Priority preemption model — the new primitive for the Interrupt topology.

An InterruptQueue holds pending work items sorted by priority. When a higher-
priority item arrives, the current task is suspended (context saved), and the
new task runs. On completion the queue pops the next highest-priority item.

This is the software analogue of hardware interrupt handling:
  - Priority = interrupt level
  - Context save = snapshot of in-progress agent state
  - Context restore = re-verify environment before resuming
"""
from __future__ import annotations

import asyncio
import heapq
from dataclasses import dataclass, field
from typing import Any

PRIORITY_P1 = 1   # Critical — preempts everything
PRIORITY_P2 = 2   # High
PRIORITY_P3 = 3   # Medium
PRIORITY_P4 = 4   # Low


@dataclass
class WorkItem:
    priority: int
    task_id: str
    description: str
    payload: dict = field(default_factory=dict)

    def __lt__(self, other: "WorkItem") -> bool:
        return self.priority < other.priority   # lower number = higher priority


@dataclass
class SavedContext:
    """Snapshot of a suspended task. Stored so it can be resumed later."""
    work_item: WorkItem
    progress_notes: str = ""    # what the agent had completed before preemption
    interrupted_by: str = ""    # task_id that caused the preemption


class InterruptQueue:
    """
    Priority queue of work items. Thread-safe via asyncio.Lock.

    Debounce: identical task_id within DEBOUNCE_S seconds is silently dropped
    to prevent context-thrashing from repeated low-level alerts.
    """

    DEBOUNCE_S = 2.0

    def __init__(self) -> None:
        self._heap: list[WorkItem] = []
        self._lock = asyncio.Lock()
        self._seen_ids: dict[str, float] = {}    # task_id → last_enqueue_time

    async def push(self, item: WorkItem) -> bool:
        """Enqueue item. Returns False if debounced."""
        now = asyncio.get_event_loop().time()
        async with self._lock:
            last = self._seen_ids.get(item.task_id, 0.0)
            if now - last < self.DEBOUNCE_S:
                return False
            self._seen_ids[item.task_id] = now
            heapq.heappush(self._heap, item)
            return True

    async def peek_priority(self) -> int | None:
        """Return the priority of the next item without removing it."""
        async with self._lock:
            return self._heap[0].priority if self._heap else None

    async def pop(self) -> WorkItem | None:
        async with self._lock:
            return heapq.heappop(self._heap) if self._heap else None

    async def size(self) -> int:
        async with self._lock:
            return len(self._heap)

    def is_preempted_by(self, current_priority: int, incoming_priority: int) -> bool:
        """Returns True if incoming item should preempt current work."""
        return incoming_priority < current_priority   # lower = more urgent
