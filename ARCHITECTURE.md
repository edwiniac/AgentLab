# ARCHITECTURE.md — Relational Dynamics Lab

## Overview

This document proposes the `core/` abstraction layer. The central claim of the project — that coordination topology is a first-class design variable — must be falsifiable at the architecture level. That means each of the seven topologies must be substitutable without touching agent logic, model calls, or evaluation infrastructure.

The abstraction serves three masters simultaneously:

1. **Uniformity** — all seven topologies can be measured against the same generic harness.
2. **Distinctness** — the abstractions must not flatten topology-specific primitives. Market bidding, Swarm pheromone trails, and Interrupt preemption cannot be expressed as generic message-passing without losing what makes them distinct.
3. **Testability** — `core/` is the load-bearing wall. It has full unit test coverage before any topology code is written.

---

## Core Abstractions

### 1. `AgentDef` — What an agent *is*

An agent is a **role specification**, not a running process. It has no execution state. The topology decides when to invoke it, in what order, and with what context.

```python
# core/agent.py
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable

class ModelTier(Enum):
    FAST     = "fast"      # Groq Llama / Gemini Flash / Claude Haiku
                           # → high-frequency, low-stakes (Swarm scouts, Triage Nurse)
    STANDARD = "standard"  # GPT-4o-mini / Gemini 1.5 Pro / Claude Sonnet
                           # → main development work, reporters, contractors
    DEEP     = "deep"      # GPT-4o / Claude Opus
                           # → architectural decisions, judges, masters

@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    input_schema: dict          # JSON Schema
    handler: Callable[..., Any]

@dataclass(frozen=True)
class AgentDef:
    role: str                           # e.g. "editor", "prosecutor", "bid_coordinator"
    system_prompt: str
    model_tier: ModelTier
    tools: tuple[Tool, ...] = ()
    metadata: dict = field(default_factory=dict)
    # metadata carries topology-specific knobs:
    #   max_retries (Hierarchy, Master–Apprentice)
    #   initial_budget (Market)
    #   priority_level (Interrupt)
    #   prompt_compression_interval (Master–Apprentice)
```

**Tradeoff accepted**: `AgentDef` is frozen (immutable). This means Master–Apprentice's prompt evolution must be *explicit* — the topology creates a **new** `AgentDef` each time the Apprentice's prompt updates. Rejected alternative: mutable agent with `update_prompt()`. Mutable agents would create hidden state in Swarm and Blackboard concurrent contexts, which would silently violate the determinism commitment.

---

### 2. `Message` — The unit of inter-agent communication

Used by Hierarchy, Adversarial, Master–Apprentice, Market, and Interrupt. **Not used by Swarm** (see §Strain Analysis).

```python
# core/message.py
import uuid, time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

class MessagePriority(Enum):
    LOW      = 0
    NORMAL   = 1
    HIGH     = 2
    CRITICAL = 3   # Interrupt topology only

@dataclass
class Message:
    id: str                  = field(default_factory=lambda: str(uuid.uuid4()))
    sender_role: str         = ""
    recipient_role: str|None = None   # None = broadcast / environment write
    content: Any             = None
    priority: MessagePriority = MessagePriority.NORMAL
    timestamp: float         = field(default_factory=time.time)
    thread_id: str|None      = None   # Conversation chain tracking
    metadata: dict           = field(default_factory=dict)
```

**Note on Adversarial**: `recipient_role` must always be `"judge"`. The Adversarial topology enforces this at runtime — any message with `recipient_role != "judge"` from Prosecutor or Defense raises `TopologyViolation`. Agents cannot address each other directly; this is not a convention, it is an invariant.

---

### 3. `Environment` — Shared state for Blackboard and Swarm

