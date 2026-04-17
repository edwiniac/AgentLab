# AgentLab — Relational Dynamics Lab

A comparative study proving that **agent coordination topology is a first-class design variable**.
Seven distinct multi-agent coordination patterns. One shared problem domain. One thesis.

---

## The thesis

Different agent *relationship structures* produce fundamentally different system behaviours.
Hierarchy, Swarm, Adversarial, Market, Blackboard, Interrupt-driven, and Master–Apprentice
are not architectural flavours — they are distinct coordination contracts with different
strengths, failure modes, and optimal problem classes.

This repo proves that claim with working demos, not essays.

---

## The demo

A single Meridian P1 incident — an API Gateway OOM kill cascading into auth-service failure —
is handled by all seven topologies in sequence, each playing the role it was built for.

| Step | Topology | Role in this incident | The coordination contract |
|------|-----------|-----------------------|---------------------------|
| 1 | **Interrupt-driven** | ER Triage | Priority preemption. Urgency overrides in-progress work. Context is saved and restored — like a CPU interrupt handler. |
| 2 | **Swarm / Stigmergy** | Log Reconnaissance | No direct messages. Agents leave pheromone trails on suspicious log segments; density triggers analysis. |
| 3 | **Adversarial** | Remediation Debate | Prosecution and defence never communicate directly — only through a judge who must score both sides before ruling. |
| 4 | **Master–Apprentice** | Write the Fix | The apprentice rewrites its own system prompt based on feedback. Rules accumulate within the run. |
| 5 | **Blackboard** | Root Cause Synthesis | No leader. Agents post findings to shared append-only state. Synthesis fires when the board converges. |
| 6 | **Hierarchy** | Incident Report | Strict top-down editorial chain. Single gatekeeper with veto power. Vertical communication only. |
| 7 | **Market / Auction** | Ticket Routing | Agents bid virtual currency for tasks. The auction discovers the best specialist. |

---

## Running it

```bash
# Install
pip install -e ".[dev]"

# Demo mode (no API keys needed — pre-scripted responses)
uvicorn flagship.app:app --port 8000

# Live mode (real inference)
cp .env.example .env   # fill in your keys
DEMO_MODE=false uvicorn flagship.app:app --port 8000
```

Open `http://localhost:8000`.

- **Page 01 — The Company**: the fictional Meridian domain and the incident that drives the demo
- **Page 02 — The Topologies**: interactive deep-dive on each pattern with communication diagrams
- **Page 03 — The Run**: watch all seven topologies execute live with streaming agent messages

---

## Architecture

```
core/           Framework-agnostic abstraction layer
  agents.py       AgentDef, ModelTier, Tool
  runtime.py      AgentRuntime, MockAdapterFactory
  router.py       ModelRouter (OpenAI → Groq → Gemini fallback chain)
  cost.py         CostGuard (hard per-run ceiling, default $1.00)
  harness.py      Generic eval harness (cost, latency, tokens, messages)
  result_store.py SQLite results store — cross-topology comparison in one query

meridian/       Shared problem domain (synthetic Meridian SaaS platform)
  substrate.py    Incidents, alerts, PRs, tickets, runbooks, threat intel
  data/           Seed YAML files

topologies/     Seven topology implementations
  interrupt/      InterruptQueue, priority preemption, debounce
  swarm/          PheromoneEnvironment, decay, scout/analyst split
  adversarial/    Tribunal structure, render_verdict anti-bias tool
  master_apprentice/ PromptEvolutionState, intra-run rule accumulation
  blackboard/     Blackboard, convergence threshold, append-only propositions
  hierarchy/      Editorial chain, fact-checker, kill-fee threshold
  market/         BidRecord, auction scoring, Gini coefficient guard

flagship/       Web demo (FastAPI + SSE + vanilla JS SPA)
  app.py          Three routes: /, /api/incidents, /api/stream/{id}
  orchestrator.py Drives all 7 topologies in sequence, streams SSE events
  static/         index.html, style.css, app.js
```

**Key invariants enforced by tests:**
- Swarm: no agent-to-agent messages (`recipient_role` is always `None`)
- Adversarial: no direct prosecution↔defence messages
- Blackboard: all KS messages addressed to `"blackboard"` only
- Market: Gini coefficient monitored; TAX_RATE=5% prevents monopoly
- All runs: hard cost ceiling kills the run before overspend

---

## Provider fallback

```
PROVIDER_PRIORITY = ["openai", "anthropic", "gemini", "groq"]
```

The ModelRouter checks which keys are present and falls back automatically.
Every topology runs without OpenAI if it's unavailable. Degradation is logged explicitly.

---

## Tests

```bash
pytest                          # core/ + meridian/ (93 tests)
pytest topology-hierarchy/      # hierarchy tests (16)
pytest topology-swarm/          # swarm tests (20)
# ... and so on for each topology worktree
```

118 topology tests, all passing.

---

## What this is not

- Not a framework. The abstraction exists to serve the comparative experiment, not to be adopted by strangers.
- Not a benchmark paper. Metrics inform design; they are not the product.
- Not seven disconnected demos. The Meridian substrate is the spine — remove it and the thesis breaks.
