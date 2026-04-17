# TOPOLOGIES.md — Relational Dynamics Lab

Seven distinct coordination primitives. Each section covers: the coordination contract, the minimum agent roster, inherited failure modes, native eval metrics, and the irreducibility argument — one sentence proving this topology cannot be collapsed into any of the other six.

---

## 1. Hierarchy — Newsroom Editorial Chain

**Source project**: Automated OSINT Desk

### Coordination Contract

Tasks enter at the top (Editor-in-Chief) and are delegated strictly downward. Information flows strictly upward. No lateral communication between agents at the same level. The Editor-in-Chief is the only agent who interfaces with the Problem layer and produces the final output. Every intermediate agent summarizes before passing up to prevent context overflow at the gatekeeper.

Cycle: **Editor delegates → Reporters research → Fact-checkers verify (structured output only) → Copy editors polish → Section Editor assembles → Editor-in-Chief publishes.**

Kill-fee rule: any stage that exceeds `max_retries` (default: 3) escalates to its parent with a `REVISION_FAILED` flag rather than looping forever.

### Minimum Agent Roster

| Role | Tier | Notes |
|------|------|-------|
| Editor-in-Chief | DEEP | Single gatekeeper; sees full context |
| Section Editor | STANDARD | One per beat; assembles sub-reports |
| Reporter | STANDARD | One per story thread |
| Fact-Checker | FAST | Structured output only — no free prose |
| Copy Editor | FAST | Grammar, style, length enforcement |

### Inherited Failure Modes

- **Editor bottleneck**: Summarize before any content reaches the Editor-in-Chief. Reporters never pass raw source material up — always a digest.
- **Fact-checker hallucination**: Fact-Checkers are restricted to structured output schemas (`{"claim": str, "verdict": "CONFIRMED"|"REFUTED"|"UNVERIFIABLE", "source_quote": str}`). Free prose responses are rejected.
- **Infinite revision loops**: Kill-fee threshold at `max_retries=3` per stage. Parent receives `REVISION_FAILED` and makes the final call.

### Native Metrics (`TopologyMetricsPlugin`)

- **F1 score** — published facts vs. ground-truth fact set (precision × recall)
- **Hallucination rate** — fact-checker verified-false claims / total claims published
- **Revision count** — average revision rounds per story stage
- **Latency to publish** — wall time from Problem ingestion to final RunResult
- **Gatekeeper load** — fraction of tokens consumed by Editor-in-Chief vs. total run

### Irreducibility

Hierarchy is irreducible because it is the only topology that enforces a **directed information asymmetry by design** — the Editor sees everything, the Reporter sees only their beat — making scope restriction a structural property of the coordination primitive, not a configuration choice any other topology can replicate.

---

## 2. Adversarial — Tribunal

**Source project**: Infrastructure Hardening Tribunal

### Coordination Contract

Two agents argue diametrically opposed positions on the same evidence. A neutral Judge receives all arguments through a fixed structured format. Prosecutor and Defense **never** communicate directly — any message not addressed to the Judge raises `TopologyViolation`. The Judge produces a structured verdict that requires citing both sides' best arguments before conclusion. This forces side-by-side evaluation and prevents recency bias.

Cycle: **Both sides receive evidence simultaneously → Prosecutor argues GUILTY/VULNERABLE → Defense argues INNOCENT/ACCEPTABLE-RISK → Both submit rebuttals → Judge renders structured verdict.**

### Minimum Agent Roster

| Role | Tier | Notes |
|------|------|-------|
| Prosecutor | STANDARD | Argues worst-case interpretation; no access to Defense reasoning |
| Defense | STANDARD | Argues best-case interpretation; no access to Prosecutor reasoning |
| Judge | DEEP | Structured verdict only; must cite both sides before conclusion |

Optionally: Expert Witness (FAST) — a read-only agent that either side may call to retrieve specific facts from Meridian substrate. Exact-match verification only; no synthesis.

### Inherited Failure Modes

- **Judge recency bias**: Verdict schema requires `{"prosecution_summary": …, "defense_summary": …, "verdict": …, "reasoning": …}` — both summaries before the verdict field. Ordering is enforced structurally.
- **Hallucinated evidence**: Any claim citing a specific source is verified by exact-match against the Meridian substrate before being admitted. Unverifiable claims are struck with `EVIDENCE_REJECTED`.
- **Sycophantic capitulation**: If one side's argument scores significantly higher on a rubric, the other side is not invited to concede — both sides always submit their maximum-effort case regardless of intermediate rulings.

