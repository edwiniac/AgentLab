# CLAUDE.md — Relational Dynamics Lab

## What this project is

A comparative lab for **agent relationship topologies**. Seven coordination patterns, one shared problem domain, one unified substrate. The thesis: *the relationship structure between agents is a first-class design variable, and different topologies are optimal for different task classes.* This repo proves that claim with working demos, not just essays.

It is also a **portfolio showcase**. Every topology must be runnable end-to-end with a polished CLI/TUI demo and a short README explaining what the viewer is looking at. Assume a reader with 3 minutes and a technical background.

## The seven topologies

Each is a distinct coordination primitive. They are implemented on a shared abstraction layer (see "Architectural commitments" below) so they can be swapped, composed, and measured against each other.

1. **Hierarchy** — Newsroom editorial chain. Strict top-down delegation, single gatekeeper, vertical-only communication. Source project: Automated OSINT Desk.
2. **Adversarial** — Tribunal. Agents are incentivized to defeat each other; they communicate only through a neutral judge. Source project: Infrastructure Hardening Tribunal.
3. **Blackboard** — Scientific peer council. No leader. Agents react asynchronously to a shared append-only state. Source project: Molecule Blackboard.
4. **Market** — Economic auction. Self-interested contractors bid virtual currency on tasks; power follows wealth and capability. Source project: Compute Marketplace.
5. **Interrupt-driven** — ER triage. Priority-based preemption with context save/restore, like hardware interrupts. Source project: SRE Triage Ward.
6. **Master–Apprentice** — Iterative mentorship with *intra-run prompt evolution*. The apprentice modifies its own system prompt based on feedback. Source project: Codebase Apprenticeship.
7. **Swarm / Stigmergy** — Decentralized indirect coordination. Agents don't send messages; they modify a shared environment, and other agents respond to the environmental trace. Think ant pheromones.

Two meta-patterns to watch for and resist:
- **Hierarchy-in-disguise.** Adversarial, Market, and Swarm are *not* just hierarchies with extra steps. If a topology's implementation collapses to "one agent tells others what to do," it has failed and must be redesigned.
- **Everything-is-a-graph.** LangGraph, AutoGen, and CrewAI all flatten coordination to message-passing graphs. That flattening is what we're refusing. The abstraction layer must preserve what makes each topology distinct.

## The flagship domain: Meridian

All seven topologies operate on the same fictional SaaS company: **Meridian**, a mid-size observability platform. Meridian generates:

- **Alerts** — CloudWatch/Datadog-style streams (synthetic).
- **Incidents** — ongoing and historical outages with post-mortems.
- **PRs** — IaC and application code changes.
- **Tickets** — customer support issues.
- **Threat intel feeds** — CVEs, social chatter, vendor advisories.
- **Internal docs** — runbooks, architectural specs, style guides.

All seven topologies consume from this shared data substrate. The capstone demo — the "layered flagship" — is a **single incident walkthrough** where every topology plays its natural role in sequence:

- **Interrupt-driven** handles the live P1 alert and triages.
- **Swarm** handles log-sea reconnaissance (thousands of log lines, no central coordinator, agents leave breadcrumbs on suspicious traces).
- **Adversarial** debates the proposed remediation.
- **Master–Apprentice** writes the fix in a language the apprentice is learning.
- **Blackboard** synthesizes the cross-system root-cause analysis.
- **Hierarchy** drafts the customer-facing incident report.
- **Market** routes the resulting follow-up tickets to specialist agents.

This flagship is the "wow" artifact. It ships last. Individual topology demos ship first.

## Architectural commitments

These are non-negotiable. If an implementation choice later pressures one of these, escalate — don't silently relax it.

1. **Topology code is framework-agnostic.** Each topology is implemented against an internal abstraction (`core/`) that hides the underlying framework. LangGraph, AutoGen, and custom asyncio may all appear under the hood, but topology logic never imports them directly. The abstraction is the research contribution; protect it.

2. **Agents are defined by role, not by model.** An agent is `{role, tools, system_prompt, model_tier}`. The `model_tier` resolves to a concrete model through a router. This lets us swap providers without touching topology code.

3. **Model router honors real constraints.** Available providers: OpenAI (paid), Gemini (free tier — treat as rate-limited), Groq (fast and cheap, great for high-frequency low-stakes roles like the Triage Nurse or Swarm workers). Every topology must be runnable without OpenAI if OpenAI is unavailable — fall back to Gemini/Groq with explicit degradation noted in logs.

4. **Two eval layers.** A **generic harness** measures every topology on: task success rate, wall-clock latency, total cost (USD), token count, agreement/convergence metrics, and number of inter-agent messages. **Per-topology plugins** add native metrics (F1 for Hierarchy, vulnerability catch rate for Adversarial, pathway validity for Blackboard, etc.). Results write to a shared SQLite results store so cross-topology comparison is one query away.

5. **Determinism where possible, honesty where not.** Fix seeds, log all model calls with full input/output, and record the exact model version used. When non-determinism is inherent (async races in Blackboard, bid timing in Market), log enough to reconstruct the run.