```python
# core/environment.py
from typing import Protocol, Any, AsyncIterator

class Environment(Protocol):
    """
    Append-only shared state store. The topology decides which agents may
    read and write to which keys.

    Used by:
      - Blackboard: agents append propositions; subscribe() drives event activation.
      - Swarm: agents append pheromone traces; write() is used by the decay process.
    """

    async def read(self, key: str) -> Any:
        """Current value at key. Returns None if absent."""
        ...

    async def append(self, key: str, entry: Any) -> None:
        """Append entry to a log at key. Immutable — existing entries are never modified."""
        ...

    async def write(self, key: str, value: Any) -> None:
        """
        Set key to value. Used sparingly:
          - Swarm: pheromone decay updates (background task, not agent)
          - Blackboard: consensus flag when quorum reached
        Overwrites are intentional and logged.
        """
        ...

    async def subscribe(self, key: str) -> AsyncIterator[Any]:
        """
        Yield entries as they are appended to key.
        Blackboard agents block on this to avoid polling (bystander-effect prevention).
        """
        ...

    async def snapshot(self) -> dict:
        """Full state dump. For eval logging, determinism replay, and test assertions."""
        ...
```

**Swarm vs. Blackboard distinction**: Pheromone trails encode *where agents have been* (positional, spatial). Blackboard propositions encode *what agents have concluded* (logical, semantic). These are not isomorphic despite sharing the same protocol. The protocol is intentionally narrow — the distinction lives in the topology implementations, not the interface.

**Concrete implementation**: `InMemoryEnvironment` ships with `core/` for tests and single-process topologies. A Redis-backed implementation is out-of-scope until concurrent multi-process topologies are needed (flag this if it becomes blocking).

---

### 4. `Problem` — A topology-agnostic task description

```python
# core/topology.py (partial)
from dataclasses import dataclass, field

@dataclass
class Problem:
    id: str
    type: str                               # "incident", "pr_review", "ticket_routing", …
    payload: dict                           # Type-specific content
    meridian_context: dict = field(default_factory=dict)  # Relevant Meridian substrate data
    seed: int|None = None                   # Fix for determinism
```

---

### 5. `RunResult` — What a topology produces

```python
@dataclass
class RunResult:
    run_id: str
    topology: str
    problem_id: str
    success: bool
    output: Any                             # Topology-specific final artifact
    cost_usd: float
    tokens_used: int
    messages: list[Message]                 # All inter-agent messages.
                                            # For Swarm: environment event log (see §Strain).
    wall_time_s: float
    topology_metrics: dict = field(default_factory=dict)   # Per-topology plugin output
    model_versions_used: dict[str, str] = field(default_factory=dict)  # role → model_id
    error: str|None = None
```

---

### 6. `Topology` — The coordination contract

```python
from typing import Protocol

class Topology(Protocol):
    """
    Each of the seven topologies implements this. The protocol enforces only the
    public interface — topologies have full freedom to implement their internal
    coordination contract.
    """
    name: str
    agents: list[AgentDef]

    async def run(
        self,
        problem: Problem,
        runtime: "AgentRuntime",
        cost_guard: "CostGuard",
    ) -> RunResult:
        """
        Execute the topology against a problem.
        Must honor cost_guard (raises CostCeilingExceeded if ceiling hit).
        Must log all model calls to runtime for eval.
        """
        ...
```

This is intentionally minimal. The thesis is that what differs *between* topologies is their coordination logic, not their interface.

---

## Model Router

Translates `ModelTier` + runtime availability into a concrete (provider, model_id) pair.

