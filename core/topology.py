from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Protocol, runtime_checkable

from core.agent import AgentDef

if TYPE_CHECKING:
    from core.cost import CostGuard
    from core.runtime import AgentRuntime


@dataclass
class Problem:
    """A topology-agnostic task description drawn from the Meridian substrate."""

    id: str
    type: str                                       # "incident", "pr_review", "ticket_routing", …
    payload: dict                                   # Type-specific content
    meridian_context: dict = field(default_factory=dict)  # Relevant Meridian data injected at run time
    seed: int | None = None                         # Fix for determinism; None = non-deterministic


@dataclass
class RunResult:
    """Everything a topology produced from a single Problem execution."""

    run_id: str
    topology: str
    problem_id: str
    success: bool
    output: Any                                     # Topology-specific artifact (article, verdict, …)
    cost_usd: float
    tokens_used: int
    messages: list                                  # list[Message] — or env event log for Swarm
    wall_time_s: float
    topology_metrics: dict = field(default_factory=dict)   # Per-topology plugin output
    model_versions_used: dict[str, str] = field(default_factory=dict)  # role → model_id
    error: str | None = None


@runtime_checkable
class Topology(Protocol):
    """
    Each of the seven topologies implements this protocol.

    The protocol enforces only the public interface; topologies have full
    freedom to implement their internal coordination contract. The only
    invariants are:
      - cost_guard must be honored (CostCeilingExceeded propagates up)
      - all model calls go through runtime (for audit logging)
      - RunResult is always returned, even on partial failure
    """

    name: str
    agents: list[AgentDef]

    async def run(
        self,
        problem: Problem,
        runtime: "AgentRuntime",
        cost_guard: "CostGuard",
    ) -> RunResult: ...