### Native Metrics (`TopologyMetricsPlugin`)

- **Vulnerability catch rate** — vulnerabilities correctly flagged / total true vulnerabilities (per ground truth)
- **False positive rate** — valid configs flagged as vulnerable / total valid configs
- **Judge reasoning coherence** — does verdict reasoning logically follow from the summaries it cites? (Scored by a separate evaluator call)
- **Evidence admission rate** — admitted claims / total claims submitted

### Irreducibility

Adversarial is irreducible because it is the only topology that encodes **mandatory divergence** into its coordination primitive — agents are *required* to argue opposing positions, and convergence (agreement between Prosecutor and Defense) is a failure mode, not a success condition.

---

## 3. Blackboard — Scientific Peer Council

**Source project**: Molecule Blackboard

### Coordination Contract

A shared append-only board holds propositions. Any agent can read the full board and append new propositions. No agent "calls" another — activation is event-driven via `Environment.subscribe()`. An agent activates when new propositions relevant to its domain appear; it reads the board, reasons, and either appends new propositions or passes. Consensus is reached when no agent has appended in `T_idle` seconds (default: 30s). A global timeout surfaces the best-partial result.

The Arbiter agent activates only when two agents' propositions are directly contradictory. It does not direct — it resolves and appends a `CONFLICT_RESOLVED` proposition. There is no permanent authority; the Arbiter's activation is itself event-driven.

### Minimum Agent Roster

| Role | Tier | Notes |
|------|------|-------|
| Domain Expert × N | STANDARD | N = 3–5; each specializes in one Meridian data type |
| Synthesizer | DEEP | Activates when consensus propositions cover all dimensions; produces final output |
| Arbiter | DEEP | Activates only on detected contradiction; does not persist between activations |

### Inherited Failure Modes

- **Gridlock**: Global run timeout (configurable, default: 120s). On timeout, Synthesizer is force-activated with all current propositions and produces a `PARTIAL_CONSENSUS` output.
- **Bystander effect**: Agents activate via `subscribe()` on the board — they are interrupted by new content, not polling a state they may decide to ignore. Event-driven activation is enforced by the runtime.
- **Proposition flooding**: Each agent has a per-run write budget (default: 20 propositions). Prevents one overactive agent from dominating the board.

### Native Metrics (`TopologyMetricsPlugin`)

- **Proposition convergence rate** — new propositions per unit time (should decrease over run)
- **Conflict count** — Arbiter activations
- **Time to consensus** — seconds from Problem start to last proposition
- **Pathway validity** — for molecule problems: fraction of claimed reaction pathways that are chemically valid
- **Domain coverage** — fraction of Meridian data dimensions mentioned in the final output

### Irreducibility

Blackboard is irreducible because it is the only topology with **no coordination authority** — there is no agent who directs, assigns, or adjudicates by default; coordination emerges purely from agents reacting to shared state, making leaderlessness a structural property, not an emergent accident.

---

## 4. Market — Economic Auction

**Source project**: Compute Marketplace

### Coordination Contract

Tasks are posted as "jobs" with a reward amount. Contractor agents bid with a (price, confidence) pair. The Auctioneer selects the highest confidence-adjusted bid from a contractor who can cover their bid with current wealth. Contractors earn or lose virtual currency based on task outcomes: correct completion earns the reward; failure forfeits the bid. A Generalist of Last Resort bids on every uncontested job at minimum price, preventing market failure.

Anti-monopoly measures: progressive taxation on agent wealth above a threshold, and confidence-gating (agents may not bid above their measured accuracy rate for a given task type).

### Minimum Agent Roster

| Role | Tier | Notes |
|------|------|-------|
| Auctioneer | STANDARD | Stateless coordinator; runs bid selection algorithm |
| Specialist Contractor × N | FAST | Each specializes in one task type; starts with equal wealth |
| Generalist of Last Resort | STANDARD | Always bids; prevents orphaned tasks; earns less but never fails |

### Inherited Failure Modes

- **Market failure (orphaned jobs)**: Generalist of Last Resort bids on everything at minimum price. If it loses all its wealth, the Auctioneer re-capitalizes it (flagged in logs as `MARKET_RESCUE`).
- **Monopoly**: Progressive taxation kicks in above 3× median agent wealth. Excess currency is redistributed to the poorest agents.
- **Kamikaze bidding** (deliberately overbidding to bankrupt): Confidence-gated bidding — agents cannot bid above their historical accuracy for a task type. New agents start with a 50% confidence floor.
- **Starvation**: Specialist contractors that haven't won a job in K rounds receive a subsidy (configurable). Prevents specialists from being crowded out entirely.