```python
# core/router.py
from dataclasses import dataclass, field

PROVIDER_PRIORITY = ["openai", "anthropic", "gemini", "groq"]

DEFAULT_TIER_MAP = {
    ModelTier.FAST: {
        "groq":      "llama-3.1-70b-versatile",
        "gemini":    "gemini-1.5-flash",
        "anthropic": "claude-haiku-4-5-20251001",
        "openai":    "gpt-4o-mini",
    },
    ModelTier.STANDARD: {
        "anthropic": "claude-sonnet-4-6",
        "openai":    "gpt-4o-mini",
        "gemini":    "gemini-1.5-pro",
        "groq":      "llama-3.1-70b-versatile",
    },
    ModelTier.DEEP: {
        "anthropic": "claude-opus-4-7",
        "openai":    "gpt-4o",
        "gemini":    "gemini-1.5-pro",
        "groq":      "llama-3.1-70b-versatile",   # degraded fallback — logged at WARN
    },
}

@dataclass
class ModelRouter:
    available_providers: list[str]          # Set at startup by API key presence
    tier_map: dict = field(default_factory=lambda: DEFAULT_TIER_MAP)

    def resolve(self, tier: ModelTier) -> tuple[str, str]:
        """Returns (provider, model_id). Falls back gracefully, logs degradation."""
        for provider in PROVIDER_PRIORITY:
            if provider in self.available_providers:
                if provider in self.tier_map.get(tier, {}):
                    return provider, self.tier_map[tier][provider]
        raise RuntimeError(f"No available provider for tier {tier}")

    @classmethod
    def from_env(cls) -> "ModelRouter":
        """Auto-detect available providers from environment variables."""
        import os
        available = []
        if os.getenv("OPENAI_API_KEY"):    available.append("openai")
        if os.getenv("ANTHROPIC_API_KEY"): available.append("anthropic")
        if os.getenv("GEMINI_API_KEY"):    available.append("gemini")
        if os.getenv("GROQ_API_KEY"):      available.append("groq")
        return cls(available_providers=available)
```

**Degradation contract**: When the router falls back to a provider below the preferred tier capability, it logs `WARN: requested DEEP, using groq/llama-3.1-70b-versatile (degraded)`. `RunResult.model_versions_used` captures the actual model used per role so degradation is visible in eval queries.

---

## AgentRuntime — LLM calls and tool execution

```python
# core/runtime.py
from dataclasses import dataclass, field

@dataclass
class ExecutionContext:
    messages: list[Message]             # Conversation history / task input
    environment: "Environment|None"     # Populated for Swarm/Blackboard; None for others
    extra: dict = field(default_factory=dict)
    # extra carries topology-specific runtime state:
    #   {"priority": 3}              (Interrupt)
    #   {"bid_budget": 150.0}        (Market)
    #   {"iteration": 4}             (Master–Apprentice)

@dataclass
class AgentOutput:
    message: Message
    tool_calls_made: list[dict]
    tokens_in: int
    tokens_out: int
    cost_usd: float
    model_id: str

class AgentRuntime:
    """
    Executes a single agent turn. Topology-agnostic — knows nothing about
    coordination logic. Handles: model dispatch, tool execution, cost tracking,
    and call logging.
    """

    def __init__(self, router: ModelRouter, cost_guard: "CostGuard"):
        self.router = router
        self.cost_guard = cost_guard
        self._call_log: list[dict] = []   # Full input/output log for determinism

    async def execute(
        self,
        agent: AgentDef,
        context: ExecutionContext,
    ) -> AgentOutput:
        """
        Calls LLM, executes tool calls, returns final response.
        Raises CostCeilingExceeded if cost_guard trips.
        """
        provider, model_id = self.router.resolve(agent.model_tier)
        # … dispatch to provider client, handle tool call loop …
        # … self.cost_guard.charge(cost) after each LLM response …
        # … self._call_log.append({model, input, output, cost, timestamp}) …
        ...
```

---

## CostGuard

```python
# core/cost.py

class CostCeilingExceeded(Exception):
    pass

class CostGuard:
    def __init__(self, ceiling_usd: float = 1.00):
        self._ceiling = ceiling_usd
        self._spent = 0.0

    def charge(self, amount: float) -> None:
        self._spent += amount
        if self._spent > self._ceiling:
            raise CostCeilingExceeded(
                f"Run exceeded ${self._ceiling:.2f} ceiling "
                f"(spent ${self._spent:.4f})"
            )

    @property
    def spent(self) -> float:
        return self._spent

    @property
    def remaining(self) -> float:
        return max(0.0, self._ceiling - self._spent)
```

Every topology's `run()` method receives a `CostGuard` and must not bypass it.

---

## Eval Harness