6. **Cost visibility is constant.** Every run emits a cost summary. No silent $20 experiments. A hard per-run cost ceiling (configurable, default $1.00) kills the run with a clear error.

## What goes wrong (institutional memory from the source projects)

Carry these forward — they are already-paid-for lessons:

- **Editor bottleneck** (Hierarchy): Summarization chains before context hits the top.
- **Fact-checker hallucination** (Hierarchy): Restrict verifier agents to structured outputs, never free prose.
- **Infinite revision loops** (Hierarchy, Master–Apprentice): Kill-fee / max-retry thresholds.
- **Judge recency bias** (Adversarial): Force structured side-by-side evaluation before conclusion.
- **Hallucinated evidence** (Adversarial): Exact-match verification against real source docs.
- **Gridlock** (Blackboard, Swarm): Global timeouts that surface best-partial-result.
- **Bystander effect** (Blackboard): Event-driven activation, not polling.
- **Market failure** (Market): Generalist of last resort.
- **Monopoly / kamikaze bidding** (Market): Taxation and confidence-gated bidding.
- **Context thrashing** (Interrupt): Debounce and rate-limit the interrupter.
- **State loss on resume** (Interrupt): Re-verify environment after unpause.
- **Prompt bloat** (Master–Apprentice): Periodic compression of learned rules.
- **Blind agreement** (Master–Apprentice): Force the apprentice to restate concepts before coding.

Every topology's SPEC.md must have a "Failure modes" section that explicitly addresses its inherited risks.

## What I want you to do first

Before writing any agent code, do these in order. Each is a real deliverable — not scaffolding to throw away.

1. **Read this file. Then write `ARCHITECTURE.md`.** Propose the `core/` abstraction layer in concrete Python interfaces. What is an Agent? A Topology? A Run? A Tool? A MessageBus (or lack thereof — Swarm doesn't have one)? Show your reasoning. Call out where the abstractions strain — especially around Swarm (environment-mediated) and Interrupt (preemption). Don't hide the hard parts.

2. **Write `TOPOLOGIES.md`.** One page per topology: the coordination contract, the minimum agent roster, the inherited failure modes, the native metrics, and — critically — one sentence on *why this topology is not reducible to any of the other six*. That last sentence is a forcing function to keep them distinct.

3. **Propose a worktree layout in `WORKTREES.md`.** You have latitude here. My prior: one worktree per topology for parallel development, plus a `main` worktree holding `core/`, the Meridian data substrate, the eval harness, and the flagship demo. But if you see a better structure given the abstraction goal, argue for it. Don't just split by concern — justify against the thesis.

4. **Build `core/` and the Meridian substrate first.** No topology code until the abstraction has been stress-tested by implementing *two* topologies against it — I'd suggest Hierarchy (easy, well-understood) and Swarm (the hardest, most likely to break the abstraction). If Swarm forces changes to `core/`, good — that's the abstraction earning its keep.

5. **Then build the rest, in this order:** Adversarial → Market → Blackboard → Interrupt → Master–Apprentice. Rationale: each introduces one new primitive (judge, economy, shared state, preemption, self-modification) on top of what's already built.

6. **Flagship last.** Only after all seven topologies pass their own eval plugins.

## Collaboration norms

- **Ask before you invent.** If a requirement is ambiguous (e.g., "what counts as agreement in Blackboard consensus?"), ask me. Don't silently pick an interpretation and bake it in — that's how abstractions rot.
- **Surface tradeoffs, don't hide them.** When you pick a library, a data format, a state model — tell me the alternative you rejected and why. I want to be able to second-guess the decisions that matter.
- **Keep commits topical.** One commit per conceptual change. I should be able to read the commit log as a narrative.
- **Tests are not optional for `core/`.** Topology-specific tests can be lighter. But the abstraction layer is the load-bearing wall — if it cracks, everything falls.
- **Writing quality counts.** This is a portfolio piece. READMEs, docstrings, and demo narration will be read by humans evaluating your author's taste. Write accordingly.

## What this project is not

- It is not a framework. I am not publishing a competitor to LangGraph. The abstraction exists to serve the comparative experiment, not to be adopted by strangers.
- It is not a benchmark paper. Metrics inform design; they are not the product.
- It is not seven disconnected demos. The Meridian substrate is the spine — break it and the thesis breaks.
- It is not a chat interface. No topology is "the user talks to the agents." The user configures a run, starts it, and reads the result.

## Open questions I haven't answered yet

Flag these back to me when they become blocking:

- How should Meridian data be generated? (Hand-authored seeds + LLM expansion? Fully synthetic? Scraped from public incident write-ups and anonymized?)
- Should the flagship demo be a CLI, a TUI (Textual), or a web UI? My weak prior: TUI — it reads as "serious tool" in a screen-recording.
- Is there value in a second flagship domain to prove the substrate is generalizable, or does that dilute the portfolio story?
- How much of the "intra-run learning" in Master–Apprentice should persist across runs? (Tempting, but scope creep.)

Don't answer these now. Flag them when you hit them.