### Native Metrics (`TopologyMetricsPlugin`)

- **Task allocation efficiency** — correct completions / total tasks posted
- **Wealth Gini coefficient** — monopoly indicator (target: below 0.6)
- **Specialist utilization rate** — fraction of tasks assigned to a relevant specialist vs. Generalist
- **Cost per successful task** — virtual currency spent / successful completions
- **Market rescue count** — Auctioneer-triggered re-capitalizations

### Irreducibility

Market is irreducible because it is the only topology that uses **economic self-interest** as the coordination primitive — agents have wealth, preferences, and risk models, and the coordination outcome emerges from rational self-interested behavior, a mechanism no other topology encodes.

---

## 5. Interrupt-driven — ER Triage Ward

**Source project**: SRE Triage Ward

### Coordination Contract

A Triage Nurse continuously monitors an alert stream and classifies incoming alerts as P1/P2/P3. The task scheduler maintains a priority queue. When a higher-priority alert arrives, the current task is preempted: its context is saved via `TaskWrapper.pause()` and the higher-priority work begins. On completion, the preempted task resumes from its checkpoint. A Debouncer rate-limits preemption requests to prevent alert storms from thrashing the scheduler.

Preemption semantics: context save/restore (not program counter save/restore — see `ARCHITECTURE.md §Strain`). The preempted agent restarts its turn from the saved conversation context; it does not resume mid-sentence.

### Minimum Agent Roster

| Role | Tier | Notes |
|------|------|-------|
| Triage Nurse | FAST | High-frequency; classifies alert priority |
| Incident Commander | STANDARD | P1 responder; coordinates remediation |
| Specialist Responder | STANDARD | One per system domain |
| Debouncer | Rule-based | No LLM; rate-limits preemption trigger |

### Inherited Failure Modes

- **Context thrashing**: Debouncer enforces a 5-second minimum between preemption events. Alert bursts within the window are batched into one re-priority event.
- **State loss on resume**: After `TaskWrapper.resume()`, the agent must re-verify the environment state before acting — it may have been preempted mid-diagnosis. A `STALE_CONTEXT` check is built into resume logic.
- **Priority inversion**: If a P3 task holds a resource needed by a P1 task, the P3 is immediately preempted regardless of debounce window.

### Native Metrics (`TopologyMetricsPlugin`)

- **Mean time to acknowledge (MTTA)** — per priority level (P1/P2/P3)
- **Preemption count** — total TaskWrapper.pause() calls
- **Context recovery success rate** — resumed tasks that completed correctly vs. total resumes
- **Alert resolution rate** — alerts closed / alerts received

### Irreducibility

Interrupt-driven is irreducible because it is the only topology where **temporal urgency can forcibly halt ongoing work** — preemption is not a policy choice or a scheduled yield, but a structural mechanic that changes which work is executing mid-run, something no other topology models.

---

## 6. Master–Apprentice — Iterative Mentorship

**Source project**: Codebase Apprenticeship

### Coordination Contract

The Master assigns a task to the Apprentice and provides a domain context. The Apprentice must restate the core concept before attempting the task (blind-agreement prevention). The Master critiques not just the output but the Apprentice's conceptual model — identifying *what* the Apprentice misunderstood, not just *what* was wrong. After each critique, the Apprentice **rewrites its own system prompt** to incorporate the lesson (creating a new `AgentDef` with the updated prompt). Every N iterations, the accumulated system prompt is compressed to prevent bloat. The Apprentice does not graduate — intra-run learning does not persist across runs (scope boundary; revisit if flagged as blocking).

### Minimum Agent Roster

| Role | Tier | Notes |
|------|------|-------|
| Master | DEEP | Evaluates both output quality and conceptual understanding |
| Apprentice | STANDARD | System prompt evolves; starts fresh each run |

### Inherited Failure Modes

- **Prompt bloat**: Every 5 iterations, a compression pass reduces the Apprentice's system prompt to its essential lessons, removing redundancy and examples. Prompt length is hard-capped at 4,000 tokens.
- **Blind agreement**: Apprentice must restate the concept in its own words before coding. If the restatement is incorrect, the Master corrects the concept before proceeding to implementation.
- **Infinite revision loops**: `max_retries=5` per task. If exceeded, the Master marks the task as `UNABLE_TO_LEARN` and moves to the next — not a run failure, but a data point for the learning curve metric.
- **Overfit to Master's style**: The Apprentice is periodically given a task with no Master feedback (a "solo" round) to verify generalization.