```python
# core/eval/harness.py
class EvalHarness:
    def __init__(self, store: "ResultStore"):
        self.store = store

    async def run_topology(
        self,
        topology: Topology,
        problems: list[Problem],
        cost_ceiling: float = 1.00,
    ) -> list[RunResult]:
        results = []
        for problem in problems:
            cost_guard = CostGuard(ceiling_usd=cost_ceiling)
            runtime = AgentRuntime(router=ModelRouter.from_env(), cost_guard=cost_guard)
            result = await topology.run(problem, runtime, cost_guard)
            await self.store.save(result)
            results.append(result)
        return results

# core/eval/metrics.py
def generic_metrics(results: list[RunResult]) -> dict:
    n = len(results)
    latencies = sorted(r.wall_time_s for r in results)
    return {
        "task_success_rate":  sum(r.success for r in results) / n,
        "avg_latency_s":      sum(latencies) / n,
        "p95_latency_s":      latencies[int(0.95 * n)] if n > 1 else latencies[0],
        "total_cost_usd":     sum(r.cost_usd for r in results),
        "avg_tokens":         sum(r.tokens_used for r in results) / n,
        "avg_messages":       sum(len(r.messages) for r in results) / n,
    }

class TopologyMetricsPlugin(Protocol):
    """Each topology implements this to add native metrics to eval output."""
    def compute(self, results: list[RunResult]) -> dict: ...

# core/eval/store.py  — SQLite
class ResultStore:
    def __init__(self, db_path: str = "results.db"): ...
    async def save(self, result: RunResult) -> None: ...
    async def query(self, topology: str|None = None, ...) -> list[RunResult]: ...
    async def compare_topologies(self, a: str, b: str) -> dict: ...
```

Cross-topology comparison is a single call to `store.compare_topologies("hierarchy", "swarm")`.

---

## Where the Abstractions Strain

### Swarm / Stigmergy

**The problem**: Swarm agents have no senders and no recipients. A `Message` with `sender_role` and `recipient_role` does not just add overhead — it *misrepresents* the coordination and invites "hierarchy-in-disguise" through a message-passing veneer.

**The resolution**: `RunResult.messages` is reinterpreted for Swarm as an **environment event log**. Every `append()` or `write()` call becomes a `Message(sender_role=agent_role, recipient_role=None, content={"key": k, "value": v, "op": "append"})`. This lets the generic eval harness count "inter-agent events" consistently without claiming message-passing semantics. The distinction is documented in `topologies/swarm/SPEC.md`.

**Pheromone decay**: Decay requires a background task that modifies environment state without being "an agent." This task is topology-internal and not exposed through the `Topology` protocol. This is the correct boundary: the protocol governs the public coordination contract; internal mechanics are the topology's private concern.

**Residual strain**: The `Environment.subscribe()` method is `AsyncIterator`-based, which works naturally in Python asyncio. Swarm agents poll their local neighborhood by calling `read()`, not by subscribing — they are not event-driven. This is fine and correct: Swarm agents are autonomous rovers, not reactive listeners.

---

### Interrupt / Preemption

**The problem**: `AgentRuntime.execute()` is a coroutine that runs to completion. Preemption requires cancelling an in-flight execution and restoring its state later. Python's asyncio supports task cancellation but not mid-coroutine restart.

**The resolution**: `InterruptTopology` wraps each execution in a `TaskWrapper`:

```python
# topologies/interrupt/scheduler.py
class TaskWrapper:
    def __init__(self, agent: AgentDef, context: ExecutionContext, priority: int):
        self.agent = agent
        self.priority = priority
        self._context = context
        self._task: asyncio.Task|None = None
        self._checkpoint: ExecutionContext|None = None

    async def start(self, runtime: AgentRuntime) -> None:
        self._task = asyncio.create_task(runtime.execute(self.agent, self._context))

    async def pause(self) -> None:
        """Save context, cancel in-flight task."""
        if self._task and not self._task.done():
            self._checkpoint = self._context   # Coarse save
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass

    async def resume(self, runtime: AgentRuntime) -> AgentOutput:
        """Restart from checkpoint. Re-verify environment freshness before proceeding."""
        assert self._checkpoint is not None, "Cannot resume: no checkpoint"
        return await runtime.execute(self.agent, self._checkpoint)
```

**What this is and is not**: This implements "context save/restore" semantics, not "program counter save/restore." The agent does not resume mid-sentence — it restarts its turn from the saved conversation context. This is honestly documented in `topologies/interrupt/SPEC.md` under Failure Modes. A true hardware-interrupt analogue would require custom coroutine introspection; the fidelity cost of that approach is not worth it for this thesis.

**Debounce**: A `Debouncer` wrapper rate-limits the `InterruptTopology.interrupt()` method to prevent alert storms from thrashing the scheduler. The debounce window is configurable (default: 5 seconds).

---

## Directory Layout

```
core/
├── __init__.py
├── agent.py            # AgentDef, Tool, ModelTier
├── message.py          # Message, MessagePriority
├── environment.py      # Environment protocol + InMemoryEnvironment implementation
├── topology.py         # Topology protocol, Problem, RunResult
├── runtime.py          # AgentRuntime, ExecutionContext, AgentOutput
├── router.py           # ModelRouter, provider fallback, from_env()
├── cost.py             # CostGuard, CostCeilingExceeded
├── eval/
│   ├── __init__.py
│   ├── harness.py      # EvalHarness
│   ├── metrics.py      # generic_metrics, TopologyMetricsPlugin
│   └── store.py        # ResultStore (SQLite-backed)
└── tests/
    ├── test_agent.py
    ├── test_message.py
    ├── test_environment.py
    ├── test_runtime.py
    ├── test_router.py
    ├── test_cost.py
    └── test_eval_harness.py

meridian/
├── __init__.py
├── models.py           # Alert, Incident, PR, Ticket, ThreatIntel dataclasses
├── substrate.py        # MeridianSubstrate — loads seeds, serves data
└── seeds/
    ├── alerts.yaml
    ├── incidents.yaml
    ├── prs.yaml
    ├── tickets.yaml
    ├── threat_intel.yaml
    └── runbooks/
        └── *.md

topologies/
├── hierarchy/
│   ├── topology.py
│   ├── agents.py
│   ├── metrics_plugin.py
│   ├── SPEC.md
│   └── tests/
├── swarm/
│   ├── topology.py
│   ├── agents.py
│   ├── environment_ext.py   # Pheromone-aware Environment wrapper
│   ├── decay.py
│   ├── metrics_plugin.py
│   ├── SPEC.md
│   └── tests/
├── adversarial/     …
├── market/          …
├── blackboard/      …
├── interrupt/
│   ├── topology.py
│   ├── scheduler.py      # TaskWrapper + priority queue
│   ├── debouncer.py
│   …
└── master_apprentice/ …

flagship/
└── demo.py               # Layered incident walkthrough (all 7 topologies)
```

---

## Implementation Sequence

Per CLAUDE.md:

1. **Build `core/` with full tests** — no topology code until `core/tests/` all pass.
2. **Build Meridian substrate** — hand-authored seed data, `MeridianSubstrate` class.
3. **Stress-test via Hierarchy + Swarm** — implement both against `core/`. If Swarm forces changes to `core/`, make them and re-run all tests.
4. **Then:** Adversarial → Market → Blackboard → Interrupt → Master–Apprentice.
5. **Flagship last.**

---

## Decisions Made and Alternatives Rejected

| Decision | Alternative Rejected | Reason |
|---|---|---|
| AgentDef frozen (immutable) | Mutable agent with `update_prompt()` | Hidden state in concurrent Swarm/Blackboard |
| Environment Protocol (not MessageBus for Swarm) | Unified MessageBus for all topologies | Would misrepresent Swarm as message-passing |
| TaskWrapper coarse preemption | Custom coroutine introspection for true PC save/restore | Excessive complexity for marginal fidelity |
| SQLite results store | Postgres / flat files | Simple, local, zero infra, one query for cross-topology compare |
| Pheromone trails via `append()` | Dedicated pheromone array type | Unnecessary new type when append-only log semantics fit perfectly |
| InMemoryEnvironment as default impl | Redis from the start | Premature infrastructure; swap is behind an interface |