### Native Metrics (`TopologyMetricsPlugin`)

- **Learning curve** — task success rate over iterations (should improve)
- **Prompt entropy** — token count of Apprentice system prompt over iterations (bloat indicator)
- **Concept restatement accuracy** — correct restatements / total restatement attempts
- **Revision count** — average revision rounds per task
- **Solo round performance** — success rate on un-coached tasks (generalization test)

### Irreducibility

Master–Apprentice is irreducible because it is the only topology where **an agent modifies its own cognitive identity mid-run** — the Apprentice's system prompt (its instructions, its "self") changes as a consequence of in-run feedback, a form of self-modification no other topology encodes.

---

## 7. Swarm / Stigmergy — Decentralized Indirect Coordination

**Source project**: (New — no direct source project, inspired by ant colony optimization and Boids)

### Coordination Contract

No agent sends messages to any other agent. Agents perceive a shared environment, leave structured "pheromone trails" when they find something of interest, and follow trails left by others. Coordination emerges from reinforcement: many agents marking the same region causes trail density to increase, attracting more agents; dead ends decay and are eventually ignored.

A background Decay process reduces trail intensity over time (configurable half-life, default: 60s), preventing lock-in on stale findings. An Analyst agent activates when trail density in a region exceeds a threshold — this is the only "higher-level" reasoning, and it is event-triggered, not directed by any other agent.

Swarm agents have **no knowledge of other agents** — they only know their local environment region and the trails they can see. This distinguishes Swarm from Blackboard, where agents read the entire board.

### Minimum Agent Roster

| Role | Tier | Notes |
|------|------|-------|
| Scout × N | FAST | N = 10–50; each covers a region of the log/data space |
| Analyst | STANDARD | Activates on trail density threshold; synthesizes a finding cluster |
| Decay process | Rule-based | No LLM; exponential trail decay; runs as background asyncio task |

### Inherited Failure Modes

- **Gridlock** (no trails converge): Global timeout (default: 180s). Analyst is force-activated with all existing trails, producing a `PARTIAL_SWEEP` output with the highest-density regions identified.
- **Lock-in on false trail**: Pheromone decay prevents indefinite amplification of early (potentially wrong) findings. New Scout runs always include some random-walk agents to avoid monoculture.
- **Environment pollution**: Scouts that find nothing write a `NULL_TRACE` entry (not nothing — absence of evidence is data). Analyst filters `NULL_TRACE` from clustering.

### Native Metrics (`TopologyMetricsPlugin`)

- **Trail density distribution** — histogram of trail density across environment keys
- **False-positive trail rate** — high-density trails that did not correspond to actual anomalies (vs. ground truth)
- **Coverage rate** — fraction of log/data space explored by at least one Scout
- **Time to anomaly cluster** — seconds from run start to Analyst activation
- **Convergence index** — ratio of high-density regions to total active regions (1.0 = perfect convergence, 0.0 = uniform random walk)

### Irreducibility

Swarm is irreducible because it is the only topology where **there is no messaging layer at all** — agents coordinate exclusively through environmental modification, never knowing about each other, making indirect stigmergic coupling the coordination primitive in its purest form, something that cannot be approximated by any message-passing topology without reintroducing the direct coupling Swarm is designed to eliminate.

---

## Anti-Pattern Checklist

Before marking any topology implementation complete, verify:

### Hierarchy-in-disguise check
- [ ] Does any non-Hierarchy topology have one agent instructing others directly?
- [ ] In Adversarial: do Prosecutor and Defense ever address each other?
- [ ] In Market: does the Auctioneer assign work directly rather than through bid selection?
- [ ] In Swarm: do Scouts communicate with each other or with the Analyst directly?

If yes to any: the topology has failed and must be redesigned.

### Everything-is-a-graph check
- [ ] Does any topology's implementation reduce to "nodes pass messages along graph edges"?
- [ ] Does Blackboard look like a hub-and-spoke where the board is the hub?
- [ ] Does Swarm look like a message queue where trails are just messages?

If yes to any: the abstraction is leaking. The topology-specific coordination primitive must be recoverable from the implementation, not just claimed in the SPEC.
