'use strict';

// ─────────────────────────────────────────────────────────────────
// TOPOLOGY DATA
// Each topology has: nodes, edges, forbidden, steps (animated demo)
// plus masterclass content: concept, whenToUse, domains, failureModes
// ─────────────────────────────────────────────────────────────────

const TOPOLOGIES = [

  // ══════════════════════════════════════════════════════════════
  // 1. INTERRUPT-DRIVEN
  // ══════════════════════════════════════════════════════════════
  {
    id: 'interrupt',
    icon: '⚡',
    name: 'Interrupt-Driven',
    role: 'ER Triage',
    tagline: 'Priority preemption. Urgency overrides in-progress work. Context is saved and restored.',
    color: '#f59e0b',

    concept: `Interrupt-driven coordination mirrors the interrupt mechanism in computer hardware: high-priority signals preempt lower-priority running tasks, which save their context and yield. When the interrupt is handled, lower-priority work resumes from exactly where it stopped. The topology is defined not by its chain structure — that is incidental — but by the save/restore cycle that makes preemption safe.`,

    whenToUse: [
      'Work items have genuinely different urgency levels, not just priority labels',
      'Lower-priority tasks must not be dropped — only paused and resumed',
      'The cost of delayed response to a critical event exceeds the cost of context switching',
      'You need a debounce mechanism to prevent alert storms from thrashing the queue',
    ],

    domains: [
      {
        name: 'SRE / Incident Response',
        ex: 'A P1 OOM kill preempts a running P3 patch deployment. The patch agent saves its progress, the incident chain resolves, the patch resumes. No work is lost.',
      },
      {
        name: 'Autonomous Vehicle Control',
        ex: 'A collision-avoidance interrupt preempts the route-planning agent. Trajectory correction is handled in <50ms; route planning resumes when clearance is confirmed.',
      },
      {
        name: 'Real-Time Trading Systems',
        ex: 'A circuit-breaker event interrupts position-sizing agents. Risk management agent handles the interrupt; positions are resumed only after compliance sign-off.',
      },
      {
        name: 'Healthcare Monitoring',
        ex: 'A patient deterioration alert (MEWS score spike) interrupts routine scheduling agents. Triage nurse agent handles dispatch; scheduling resumes after ICU handoff.',
      },
    ],

    failureModes: [
      'Context thrashing — too many interrupts prevent any task from completing. Fix: debounce + rate-limit the interrupt source.',
      'State loss on resume — the resumed agent re-reads stale environment state. Fix: re-verify environment snapshot after every unpause.',
      'Priority inversion — a high-priority task waits on a resource held by a low-priority task. Fix: priority inheritance at the resource level.',
      'Interrupt storms — a failing service floods the queue with P1 alerts. Fix: deduplication window (same service + same symptom = one active interrupt).',
    ],

    nodes: [
      { id: 'queue',    label: 'P1 QUEUE',      x: 82,  y: 190, type: 'special'  },
      { id: 'nurse',    label: 'TRIAGE NURSE',  x: 228, y: 190, type: 'agent'    },
      { id: 'cmdr',     label: 'INCIDENT CMDR', x: 390, y: 118, type: 'agent'    },
      { id: 'resolver', label: 'RESOLVER',      x: 390, y: 262, type: 'agent'    },
    ],
    edges: [
      { from: 'queue',    to: 'nurse',    style: 'default' },
      { from: 'nurse',    to: 'cmdr',     style: 'default' },
      { from: 'cmdr',     to: 'resolver', style: 'default' },
      { from: 'resolver', to: 'cmdr',     style: 'default', curve: 32 },
    ],
    forbidden: [],

    steps: [
      {
        title: 'P1 alert enters the queue',
        active: ['queue'],
        msg: 'system → QUEUE: "ALT-2024-001 · OOM · api-gateway · 02:47 UTC"',
        what: 'The alert is assigned priority 1 and placed at the head of the queue, displacing all lower-priority work. P2 and P3 items are pushed down — not cancelled.',
        why: 'The queue is ordered by urgency, not by arrival time. This is the defining difference from a simple FIFO queue. Every insert is a potential preemption event, and the queue is the only place where urgency is weighed.',
        rule: 'URGENCY ORDERING OVERRIDES ARRIVAL ORDER',
      },
      {
        title: 'Triage Nurse receives the P1',
        active: ['queue', 'nurse'],
        edge: { from: 'queue', to: 'nurse' },
        msg: 'QUEUE → TRIAGE NURSE: "P1 dispatched · debounce_window=2s · dedup_key=api-gateway:oom"',
        what: 'The Triage Nurse is the dispatcher. It reads priority from queue metadata — not from who sent the alert. A 2-second debounce absorbs duplicate alerts before they thrash the queue.',
        why: 'Separating dispatch from sender identity makes the system resilient to alert storms. Whether one monitor or fifty fire the same alert, the queue deduplicates and the Nurse sees exactly one event.',
        rule: 'DISPATCHER READS PRIORITY, NOT SENDER IDENTITY',
      },
      {
        title: 'Nurse produces structured triage',
        active: ['nurse'],
        msg: '(internal) { priority: P1, service: "api-gateway", symptom: "OOM_KILL", cascade_risk: true }',
        what: 'The Nurse outputs a typed triage object — not free text. Priority, affected service, failure mode, cascade risk flag. This schema is the contract handed to the Incident Commander.',
        why: 'Structured triage prevents the downstream agent from parsing natural language under time pressure. The schema is the invariant: change the language model, the schema stays the same.',
        rule: 'TRIAGE IS A TYPED SCHEMA — NEVER FREE-TEXT NARRATION',
      },
      {
        title: 'Incident Commander paged',
        active: ['nurse', 'cmdr'],
        edge: { from: 'nurse', to: 'cmdr' },
        msg: 'TRIAGE NURSE → INCIDENT CMDR: "P1 · api-gateway OOM · cascade risk: auth-service · ack required"',
        what: 'The Commander is paged immediately. This handoff is synchronous — the Commander must acknowledge before lower-priority work can resume. The interrupt is now owned.',
        why: 'Acknowledgement is the interrupt equivalent of masking: it signals that the event has been caught and is being handled. Without explicit ack, the system cannot distinguish "handling" from "ignoring".',
        rule: 'COMMANDER ACK REQUIRED BEFORE LOWER-PRIORITY WORK RESUMES',
      },
      {
        title: 'Commander issues action plan',
        active: ['cmdr', 'resolver'],
        edge: { from: 'cmdr', to: 'resolver' },
        msg: 'INCIDENT CMDR → RESOLVER: "ACTION: rollback api-gateway → v2.1.3 · investigate memory · ETA: 10min"',
        what: 'The Commander delegates the resolution action. The chain is strict: Queue → Nurse → Commander → Resolver. No horizontal communication at any level.',
        why: 'Vertical-only delegation is what makes the chain auditable. If Nurse and Commander both sent instructions to Resolver, Resolver would need its own priority logic — that complexity belongs at the top of the chain, not distributed.',
        rule: 'VERTICAL DELEGATION ONLY — NO HORIZONTAL BYPASS',
      },
      {
        title: 'Resolver executes',
        active: ['resolver'],
        msg: '(executing)\n$ kubectl rollout restart deploy/api-gateway\n$ kubectl rollout status deploy/api-gateway',
        what: 'The Resolver works in isolation. It does not report back to the Nurse — only to the Commander. The chain of responsibility is preserved throughout execution.',
        why: 'Execution-layer isolation means the Resolver can be swapped, retried, or parallelised without changing anything above it. The Commander is the single visibility point for execution status.',
        rule: 'EXECUTOR REPORTS TO COMMANDER — NEVER TO DISPATCHER',
      },
      {
        title: 'Resolution confirmed',
        active: ['resolver', 'cmdr'],
        edge: { from: 'resolver', to: 'cmdr' },
        msg: 'RESOLVER → INCIDENT CMDR: "RESTORED · api-gateway healthy · 03:12 UTC · rollout complete"',
        what: 'The Commander receives confirmation. The interrupt is handled — context is cleared, and the P2/P3 items in the queue can now proceed.',
        why: 'Explicit confirmation closes the interrupt loop. Without it, the system stays in interrupt context indefinitely, blocking all lower-priority work. The close is as important as the open.',
        rule: 'EXPLICIT CONFIRMATION CLOSES THE INTERRUPT LOOP',
      },
      {
        title: 'Queue restores lower-priority work',
        active: ['queue'],
        msg: '(restored)\nP2 · database-migration → resuming from checkpoint 4/11\nP3 · log-rotation → resuming from segment 7',
        what: 'P2 and P3 work resumes from saved context. This is the restore half of save/restore — the mechanism that distinguishes interrupt-driven coordination from simple cancellation.',
        why: 'If lower-priority work were simply cancelled and restarted, the system would waste all partial progress and be vulnerable to starvation under sustained high-priority load. Save/restore is what makes preemption safe.',
        rule: 'CONTEXT RESTORE COMPLETES THE INTERRUPT CYCLE',
      },
    ],
  },

  // ══════════════════════════════════════════════════════════════
  // 2. SWARM / STIGMERGY — Research Synthesis
  // Scenario: synthesising a landscape report on a technical domain
  // across multiple heterogeneous data sources simultaneously
  // ══════════════════════════════════════════════════════════════
  {
    id: 'swarm',
    icon: '🐜',
    name: 'Swarm / Stigmergy',
    role: 'Multi-Source Research',
    tagline: 'Agents annotate a shared environment. Intelligence emerges from density, not from discussion.',
    color: '#a855f7',

    concept: `Stigmergy is indirect coordination through environmental modification: agents don't communicate with each other — they read and write to a shared substrate. Each agent leaves a signal (a "pheromone trail") encoding what it found and how significant it was. When signal density in a region exceeds a threshold, the system self-organises: a specialist analyser activates and synthesises the cluster. No agent decided this. The environment decided it.`,

    whenToUse: [
      'The search space is too large for any single agent to cover exhaustively',
      'Different agents have heterogeneous expertise and non-overlapping information sources',
      'You want emergent prioritisation — let signal density reveal what matters, rather than pre-programming it',
      'Direct agent-to-agent communication would create coordination overhead that exceeds the search cost',
    ],

    domains: [
      {
        name: 'Scientific Literature Review',
        ex: 'Scouts deployed to arXiv, PubMed, bioRxiv, and IEEE. Each deposits citation-weighted pheromones. Analyst synthesises when a topic cluster reaches density threshold — no curator needed.',
      },
      {
        name: 'Competitive Intelligence',
        ex: 'Scouts on patent databases, job postings, press releases, GitHub commits, and SEC filings. Dense clusters around a competitor\'s hiring + patent + commit activity reveal product pivots months before announcement.',
      },
      {
        name: 'Codebase Exploration',
        ex: 'Scout agents on different subsystems (auth, API, DB, frontend). Each annotates the environment with complexity and coupling scores. Analyst synthesises highest-risk refactoring candidates from density.',
      },
      {
        name: 'Drug Discovery',
        ex: 'Scouts on genomic variant databases, protein interaction networks, clinical trial registries, and chemistry libraries. Pheromone clusters around a target protein guide synthesis candidate selection.',
      },
    ],

    failureModes: [
      'Gridlock — convergence threshold set too high; scouts never reach it. Fix: adaptive threshold that lowers over time if no convergence.',
      'Echo chamber — scouts\' territories overlap; same evidence is double-counted. Fix: territory assignment with non-overlapping corpus partitions.',
      'Signal decay mismatch — old pheromones dominate over recent finds. Fix: time-weighted decay that reduces old signals continuously.',
      'Premature convergence — threshold too low; analyst fires on incomplete data. Fix: minimum-scout-count gate: all scouts must have deposited at least once.',
    ],

    nodes: [
      { id: 'env',     label: 'RESEARCH SUBSTRATE', x: 280, y: 172, type: 'environment' },
      { id: 'arxiv',   label: 'ARXIV SCOUT',        x: 80,  y: 88,  type: 'agent' },
      { id: 'web',     label: 'WEB SCOUT',           x: 80,  y: 258, type: 'agent' },
      { id: 'patent',  label: 'PATENT SCOUT',        x: 480, y: 88,  type: 'agent' },
      { id: 'news',    label: 'NEWS SCOUT',           x: 480, y: 258, type: 'agent' },
      { id: 'analyst', label: 'SYNTHESIS AGENT',     x: 280, y: 326, type: 'output' },
    ],
    edges: [
      { from: 'arxiv',   to: 'env',     style: 'default' },
      { from: 'web',     to: 'env',     style: 'default' },
      { from: 'patent',  to: 'env',     style: 'default' },
      { from: 'news',    to: 'env',     style: 'default' },
      { from: 'env',     to: 'analyst', style: 'accent', label: 'density≥3' },
    ],
    forbidden: [
      { a: 'arxiv',  b: 'web',    label: 'NO PEER' },
      { a: 'arxiv',  b: 'patent', label: 'NO PEER' },
      { a: 'patent', b: 'news',   label: 'NO PEER' },
      { a: 'web',    b: 'news',   label: 'NO PEER' },
    ],

    steps: [
      {
        title: 'Research brief enters the substrate',
        active: ['env'],
        msg: 'substrate ← { query: "LLM alignment techniques: current landscape", depth: "comprehensive", domains: ["academic", "industry", "patents", "news"] }',
        what: 'A research question is deposited into the shared substrate. Four scout agents are assigned to non-overlapping data sources: academic papers, web/blogs, patents, and news. They have not yet been told what the others will search.',
        why: 'Territory partitioning prevents double-counting: two scouts reading the same source would inflate pheromone density without adding new evidence. Each scout is the authoritative reader for its corpus.',
        rule: 'SCOUTS OPERATE ON NON-OVERLAPPING TERRITORIES',
      },
      {
        title: 'Scouts deploy — zero coordination',
        active: ['arxiv', 'web', 'patent', 'news'],
        what: 'All four scouts deploy simultaneously to their assigned corpora. There is no kickoff message between them, no shared task list, no status updates. Each begins reading and scoring independently.',
        why: 'Zero coordination is the topology\'s key property. The cost of coordination — latency, potential deadlock, cognitive interference — exceeds the value of coordination here. The environment will coordinate them indirectly.',
        rule: 'NO DIRECT INTER-SCOUT COMMUNICATION — EVER',
      },
      {
        title: 'arXiv Scout deposits first cluster',
        active: ['arxiv'],
        edge: { from: 'arxiv', to: 'env' },
        msg: 'ARXIV → substrate: { topic: "Constitutional AI", papers: 47, citation_density: 0.88, recency: 0.91, concept_cluster: ["RLHF", "reward_model", "harmlessness"] }',
        what: 'The arXiv Scout finds a dense citation cluster around Constitutional AI — 47 papers, high recency score. It deposits this as a structured pheromone into the research substrate. No other scout knows this happened.',
        why: 'The pheromone encodes both signal strength (citation density) and signal type (concept cluster). This gives the eventual synthesiser more than just "something was found here" — it captures the semantic shape of the finding.',
        rule: 'PHEROMONE ENCODES STRENGTH AND SEMANTICS — NOT JUST PRESENCE',
      },
      {
        title: 'Web Scout deposits industry signal',
        active: ['web'],
        edge: { from: 'web', to: 'env' },
        msg: 'WEB → substrate: { topic: "RLHF deployment patterns", posts: 312, avg_engagement: 0.74, sources: ["Anthropic blog", "OpenAI research", "DeepMind safety"], concept_overlap: ["Constitutional AI"] }',
        what: 'Web Scout finds high-engagement blog posts about RLHF deployment. Critically, it tags a concept overlap with "Constitutional AI" — the same cluster arXiv deposited. Substrate density in that cluster: 2.0.',
        why: 'Concept overlap tagging is how scouts cross-reference without communicating. The Web Scout didn\'t query the arXiv Scout — it independently labelled its finding, and the substrate detected the overlap.',
        rule: 'CROSS-SOURCE CONVERGENCE IS DETECTED BY SUBSTRATE, NOT BY SCOUTS',
      },
      {
        title: 'Patent Scout finds weak signal',
        active: ['patent'],
        edge: { from: 'patent', to: 'env' },
        msg: 'PATENT → substrate: { topic: "alignment", patents: 8, citation_density: 0.21, note: "early-stage filings only, no dominant cluster" }',
        what: 'Patent Scout deposits a weak signal: only 8 patents, low citation density. This is still valuable information — it tells the synthesiser that the field is not yet heavily patented, suggesting it is research-led rather than commercialisation-led.',
        why: 'Weak signals are not noise — they are evidence of absence. The substrate records them at low weight. A prudent synthesiser uses negative signals to bound the scope of its conclusions.',
        rule: 'WEAK SIGNALS AND ABSENCE OF SIGNAL ARE BOTH VALID DEPOSITS',
      },
      {
        title: 'News Scout finds industry announcements',
        active: ['news'],
        edge: { from: 'news', to: 'env' },
        msg: 'NEWS → substrate: { topic: "AI safety / alignment", items: 89, sentiment: 0.68, major_actors: ["Anthropic", "Google DeepMind", "UK AI Safety Institute"], concept_cluster: ["Constitutional AI", "red-teaming"] }',
        what: 'News Scout deposits 89 industry announcements, again clustering around Constitutional AI and now adding "red-teaming". Substrate density in the Constitutional AI + RLHF cluster reaches 3.2 — threshold crossed.',
        why: 'Three independent data sources (academic, industry blog, news) have independently converged on the same concept cluster. No single scout could have detected this convergence — it required independent annotation from non-overlapping corpora.',
        rule: 'CONVERGENCE IS ONLY CREDIBLE IF SOURCES ARE INDEPENDENT',
      },
      {
        title: 'Synthesis Agent activates on density signal',
        active: ['analyst', 'env'],
        edge: { from: 'env', to: 'analyst' },
        msg: 'substrate → SYNTHESIS: { cluster: "Constitutional AI + RLHF", density: 3.2, sources: ["arxiv", "web", "news"], confidence: 0.87 }',
        what: 'The Synthesis Agent activates — triggered by the substrate, not by any scout. It reads the full pheromone map, weighs signals by source credibility and recency, and produces the landscape report.',
        why: 'The synthesiser is the only agent that reads the full substrate. It does not communicate with any scout — it reads the accumulated environmental state. This means the synthesis is unbiased by any single scout\'s framing.',
        rule: 'SYNTHESIS AGENT READS ENVIRONMENT — NEVER QUERIES SCOUTS DIRECTLY',
      },
    ],
  },

  // ══════════════════════════════════════════════════════════════
  // 3. ADVERSARIAL
  // ══════════════════════════════════════════════════════════════
  {
    id: 'adversarial',
    icon: '⚖️',
    name: 'Adversarial',
    role: 'Contested Decision',
    tagline: 'Prosecution and defence argue to a judge. Structured scoring prevents bias.',
    color: '#ef4444',

    concept: `Adversarial topology assigns agents to oppose each other on a question, routing all communication through a neutral judge. The judge is forbidden from issuing a verdict until it calls a structured scoring tool — render_verdict — that forces side-by-side evaluation. The value is not in the argument; it is in the structural constraint that prevents any single agent's framing from dominating. The judge's job is to be incorruptible, not insightful.`,

    whenToUse: [
      'The decision is genuinely contested: reasonable agents with the same information reach opposite conclusions',
      'The cost of an error is high in both directions — over-caution and under-caution both have real costs',
      'There is a risk that the first agent to speak will anchor the conclusion (recency bias)',
      'You need an auditable decision record: who argued what, what the score was, why the verdict was reached',
    ],

    domains: [
      {
        name: 'Architecture Decision Reviews',
        ex: 'Should we migrate from a monolith to microservices? Prosecution argues: operational overhead exceeds team capacity. Defence argues: coupling is blocking feature velocity. Judge scores and rules conditionally.',
      },
      {
        name: 'Security Vulnerability Assessment',
        ex: 'Is CVE-2024-XXXX exploitable in our environment? Prosecution: yes, attack surface exposed. Defence: mitigating controls render it unexploitable. Judge evaluates evidence quality, not just argument strength.',
      },
      {
        name: 'Medical Second Opinion',
        ex: 'Diagnosis agent argues for intervention. Watchful-waiting agent argues against. A senior clinician agent scores both against clinical evidence and issues a conditional recommendation.',
      },
      {
        name: 'M&A Due Diligence',
        ex: 'Acquisition risk agent surfaces red flags. Value creation agent surfaces upside. Investment committee agent scores both sides against financial models before recommending bid price.',
      },
    ],

    failureModes: [
      'Judge recency bias — the last argument heard dominates. Fix: render_verdict tool is mandatory before any conclusion; it forces simultaneous scoring.',
      'Hallucinated evidence — prosecution or defence cites facts not in the source documents. Fix: exact-match verification against source docs before submission to judge.',
      'Adversarial collapse — both sides converge to "agree" to avoid the appearance of conflict. Fix: each side is given a steelmanning prompt that forces it to find the strongest counter-argument, not just any argument.',
      'Verdict gaming — prosecution or defence learns what the judge values and tailors arguments accordingly. Fix: judge scoring rubric is not revealed until after both sides have submitted.',
    ],

    nodes: [
      { id: 'prosecution', label: 'PROSECUTION', x: 112, y: 228, type: 'agent-red'   },
      { id: 'defence',     label: 'DEFENCE',     x: 452, y: 228, type: 'agent-green' },
      { id: 'judge',       label: 'JUDGE',       x: 282, y: 88,  type: 'special'     },
      { id: 'verdict',     label: 'VERDICT',     x: 282, y: 318, type: 'output'      },
    ],
    edges: [
      { from: 'prosecution', to: 'judge',   style: 'red'    },
      { from: 'defence',     to: 'judge',   style: 'green'  },
      { from: 'judge',       to: 'verdict', style: 'accent' },
    ],
    forbidden: [
      { a: 'prosecution', b: 'defence', label: 'FORBIDDEN' },
    ],

    steps: [
      {
        title: 'Question put to both sides',
        active: ['prosecution', 'defence'],
        what: 'Both agents receive the identical problem statement: "Evaluate: roll back api-gateway to v2.1.3 immediately." The adversarial structure begins here — the same evidence, two structurally opposed roles, zero awareness of each other\'s analysis.',
        why: 'Symmetric information is mandatory. If prosecution sees what defence will argue before submitting, it can pre-emptively rebut — which defeats the purpose of independent analysis. The judge sees both sides; the sides do not see each other.',
        rule: 'BOTH SIDES RECEIVE IDENTICAL EVIDENCE — ZERO LATERAL VISIBILITY',
      },
      {
        title: 'Prosecution submits its case',
        active: ['prosecution'],
        edge: { from: 'prosecution', to: 'judge' },
        msg: 'PROSECUTION → JUDGE:\n"REJECT. The root memory leak in rate-limiter/handler.go persists in v2.1.3. Rollback achieves ~2 hours of stability before the OOM recurs. We are rolling into the same wall at speed."',
        what: 'Prosecution argues against the rollback. It is structurally incentivised to find the strongest objection. If it cannot find one, that too is information — a prosecution that concedes tells the judge the decision is uncontested.',
        why: 'The prosecution role does not mean the agent personally believes the rollback is wrong. It means the agent is tasked with finding every valid reason it could be wrong. This surfaces risks that a neutral agent might dismiss too quickly.',
        rule: 'PROSECUTION IS OPTIMISED TO FIND THE STRONGEST OBJECTION — NOT ITS PERSONAL VIEW',
      },
      {
        title: 'Defence submits its case',
        active: ['defence'],
        edge: { from: 'defence', to: 'judge' },
        msg: 'DEFENCE → JUDGE:\n"APPROVE. 12% of API requests are failing right now. Every minute is €1,400 in SLA breach. Rollback stops the bleeding in <5min. PR #1847 (the fix) is staged; it can merge in the next 30-min window."',
        what: 'Defence argues for the rollback. It is structurally incentivised to find the strongest justification — and to anticipate and rebut prosecution\'s likely objections.',
        why: 'Notice the defence does not respond to prosecution — it cannot; it has not seen prosecution\'s case. It makes its own affirmative argument. The judge now holds two independent analyses from opposed incentive structures.',
        rule: 'DEFENCE ARGUES TO JUDGE ONLY — NEVER RESPONDS TO PROSECUTION DIRECTLY',
      },
      {
        title: 'Judge calls render_verdict tool',
        active: ['judge'],
        msg: '(tool_call) render_verdict({\n  prosecution_strength: 6.2,\n  defense_strength:     8.5,\n  key_tension:          "recurrence_risk vs active_revenue_loss",\n  prosecution_best_point: "memory leak persists post-rollback",\n  defense_best_point:     "current outage cost exceeds recurrence risk"\n})',
        what: 'Before the judge can write any verdict text, it must call render_verdict — a structured scoring tool. This step cannot be skipped. The tool forces the judge to quantify both sides simultaneously before forming a conclusion.',
        why: 'Without this constraint, the judge\'s verdict would be written in the order arguments were received — meaning the last submission is overrepresented. render_verdict enforces a cognitive separation between "evaluate" and "conclude".',
        rule: 'render_verdict MUST COMPLETE BEFORE ANY VERDICT TEXT IS GENERATED',
      },
      {
        title: 'Conditional verdict issued',
        active: ['verdict', 'judge'],
        edge: { from: 'judge', to: 'verdict' },
        msg: 'JUDGE → VERDICT:\n"CONDITIONAL APPROVE — rollback authorised with binding conditions:\n 1. PR #1847 must merge within 2 hours of rollback\n 2. OOM alert threshold (85% memory) must be added before incident close\n 3. Rollback is NOT a resolution — it is a stabilisation. Post-mortem required."',
        what: 'The verdict is conditional: rollback approved, but prosecution\'s valid concern about recurrence is directly addressed through binding conditions. Neither side fully won — which is typically the correct outcome for genuinely contested decisions.',
        why: 'A conditional verdict is a signal that the adversarial structure worked: it forced the judge to take both arguments seriously. A pure approve or pure reject usually means one side\'s argument was ignored.',
        rule: 'CONDITIONAL VERDICT SIGNALS BOTH ARGUMENTS WERE TAKEN SERIOUSLY',
      },
      {
        title: 'When adversarial is the right choice',
        active: [],
        what: 'The rollback decision was genuinely contested under time pressure. Blind agreement would have ignored the recurrence risk — causing a second outage two hours later. Blind caution would have extended the current outage by 35+ minutes at €1,400/min.',
        why: 'Adversarial topology is not appropriate for every decision. It adds latency and cost. Use it when (1) there is a real asymmetry in what cautious vs. optimistic analysis would recommend, (2) the cost of the wrong choice is high in both directions, and (3) you need the decision to be auditable.',
        rule: 'ADVERSARIAL IS JUSTIFIED ONLY WHEN BOTH ERRORS ARE COSTLY',
      },
    ],
  },

  // ══════════════════════════════════════════════════════════════
  // 4. MASTER–APPRENTICE
  // Scenario: domain-specific code generation with intra-run learning
  // Master: senior data engineer. Apprentice: learns production Python.
  // ══════════════════════════════════════════════════════════════
  {
    id: 'master_apprentice',
    icon: '🎓',
    name: 'Master–Apprentice',
    role: 'Iterative Code Generation',
    tagline: 'The apprentice rewrites its own system prompt based on feedback. Rules accumulate within the run.',
    color: '#06b6d4',

    concept: `Master–Apprentice is distinguished from a simple review loop by one mechanism: the apprentice writes new rules into its own system prompt after each feedback cycle. By the second iteration, the agent is operating from a different configuration than it started with — it has internalised the feedback rather than merely reacting to it. This intra-run prompt evolution is what produces compounding improvement within a single session.`,

    whenToUse: [
      'The task has learnable domain rules that are hard to specify upfront but easy to articulate as feedback',
      'Quality can be assessed iteratively — you don\'t need the first attempt to be final',
      'The domain has implicit professional conventions that differ from general-purpose training data',
      'You want the agent\'s improvement to compound within a session, not just within a single correction',
    ],

    domains: [
      {
        name: 'Domain-Specific Code Generation',
        ex: 'Master teaches a code agent the conventions of a specific internal codebase: naming patterns, error handling idioms, performance constraints. The apprentice rewrites rules into its prompt after each review cycle.',
      },
      {
        name: 'Legal Document Drafting',
        ex: 'A senior partner teaches a drafting agent the firm\'s clause preferences, jurisdiction-specific language, and risk tolerance. Each corrected clause becomes a new standing rule in the apprentice\'s prompt.',
      },
      {
        name: 'Scientific Paper Writing',
        ex: 'A PI teaches a writing agent the lab\'s statistical reporting standards, citation style, and how to frame findings for a specific journal\'s audience. Style rules accumulate throughout the session.',
      },
      {
        name: 'Regulatory Compliance Analysis',
        ex: 'A compliance officer teaches an analysis agent the firm\'s interpretation of specific regulations. Each resolved ambiguity becomes a standing ruling in the agent\'s system prompt.',
      },
    ],

    failureModes: [
      'Prompt bloat — rules accumulate without compression; context window fills. Fix: periodic compression that merges overlapping rules and removes superseded ones.',
      'Blind agreement — the apprentice restates the task superficially to seem to understand it, then ignores the constraint. Fix: require restatement in the apprentice\'s own words before any code is written; reject paraphrased repetition.',
      'Conflicting rules — later rules contradict earlier ones without resolution. Fix: rule versioning: each new rule is checked for conflicts with existing rules before being appended.',
      'Infinite revision loops — the master keeps sending feedback without a convergence criterion. Fix: kill-fee: after N cycles without progress, escalate to human review.',
    ],

    nodes: [
      { id: 'master',     label: 'MASTER',        x: 200, y: 110, type: 'special' },
      { id: 'apprentice', label: 'APPRENTICE',     x: 200, y: 268, type: 'agent'  },
      { id: 'sysprompt',  label: 'SYSTEM PROMPT',  x: 390, y: 268, type: 'dashed' },
    ],
    edges: [
      { from: 'master',     to: 'apprentice', style: 'default',  label: 'feedback' },
      { from: 'apprentice', to: 'master',     style: 'accent',   label: 'restate', curve: -30 },
      { from: 'apprentice', to: 'sysprompt',  style: 'cyan',     label: 'self-rewrite' },
    ],
    forbidden: [],

    steps: [
      {
        title: 'Master assigns a domain-specific task',
        active: ['master'],
        edge: { from: 'master', to: 'apprentice' },
        msg: 'MASTER → APPRENTICE:\n"Write a pipeline to ingest a 50M-row event dataset from S3, compute session aggregates, and write to Parquet. The pipeline must run on a 16GB node."',
        what: 'The Master assigns a real-world data engineering task with a hard constraint: 16GB memory limit. The apprentice has not yet restated — the restatement step is mandatory before coding.',
        why: 'The task contains an implicit constraint (memory efficiency) that general-purpose training data underrepresents. The master knows this constraint; the apprentice does not yet. The feedback loop is how it will learn it.',
        rule: 'APPRENTICE MUST RESTATE THE TASK BEFORE WRITING ANY CODE',
      },
      {
        title: 'Apprentice restates — reveals misunderstanding',
        active: ['apprentice'],
        edge: { from: 'apprentice', to: 'master' },
        msg: 'APPRENTICE → MASTER:\n"I will load the dataset into a Pandas DataFrame, compute groupby aggregates for session_id, and write the result to Parquet."',
        what: 'The apprentice\'s restatement reveals the problem: it plans to load 50M rows into memory as a Pandas DataFrame — which at ~8 bytes per cell across 10 columns would require ~4GB minimum, and Pandas\' actual overhead would exceed 16GB.',
        why: 'This is exactly why restatement is mandatory. The apprentice\'s plan was syntactically valid but physically impossible given the constraint. The master catches this before a single line of code is written.',
        rule: 'RESTATEMENT SURFACES MISUNDERSTANDING BEFORE IT BECOMES CODE',
      },
      {
        title: 'Master corrects and requests re-restatement',
        active: ['master'],
        edge: { from: 'master', to: 'apprentice' },
        msg: 'MASTER → APPRENTICE:\n"WRONG APPROACH. A 50M-row Pandas DataFrame will OOM on 16GB. You must use chunked iteration or a streaming library. Do not load the full dataset. Re-state using a chunked approach."',
        what: 'The master does not write the code — it corrects the mental model. It tells the apprentice why the approach is wrong and what the correct class of solution looks like. Re-restatement is required, not implementation.',
        why: 'Correcting the mental model, not the code, is what produces durable learning. If the master wrote the correct code, the apprentice would have correct output but no new understanding. The apprentice must reconstruct the approach itself.',
        rule: 'MASTER CORRECTS UNDERSTANDING — NOT CODE. APPRENTICE REWRITES BOTH.',
      },
      {
        title: 'Apprentice rewrites restatement + updates system prompt',
        active: ['apprentice', 'sysprompt'],
        edge: { from: 'apprentice', to: 'sysprompt' },
        msg: 'SYSTEM_PROMPT += "\nRULE: Never load full dataset into memory. Use chunked iteration (chunksize param) or streaming libraries (pyarrow, polars lazy). Check node memory constraints before choosing approach."\n\nAPPRENTICE → MASTER:\n"I will iterate in chunks of 500k rows using pd.read_csv(chunksize=500_000), aggregate per chunk, and merge with a running accumulator. Polars lazy API would be more efficient — should I use that?"',
        what: 'The apprentice does two things: (1) appends the new rule to its system prompt, and (2) produces a corrected restatement that applies the rule. The system prompt now has 1 rule. The apprentice also surfaces a better option (Polars), asking for direction.',
        why: 'Appending to the system prompt is the mechanism of intra-run learning. The apprentice is not just fixing this task — it is updating its own configuration so it will not make this class of error again.',
        rule: 'EACH CORRECTION BECOMES A STANDING RULE IN THE APPRENTICE\'S SYSTEM PROMPT',
      },
      {
        title: 'First correct implementation',
        active: ['apprentice'],
        msg: '(coding)\nimport polars as pl\n\ndf = pl.scan_csv("s3://bucket/events/*.csv")  # lazy\nresult = (\n    df.groupby("session_id")\n      .agg([pl.col("event").count().alias("events"),\n            pl.col("ts").min().alias("start"),\n            pl.col("ts").max().alias("end")])\n)\nresult.sink_parquet("s3://bucket/sessions.parquet")',
        what: 'The first implementation is correct: uses Polars lazy API (the master approved it), scans S3 without loading to memory, computes session aggregates, writes to Parquet. Memory footprint: ~200MB.',
        why: 'The first attempt became correct only after restatement corrected the mental model. If the apprentice had coded immediately after the original assignment, it would have produced a 16GB OOM crash in production.',
        rule: 'CORRECT CODE FOLLOWS FROM CORRECT UNDERSTANDING — NOT FROM CORRECTION AFTER THE FACT',
      },
      {
        title: 'Master reviews: correct logic, missing error handling',
        active: ['master'],
        edge: { from: 'master', to: 'apprentice' },
        msg: 'MASTER → APPRENTICE:\n"Good memory profile. Missing: (1) S3 connection error handling — sink_parquet will silently fail on network timeout. (2) Schema validation before groupby — malformed rows will crash mid-run on large datasets. Add both."',
        what: 'The master identifies two production gaps: silent failure on S3 timeout, and no schema validation before the heavy operation. These are the kinds of production concerns that general-purpose models routinely omit.',
        why: 'Each code review cycle reveals a different class of production concern. The master is not checking the apprentice\'s logic (which is now correct) — it is surfacing the implicit professional standards that make code production-grade.',
        rule: 'EACH REVIEW CYCLE TARGETS A DIFFERENT CONCERN CLASS',
      },
      {
        title: 'Rules accumulate — apprentice improves with each cycle',
        active: ['apprentice', 'sysprompt'],
        edge: { from: 'apprentice', to: 'sysprompt' },
        msg: 'SYSTEM_PROMPT now contains:\nRULE 1: Never load full dataset. Use chunked/lazy.\nRULE 2: Always validate S3 operation return codes; use retry with exponential backoff.\nRULE 3: Schema validation before any groupby on untrusted source data.\n\n→ rules: 3 · session: active',
        what: 'The system prompt now contains 3 standing rules. Any future task in this session will be approached by an apprentice that already knows these three constraints. The next assignment starts from a higher baseline.',
        why: 'This is the compounding effect of intra-run prompt evolution. The tenth task in the session will be dramatically better than the first — not because the model changed, but because the apprentice\'s operating configuration accumulated domain expertise.',
        rule: 'RULES ACCUMULATE INTRA-RUN — LATER TASKS BENEFIT FROM EARLIER CORRECTIONS',
      },
    ],
  },

  // ══════════════════════════════════════════════════════════════
  // 5. BLACKBOARD
  // Scenario: drug target identification from heterogeneous data
  // ══════════════════════════════════════════════════════════════
  {
    id: 'blackboard',
    icon: '🔬',
    name: 'Blackboard',
    role: 'Multi-Domain Synthesis',
    tagline: 'No leader. Agents post findings to shared append-only state. Synthesis fires when the board converges.',
    color: '#3b82f6',

    concept: `Blackboard topology takes its name from the literal metaphor of a shared chalkboard in a room of experts: each expert reads what others have written, contributes their own analysis, and no expert directs any other. The board is append-only — no finding is erased, ensuring the full reasoning trace is preserved. A convergence monitor (not a human) decides when enough has been contributed. The synthesiser is the last agent to act and the only one to read the full board.`,

    whenToUse: [
      'The problem genuinely requires multiple distinct domains of expertise that do not overlap',
      'No single agent has access to the full picture — the truth must be assembled from fragments',
      'The order of expert contributions should not determine the conclusion (no recency bias)',
      'You need a full audit trail of every contributing finding, not just the final answer',
    ],

    domains: [
      {
        name: 'Drug Target Identification',
        ex: 'Genomics KS posts GWAS variants, proteomics KS posts interaction networks, clinical KS posts patient cohort data, literature KS posts published inhibitor studies. Synthesiser produces ranked target list when all KS agents have contributed.',
      },
      {
        name: 'Supply Chain Risk Detection',
        ex: 'Logistics KS monitors shipping delays, geopolitical KS monitors sanctions, financial KS monitors supplier creditworthiness, commodity KS monitors raw material prices. Blackboard triggers synthesis when multi-domain risk cluster emerges.',
      },
      {
        name: 'Multi-Modal Fraud Detection',
        ex: 'Transaction KS analyses payment patterns, device KS analyses device fingerprints, behavioural KS analyses click sequences, identity KS analyses document verification scores. Synthesiser issues risk score only when all four have posted.',
      },
      {
        name: 'Infrastructure Root Cause Analysis',
        ex: 'Timeline KS posts event sequence, performance KS posts metric anomalies, security KS rules out attack vectors, dependency KS maps service graph. Synthesiser identifies root cause when convergence reached — no single KS could do it alone.',
      },
    ],

    failureModes: [
      'Gridlock — convergence threshold requires all KS to contribute, but one KS has no relevant finding and stalls. Fix: optional-contribution KS with a timeout after which the board is considered complete without them.',
      'Bystander effect — no KS activates because each waits for others to go first. Fix: event-driven activation with a random small jitter; first valid reading triggers the others.',
      'Contradictory findings — two KS post mutually exclusive propositions and the synthesiser cannot reconcile them. Fix: synthesiser is trained to explicitly flag contradictions rather than silently choosing one.',
      'Board pollution — low-quality propositions with high confidence scores crowd out high-quality ones. Fix: confidence score calibration per KS; newer KS entries require a source citation.',
    ],

    nodes: [
      { id: 'board',    label: 'BLACKBOARD',    x: 282, y: 175, type: 'blackboard' },
      { id: 'ks_gen',   label: 'KS:genomics',   x: 95,  y: 88,  type: 'agent' },
      { id: 'ks_prot',  label: 'KS:proteomics', x: 468, y: 88,  type: 'agent' },
      { id: 'ks_clin',  label: 'KS:clinical',   x: 95,  y: 265, type: 'agent' },
      { id: 'ks_lit',   label: 'KS:literature', x: 468, y: 265, type: 'agent' },
      { id: 'synth',    label: 'SYNTHESISER',   x: 282, y: 322, type: 'output' },
    ],
    edges: [
      { from: 'ks_gen',  to: 'board', style: 'default' },
      { from: 'ks_prot', to: 'board', style: 'default' },
      { from: 'ks_clin', to: 'board', style: 'default' },
      { from: 'ks_lit',  to: 'board', style: 'default' },
      { from: 'board',   to: 'synth', style: 'accent', label: 'converged' },
    ],
    forbidden: [
      { a: 'ks_gen',  b: 'ks_prot', label: 'NO KS↔KS' },
      { a: 'ks_clin', b: 'ks_lit',  label: 'NO KS↔KS' },
      { a: 'ks_gen',  b: 'synth',   label: 'NO BYPASS' },
      { a: 'ks_lit',  b: 'synth',   label: 'NO BYPASS' },
    ],

    steps: [
      {
        title: 'Problem posted to the board',
        active: ['board'],
        msg: 'BOARD ← { task: "Identify drug targets for autoimmune disease X", scope: ["genomics", "proteomics", "clinical", "literature"], convergence_threshold: 4, confidence_floor: 0.75 }',
        what: 'The problem statement is posted to the blackboard. Four Knowledge Source agents are registered. The convergence threshold is 4: all four must post before the synthesiser activates. The confidence floor is 0.75: low-confidence findings are accepted but down-weighted.',
        why: 'Posting the problem to the board rather than messaging individual KS agents preserves the independence of each KS\'s analysis. Each agent reads the board and decides independently whether it has a relevant contribution — no one was told what to find.',
        rule: 'PROBLEM IS POSTED TO THE BOARD — NOT ASSIGNED TO INDIVIDUAL AGENTS',
      },
      {
        title: 'KS:genomics posts GWAS finding',
        active: ['ks_gen'],
        edge: { from: 'ks_gen', to: 'board' },
        msg: 'KS:genomics → BOARD: { gene: "STAT3", evidence: "GWAS p=2.1e-12, 3 independent cohorts", confidence: 0.93, type: "genomic_association" }',
        what: 'Genomics KS identifies a strong GWAS signal for STAT3 — p-value 2.1e-12 across three independent cohorts. This is a high-confidence genomic association with the disease.',
        why: 'Genomic association alone is not enough to validate a drug target — it tells us a gene is involved, not that it is therapeutically actionable. The blackboard needs proteomics, clinical, and literature to complete the picture. That is exactly what it will get.',
        rule: 'EACH KS POSTS ITS DOMAIN EVIDENCE — DOES NOT ATTEMPT CROSS-DOMAIN CONCLUSIONS',
      },
      {
        title: 'KS:proteomics posts network centrality',
        active: ['ks_prot'],
        edge: { from: 'ks_prot', to: 'board' },
        msg: 'KS:proteomics → BOARD: { protein: "STAT3", ppi_centrality: 0.88, pathways: ["IL-6 signaling", "JAK-STAT", "cytokine storm"], druggability_score: 0.81, confidence: 0.89 }',
        what: 'Proteomics KS posts that STAT3 protein has high centrality in the IL-6 / JAK-STAT signaling network and a druggability score of 0.81. It read the genomics entry and tagged the same gene — but arrived at this conclusion independently via protein interaction data.',
        why: 'Two independent data modalities (genomics and proteomics) converging on the same target is the first real signal. The blackboard accumulates this convergence without any KS agent having been told what the other found.',
        rule: 'CONVERGENCE ACROSS MODALITIES IS MORE CREDIBLE THAN STRENGTH IN ONE MODALITY',
      },
      {
        title: 'KS:clinical posts patient cohort data',
        active: ['ks_clin'],
        edge: { from: 'ks_clin', to: 'board' },
        msg: 'KS:clinical → BOARD: { finding: "STAT3 overexpression in 73% of disease-X patients vs 8% controls", n: 1240, p: 0.0003, confidence: 0.91, type: "clinical_validation" }',
        what: 'Clinical KS posts patient cohort evidence: STAT3 is overexpressed in 73% of disease patients versus 8% of controls, with statistical significance across 1240 patients. This is translational validation — the genomic and proteomic signal is seen in actual patients.',
        why: 'Clinical evidence is the bridge between molecular biology and therapeutic relevance. Many drug targets with strong genomic and proteomic signals fail because the signal doesn\'t translate to patient populations. This posting confirms the translation.',
        rule: 'CLINICAL VALIDATION IS REQUIRED — MOLECULAR EVIDENCE ALONE IS NOT SUFFICIENT',
      },
      {
        title: 'KS:literature posts inhibitor evidence',
        active: ['ks_lit'],
        edge: { from: 'ks_lit', to: 'board' },
        msg: 'KS:literature → BOARD: { finding: "3 published STAT3 inhibitor studies in autoimmune models", results: "2/3 show significant reduction in disease markers", safety: "no severe adverse events in 24-week trials", confidence: 0.86 }',
        what: 'Literature KS posts that three prior STAT3 inhibitor studies exist in autoimmune disease models, with 2/3 showing significant efficacy and acceptable safety profiles. The board now has four high-confidence propositions from four independent sources.',
        why: 'Prior inhibitor studies are the strongest possible validation: they confirm not only that STAT3 is involved, but that it can be safely inhibited. The blackboard now has a complete multi-domain argument for STAT3 as a target.',
        rule: 'PRIOR INHIBITOR EVIDENCE ELEVATES A TARGET FROM CANDIDATE TO VALIDATED',
      },
      {
        title: 'Convergence threshold reached',
        active: ['board'],
        what: 'All four Knowledge Sources have posted. No contradictions detected. Average confidence: 0.90. Convergence monitor fires. The synthesiser is triggered.',
        why: 'The convergence monitor is the topology\'s only coordination mechanism. It did not need a human to decide "we have enough evidence." It did not need any KS to signal readiness. The board\'s state itself triggered the synthesis.',
        rule: 'CONVERGENCE IS DETECTED AUTOMATICALLY — NO HUMAN GATE REQUIRED',
      },
      {
        title: 'Synthesiser produces ranked target assessment',
        active: ['synth', 'board'],
        edge: { from: 'board', to: 'synth' },
        msg: 'BOARD → SYNTHESISER: 4 propositions · converged · 0 contradictions · avg_confidence=0.90\n\nSYNTHESIS OUTPUT:\nTARGET: STAT3 · confidence: 0.90\nEVIDENCE BASIS: genomic association (GWAS) + protein network centrality (PPI) + clinical overexpression (patient cohort) + prior inhibitor studies (literature)\nRECOMMENDATION: High-priority lead target · proceed to hit identification',
        what: 'The synthesiser reads the full board and produces a structured target assessment. It has never communicated with any KS agent. Its conclusion is grounded in four independent lines of evidence, with contradictions explicitly reported (none in this case).',
        why: 'The synthesiser is the last agent and the only one to read the full board. This sequencing is intentional: premature synthesis on partial evidence would produce lower-quality conclusions. The board model enforces completeness before synthesis.',
        rule: 'SYNTHESISER IS LAST — READS ALL, COORDINATES WITH NONE',
      },
    ],
  },

  // ══════════════════════════════════════════════════════════════
  // 6. HIERARCHY
  // ══════════════════════════════════════════════════════════════
  {
    id: 'hierarchy',
    icon: '📰',
    name: 'Hierarchy',
    role: 'Accountable Output',
    tagline: 'Strict top-down editorial chain. Single gatekeeper with veto power. Vertical communication only.',
    color: '#f97316',

    concept: `Hierarchy topology is not about power — it is about accountability. A single gatekeeper holds veto power over all outputs, and every agent can only communicate along vertical lines. This means that every word in the final output has a known author, a known verifier, and a known approver. The structure is deliberately inefficient: horizontal communication between peers would be faster, but it would distribute accountability and create ambiguity about who is responsible for quality.`,

    whenToUse: [
      'The output has legal, regulatory, or reputational consequences — someone must be accountable for every claim',
      'Factual accuracy must be independently verified before publication, not just reviewed by the author',
      'The risk of inconsistency between different sections is high and must be resolved by a single arbiter',
      'You need an audit trail that names a specific approver for the final output',
    ],

    domains: [
      {
        name: 'Regulatory Filing Preparation',
        ex: 'Legal, finance, and technical sections drafted by specialist agents. Compliance reviewer verifies regulatory citations. Chief compliance officer (gatekeeper) approves the filing — and is personally liable for its accuracy.',
      },
      {
        name: 'News / Editorial Production',
        ex: 'Reporters draft sections. Fact-checkers verify claims. Senior editor integrates, resolves contradictions between reporters, and holds publication authority. Nothing goes to press without the editor.',
      },
      {
        name: 'Clinical Documentation',
        ex: 'Case summary, treatment history, and risk assessment drafted by specialist agents. Medical coder verifies ICD codes. Attending physician (gatekeeper) signs off — and is legally accountable for the record.',
      },
      {
        name: 'Enterprise Security Audit Report',
        ex: 'Network, application, and physical security agents draft findings. Findings analyst verifies severity ratings. CISO approves the final report — which will be presented to the board.',
      },
    ],

    failureModes: [
      'Editor bottleneck — all output routes through one node; latency scales with editor throughput. Fix: summarisation agents pre-process long inputs before they reach the editor.',
      'Fact-checker hallucination — verifier agents produce free-text assessments rather than structured verdicts. Fix: restrict fact-checker to structured output (PASS/FAIL + citation); never free prose.',
      'Infinite revision loops — reporters receive vague feedback and cycle indefinitely. Fix: kill-fee: after N revision cycles on the same section, escalate to human review with the full revision history.',
      'Gatekeeper single point of failure — if the editor fails, nothing publishes. Fix: defined deputy approval authority for time-critical output.',
    ],

    nodes: [
      { id: 'editor',  label: 'EDITOR',     x: 280, y: 52,  type: 'special' },
      { id: 'rep1',    label: 'REPORTER 1', x: 110, y: 168, type: 'agent'   },
      { id: 'rep2',    label: 'REPORTER 2', x: 280, y: 168, type: 'agent'   },
      { id: 'rep3',    label: 'REPORTER 3', x: 450, y: 168, type: 'agent'   },
      { id: 'checker', label: 'FACT CHECK', x: 450, y: 278, type: 'agent'   },
      { id: 'pub',     label: 'PUBLISHED',  x: 280, y: 330, type: 'output'  },
    ],
    edges: [
      { from: 'editor',  to: 'rep1',    style: 'default' },
      { from: 'editor',  to: 'rep2',    style: 'default' },
      { from: 'editor',  to: 'rep3',    style: 'default' },
      { from: 'rep3',    to: 'checker', style: 'default' },
      { from: 'checker', to: 'editor',  style: 'accent'  },
      { from: 'editor',  to: 'pub',     style: 'green'   },
    ],
    forbidden: [
      { a: 'rep1', b: 'rep2', label: 'NO PEER MSG' },
      { a: 'rep2', b: 'rep3', label: 'NO PEER MSG' },
      { a: 'rep1', b: 'pub',  label: 'NO BYPASS'   },
      { a: 'rep2', b: 'pub',  label: 'NO BYPASS'   },
    ],

    steps: [
      {
        title: 'Editor issues scoped assignments',
        active: ['editor'],
        edge: { from: 'editor', to: 'rep1' },
        msg: 'EDITOR → REPORTER 1: "Timeline section. What happened, when, in what order. Cite PagerDuty timestamps only."\nEDITOR → REPORTER 2: "Impact section. Which customers affected, what SLA was breached, revenue impact. Cite billing system data."\nEDITOR → REPORTER 3: "Remediation section. What we fixed, how, PR numbers. Cite GitHub and deployment logs."',
        what: 'The Editor delegates scoped assignments. Each Reporter receives exactly one section. Each assignment includes the authoritative data source — reporters may not cite sources outside their scope.',
        why: 'Scope restriction prevents the common failure where multiple reporters independently cover the same ground and produce inconsistent accounts. The editor is the only one who sees all sections and can detect contradictions.',
        rule: 'EACH REPORTER HAS ONE SECTION — EDITOR HOLDS THE INTEGRATION RESPONSIBILITY',
      },
      {
        title: 'Reporters draft independently',
        active: ['rep1', 'rep2', 'rep3'],
        msg: 'REP 1: "02:47:12 UTC — OOM kill signal on api-gateway (PG-44821)..."\nREP 2: "Estimated 12.4% of API requests failed; SLA 99.9% breached; 3 enterprise customers affected..."\nREP 3: "Immediate action: rollback to v2.1.3 (PR #1847, merged 03:09 UTC)..."',
        what: 'Reporters draft independently. They cannot see each other\'s sections. If Reporter 1 uses a different timestamp format than Reporter 2, the editor will resolve the inconsistency — that is the editor\'s job.',
        why: 'Reporter isolation prevents negotiated compromise: if reporters could communicate, they would naturally smooth over inconsistencies in ways that might obscure the truth. Inconsistency that reaches the editor is surfaced, not hidden.',
        rule: 'REPORTERS WORK IN ISOLATION — INCONSISTENCIES ARE RESOLVED BY EDITOR, NOT BY PEERS',
      },
      {
        title: 'Factual claims route through fact-checker',
        active: ['rep3', 'checker'],
        edge: { from: 'rep3', to: 'checker' },
        msg: 'REPORTER 3 → FACT CHECK:\nClaims to verify:\n  [1] PR #1847 merged at 03:09 UTC\n  [2] Rollback to v2.1.3 deployed at 03:12 UTC\n  [3] OOM alert threshold now set to 85%',
        what: 'Reporter 3\'s remediation section contains specific factual claims — PR numbers, timestamps, configuration values. These route through the fact-checker before reaching the editor.',
        why: 'The fact-checker is a specialised verification gate, not a peer reviewer. It intercepts specific claims before the editor reviews them. This separates the editorial function (is this well-written?) from the factual function (is this true?).',
        rule: 'SPECIFIC FACTUAL CLAIMS ROUTE THROUGH FACT-CHECKER BEFORE EDITOR REVIEW',
      },
      {
        title: 'Fact-checker returns structured verdict',
        active: ['checker'],
        edge: { from: 'checker', to: 'editor' },
        msg: 'FACT CHECK → EDITOR:\n[1] PASS — PR #1847 confirmed merged 03:09:44 UTC (GitHub API)\n[2] PASS — v2.1.3 deployment confirmed 03:12:02 UTC (k8s audit log)\n[3] FAIL — OOM alert at 85% not yet confirmed; ticket #4412 open',
        what: 'The fact-checker returns a structured PASS/FAIL verdict for each claim, with the authoritative source cited. Claim [3] fails — the alert has not yet been configured. The editor now has an actionable specific.',
        why: 'Structured PASS/FAIL is non-negotiable: free-text fact-check summaries allow the checker to hedge ambiguous claims rather than taking a position. The editor needs a binary verdict per claim to act on, not a narrative assessment.',
        rule: 'FACT-CHECK VERDICT IS STRUCTURED PASS/FAIL + CITATION — NEVER FREE-TEXT',
      },
      {
        title: 'Editor integrates — holds one claim',
        active: ['editor'],
        msg: 'EDITOR (internal):\n• Timeline and impact sections: approved\n• Remediation section: approved with modification\n• MODIFICATION: claim [3] removed — alert not yet configured\n• NOTE ADDED: "OOM alert implementation pending (ticket #4412)"',
        what: 'The editor holds the draft pending on claim [3]. Rather than removing it silently, the editor converts the failed claim into a transparent "pending" note. The report will go out with accurate information about what is complete and what is not.',
        why: 'The editor\'s job is not to maximise the apparent completeness of the report — it is to ensure every published claim is accurate. Replacing a false "complete" claim with an honest "pending" note is the correct editorial action.',
        rule: 'EDITOR RESOLVES FACTUAL FAILURES — NEVER PUBLISHES AN UNVERIFIED CLAIM',
      },
      {
        title: 'Editor approves — incident report published',
        active: ['editor', 'pub'],
        edge: { from: 'editor', to: 'pub' },
        msg: 'EDITOR → PUBLISHED:\n"INC-2024-001 Post-Mortem — APPROVED\n Approved by: Editor\n Fact-checked by: Compliance Reviewer\n Published: Meridian Status Page + Customer Email"\n\nComplete chain of custody on record.',
        what: 'The incident report is published with a full chain of custody. Every section has a named author. Every factual claim has a named verifier. The editor is the named approver. This is the hierarchy\'s product.',
        why: 'The chain of custody is the topology\'s core value. When a customer or regulator asks "who verified this?" — there is a definitive answer. This is what the topology\'s inefficiency buys: not quality per se, but accountable quality.',
        rule: 'PUBLISHED OUTPUT HAS A COMPLETE CHAIN OF CUSTODY — AUTHOR, VERIFIER, APPROVER',
      },
    ],
  },

  // ══════════════════════════════════════════════════════════════
  // 7. MARKET / AUCTION
  // ══════════════════════════════════════════════════════════════
  {
    id: 'market',
    icon: '🏪',
    name: 'Market / Auction',
    role: 'Dynamic Task Allocation',
    tagline: 'Agents bid virtual currency for tasks. The auction discovers the best specialist.',
    color: '#10b981',

    concept: `Market topology treats task assignment as a price discovery problem. Agents bid virtual currency on tasks in proportion to their domain competence — a specialist can rationally outbid a generalist because its expected value of completion is higher. The auction reveals which agent is genuinely most capable for each task, rather than relying on a planner's upfront knowledge of agent capabilities. The anti-monopoly mechanism ensures that early winning does not create runaway capital advantage.`,

    whenToUse: [
      'Agent capabilities are heterogeneous and not fully known upfront — the market will discover the right specialist',
      'Task types are variable and dynamic — a fixed assignment scheme would be obsolete within hours',
      'You want emergent load balancing without a central scheduler',
      'The cost of wrong assignment is high — a misjudged routing decision results in poor quality or wasted compute',
    ],

    domains: [
      {
        name: 'ML Training Job Allocation',
        ex: 'GPU agents (A100, T4, V100), CPU spot agents, and memory-optimised agents bid on ML training jobs. A100 agents outbid for LLM fine-tuning; CPU spot wins for preprocessing; T4 wins for embedding generation. Optimal hardware is discovered without a scheduler.',
      },
      {
        name: 'Customer Support Routing',
        ex: 'Specialist agents for billing, technical, account management, and security bid on incoming support tickets. Each bids in proportion to its confidence score for the ticket type. Customer is routed to the agent most likely to resolve on first contact.',
      },
      {
        name: 'Software Engineering Task Distribution',
        ex: 'Agents specialising in frontend, backend, database, and devops bid on engineering tasks. Complex cross-domain tasks may be split: backend agent wins the API work, devops agent wins the deployment configuration.',
      },
      {
        name: 'Research Task Allocation',
        ex: 'Specialist agents for data analysis, literature review, hypothesis generation, and experimental design bid on research subtasks. The market discovers which agent\'s bid-confidence best matches the task type.',
      },
    ],

    failureModes: [
      'Monopoly — a high-performing agent accumulates capital and wins all future tasks regardless of domain fit. Fix: TAX_RATE=5% per round + Gini coefficient monitoring; tax rate increases if Gini exceeds 0.6.',
      'Kamikaze bidding — an agent bids all its capital to win a task it cannot complete well. Fix: confidence-gated bids: agents cannot bid above a function of their stated confidence for that task type.',
      'Market failure — no specialist bids on a task (outside all agents\' domains). Fix: Generalist agent of last resort with a standing bid on any uncontested task.',
      'Collusion — agents coordinate to avoid competing, carving up task types as monopolies. Fix: forced minimum bid from all agents on tasks where their confidence exceeds a threshold.',
    ],

    nodes: [
      { id: 'task',     label: 'TASK POOL',    x: 282, y: 175, type: 'blackboard' },
      { id: 'gpu_a100', label: 'GPU A100',      x: 100, y: 80,  type: 'agent' },
      { id: 'gpu_t4',   label: 'GPU T4',        x: 460, y: 80,  type: 'agent' },
      { id: 'cpu_spot', label: 'CPU SPOT',      x: 100, y: 270, type: 'agent' },
      { id: 'mem_opt',  label: 'MEM OPTIMISED', x: 460, y: 270, type: 'agent' },
      { id: 'gen',      label: 'GENERALIST',    x: 282, y: 330, type: 'agent' },
    ],
    edges: [
      { from: 'gpu_a100', to: 'task', style: 'amber', label: '$bid' },
      { from: 'gpu_t4',   to: 'task', style: 'amber', label: '$bid' },
      { from: 'cpu_spot', to: 'task', style: 'amber', label: '$bid' },
      { from: 'mem_opt',  to: 'task', style: 'amber', label: '$bid' },
      { from: 'gen',      to: 'task', style: 'amber', label: '$bid' },
    ],
    forbidden: [],

    steps: [
      {
        title: 'ML training jobs enter the task pool',
        active: ['task'],
        msg: 'POOL: 3 jobs posted\n→ J-001: "LLM fine-tune · 7B params · bf16 · 48GB VRAM required" [premium]\n→ J-002: "Data preprocessing · 500GB CSV → Parquet · CPU-bound" [standard]\n→ J-003: "Embedding generation · 2M docs · batch=512 · T4-capable" [standard]',
        what: 'Three ML jobs enter the task pool with resource requirements specified. J-001 needs high-end GPU (48GB VRAM), J-002 is CPU-bound, J-003 is GPU-capable but doesn\'t need the A100. The market will route each to the right hardware.',
        why: 'The pool does not know which agent should handle each job. That knowledge is distributed across the agents — each knows its own capabilities and costs. The auction surfaces this distributed knowledge via bidding.',
        rule: 'TASK POOL DOES NOT ASSIGN — IT PUBLISHES. ASSIGNMENT EMERGES FROM BIDS.',
      },
      {
        title: 'Agents assess their fit privately',
        active: ['gpu_a100', 'gpu_t4', 'cpu_spot', 'mem_opt', 'gen'],
        what: 'All five agents receive the task listing simultaneously. Each privately computes its capability score and cost-per-task for each job. There is no coordination before bidding — each agent\'s assessment must be independent.',
        why: 'Pre-bid coordination would defeat the price discovery mechanism: if agents coordinated, they would divide tasks by agreement rather than by genuine capability assessment. The auction value comes from independent private valuations.',
        rule: 'NO PRE-BID COORDINATION — BIDS MUST REFLECT INDEPENDENT PRIVATE ASSESSMENT',
      },
      {
        title: 'Sealed bids submitted for J-001 (LLM fine-tune)',
        active: ['gpu_a100', 'mem_opt'],
        edge: { from: 'gpu_a100', to: 'task' },
        msg: 'GPU A100 → POOL: bid={ job:"J-001", amount:$120, confidence:0.96, basis:"48GB HBM3 · bf16 native · 320 TFLOPS" }\nMEM OPT  → POOL: bid={ job:"J-001", amount:$65,  confidence:0.71, basis:"128GB RAM offload · slower but possible" }\nGPU T4   → POOL: bid={ job:"J-001", amount:$12,  confidence:0.31, basis:"16GB VRAM insufficient · will OOM likely" }',
        what: 'Three agents bid on J-001. GPU A100 bids high with high confidence — it has the right hardware. Mem-Optimised agent bids lower with lower confidence — it can do the job via CPU offloading but slowly. GPU T4 bids minimally, reflecting its honest low confidence.',
        why: 'Bid amounts reflect both capability and expected quality. GPU T4\'s low bid is not low commitment — it is honest signalling that it probably can\'t do this job well. Confidence-gated bidding prevents it from bidding $100 and then failing.',
        rule: 'BID AMOUNT REFLECTS GENUINE CAPABILITY — NOT WILLINGNESS TO WIN',
      },
      {
        title: 'GPU T4 wins J-003; CPU Spot wins J-002',
        active: ['gpu_t4', 'cpu_spot'],
        edge: { from: 'gpu_t4', to: 'task' },
        msg: 'GPU T4 → POOL: bid={ job:"J-003", amount:$38, confidence:0.92, basis:"embedding batch at T4 native pace · 16GB sufficient" }\nCPU SPOT → POOL: bid={ job:"J-002", amount:$22, confidence:0.97, basis:"Parquet conversion is pure CPU I/O · fastest on spot" }\n\nAUCTION CLOSES:\n→ J-001: GPU A100 wins ($120 · conf=0.96)\n→ J-002: CPU SPOT wins ($22 · conf=0.97)\n→ J-003: GPU T4  wins ($38 · conf=0.92)',
        what: 'J-002 and J-003 are won by the specialists that are genuinely most efficient for those workloads. CPU Spot wins the I/O-bound preprocessing with near-perfect confidence. GPU T4 wins the embedding job at a fraction of what A100 would cost.',
        why: 'The auction discovered that J-001 needs A100, J-002 doesn\'t need a GPU at all, and J-003 needs a GPU but not the expensive one. A static scheduler would need to know this upfront. The market discovered it from bid incentives.',
        rule: 'AUCTION DISCOVERS OPTIMAL ASSIGNMENT — SCHEDULER WOULD NEED TO PRE-KNOW IT',
      },
      {
        title: 'Anti-monopoly tax applied',
        active: ['gpu_a100', 'gpu_t4', 'cpu_spot'],
        msg: 'TAX ROUND (5%):\n→ GPU A100:  balance $412 → $406 (–$6)\n→ GPU T4:    balance $380 → $378 (–$2)\n→ CPU SPOT:  balance $310 → $309 (–$1)\nGini coefficient: 0.38 (healthy · threshold 0.60)\nGeneralist balance: $280 → $280 (no win this round)',
        what: 'A 5% tax is applied to the balances of all three winning agents. The Gini coefficient is 0.38 — well within the healthy range. The Generalist agent, which won no tasks this round, pays no tax and retains its balance.',
        why: 'Without the tax, early-winning agents compound their capital and outbid all competitors in future rounds regardless of domain fit. The tax redistributes wealth gradually, keeping all agents competitive across many rounds.',
        rule: 'TAX RATE=5% + GINI ≤0.60 PREVENTS CAPITAL MONOPOLY',
      },
      {
        title: 'Generalist of last resort',
        active: ['gen'],
        edge: { from: 'gen', to: 'task' },
        msg: 'NEXT ROUND — new task posted:\nJ-004: "Prompt evaluation batch · model-agnostic · low compute"\n\nNo specialist bids above confidence threshold.\nGENERALIST → POOL: standing_bid={ job:"J-004", amount:$15, confidence:0.68 }\n→ GENERALIST wins by default · no contenders',
        what: 'A new task enters that falls outside all specialists\' domains. No specialist bids above the confidence threshold. The Generalist holds a standing bid on all uncontested tasks and wins by default.',
        why: 'Without a generalist of last resort, tasks that fall outside all specialist domains would queue indefinitely. The generalist accepts lower returns for the reliability guarantee. It is the market\'s clearing agent — never the best choice, always the fallback.',
        rule: 'GENERALIST IS THE CLEARING AGENT — NO TASK LEFT UNASSIGNED',
      },
      {
        title: 'The market as a capability discovery mechanism',
        active: [],
        what: 'The market allocated three diverse ML jobs to three different specialist hardware types without a central scheduler knowing any agent\'s capabilities upfront. Each assignment was correct: the right hardware won each job through price discovery.',
        why: 'Market topology is most valuable when capabilities are heterogeneous, dynamic, and hard to specify upfront. The bid-confidence mechanism surfaces latent knowledge that no planner could have encoded. The invariant is that competition drives honest signalling.',
        rule: 'MARKET DISCOVERS CAPABILITY — ASSIGNMENT EMERGES FROM HONEST BIDDING',
      },
    ],
  },
];

// ────────────────────────────────────────────────────────────────
// STATE
// ────────────────────────────────────────────────────────────────
let currentTopoIdx = 0;
let currentStep    = 0;
let playTimer      = null;
let isPlaying      = false;
let spRuleCount    = 0;

// ────────────────────────────────────────────────────────────────
// BOOT
// ────────────────────────────────────────────────────────────────
document.addEventListener('DOMContentLoaded', () => {
  buildNavChips();
  buildSidebar();
  loadTopology(0);
  document.addEventListener('keydown', onKey);
});

// ────────────────────────────────────────────────────────────────
// NAV CHIPS
// ────────────────────────────────────────────────────────────────
function buildNavChips() {
  const wrap = document.getElementById('nav-chips');
  TOPOLOGIES.forEach((t, i) => {
    const btn = document.createElement('button');
    btn.className = 'nav-chip' + (i === 0 ? ' active' : '');
    btn.textContent = `${t.icon} ${t.name}`;
    btn.onclick = () => loadTopology(i);
    wrap.appendChild(btn);
  });
}

function updateNavChips(idx) {
  document.querySelectorAll('.nav-chip').forEach((c, i) => c.classList.toggle('active', i === idx));
}

// ────────────────────────────────────────────────────────────────
// SIDEBAR
// ────────────────────────────────────────────────────────────────
function buildSidebar() {
  const list = document.getElementById('sidebar-list');
  TOPOLOGIES.forEach((t, i) => {
    const item = document.createElement('div');
    item.className = 'sb-item' + (i === 0 ? ' active' : '');
    item.id = `sb-${i}`;
    item.innerHTML = `
      <span class="sb-icon">${t.icon}</span>
      <span class="sb-body">
        <span class="sb-name">${t.name}</span>
        <span class="sb-role">${t.role}</span>
      </span>
      <span class="sb-num">0${i + 1}</span>`;
    item.onclick = () => loadTopology(i);
    list.appendChild(item);
  });
}

function updateSidebar(idx) {
  document.querySelectorAll('.sb-item').forEach((el, i) => el.classList.toggle('active', i === idx));
}

// ────────────────────────────────────────────────────────────────
// TOPOLOGY LOAD
// ────────────────────────────────────────────────────────────────
function loadTopology(idx) {
  stopPlay();
  currentTopoIdx = idx;
  currentStep    = 0;
  spRuleCount    = 0;

  const t = TOPOLOGIES[idx];

  // apply topology colour
  document.documentElement.style.setProperty('--topo', t.color);

  updateSidebar(idx);
  updateNavChips(idx);

  document.getElementById('ctb-icon').textContent    = t.icon;
  document.getElementById('ctb-name').textContent    = t.name.toUpperCase();
  document.getElementById('ctb-role').textContent    = t.role;
  document.getElementById('ctb-tagline').textContent = t.tagline;

  // update active border of sidebar items to use the topology colour
  document.querySelectorAll('.sb-item').forEach((el, i) => {
    el.style.borderLeftColor = i === idx ? t.color : 'transparent';
  });

  // populate masterclass (static per topology)
  renderMasterclass(t);

  const wrap = document.querySelector('.canvas-wrap');
  wrap.classList.add('fading');
  setTimeout(() => {
    wrap.classList.remove('fading');
    renderGraph(t);
    applyStep(t, 0);
  }, 120);
}

function renderMasterclass(t) {
  document.getElementById('ip-concept').textContent = t.concept;

  const whenEl = document.getElementById('ip-when');
  whenEl.innerHTML = '';
  t.whenToUse.forEach(w => {
    const li = document.createElement('li');
    li.textContent = w;
    whenEl.appendChild(li);
  });

  const domainsEl = document.getElementById('ip-domains');
  domainsEl.innerHTML = '';
  t.domains.forEach(d => {
    const card = document.createElement('div');
    card.className = 'ip-domain-card';
    card.innerHTML = `<div class="ip-domain-name">${d.name}</div><div class="ip-domain-ex">${d.ex}</div>`;
    domainsEl.appendChild(card);
  });

  const failEl = document.getElementById('ip-failures');
  failEl.innerHTML = '';
  t.failureModes.forEach(f => {
    const li = document.createElement('li');
    li.textContent = f;
    failEl.appendChild(li);
  });
}

// ────────────────────────────────────────────────────────────────
// GRAPH RENDER
// ────────────────────────────────────────────────────────────────
const SVG_NS = 'http://www.w3.org/2000/svg';

function svgEl(tag, attrs) {
  const el = document.createElementNS(SVG_NS, tag);
  for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v);
  return el;
}

function renderGraph(t) {
  const svg = document.getElementById('net-svg');
  [...svg.children].forEach(ch => { if (ch.tagName !== 'defs') ch.remove(); });

  const bg    = svgEl('g', { id: 'layer-bg'       }); svg.appendChild(bg);
  const fLyr  = svgEl('g', { id: 'layer-forbidden' }); svg.appendChild(fLyr);
  const eLyr  = svgEl('g', { id: 'layer-edges'    }); svg.appendChild(eLyr);
  const nLyr  = svgEl('g', { id: 'layer-nodes'    }); svg.appendChild(nLyr);
  svg.appendChild(svgEl('g', { id: 'layer-particles' }));

  // special zone backgrounds
  if (t.id === 'swarm') {
    bg.appendChild(svgEl('ellipse', {
      cx: 280, cy: 172, rx: 96, ry: 66,
      fill: `rgba(168,85,247,.04)`,
      stroke: '#a855f7', 'stroke-width': 1.2, 'stroke-dasharray': '5 4',
    }));
    const z = svgEl('text', { x: 280, y: 150, 'text-anchor': 'middle',
      fill: '#a855f7', 'font-size': 7.5, 'font-family': 'JetBrains Mono,monospace',
      'letter-spacing': '0.12em', opacity: 0.7 });
    z.textContent = 'PHEROMONE SUBSTRATE';
    bg.appendChild(z);
  }

  t.forbidden.forEach(f => drawForbiddenEdge(fLyr, t, f));
  t.edges.forEach(e => drawEdge(eLyr, t, e));
  t.nodes.forEach(n => drawNode(nLyr, n, t));
}

function nodeColors(type, topoColor) {
  const c = topoColor || '#7c6df0';
  const map = {
    'special':      { s: '#f59e0b', f: 'rgba(245,158,11,.07)' },
    'agent-red':    { s: '#ef4444', f: 'rgba(239,68,68,.07)'  },
    'agent-green':  { s: '#4ade80', f: 'rgba(74,222,128,.07)' },
    'environment':  { s: '#a855f7', f: 'rgba(168,85,247,.05)' },
    'blackboard':   { s: c,         f: `rgba(${hexToRgb(c)},.05)` },
    'output':       { s: '#4ade80', f: 'rgba(74,222,128,.06)' },
    'dashed':       { s: '#4b4570', f: 'rgba(75,69,112,.04)'  },
    'agent':        { s: c,         f: `rgba(${hexToRgb(c)},.05)` },
  };
  return map[type] || map['agent'];
}

function hexToRgb(hex) {
  const r = parseInt(hex.slice(1,3),16);
  const g = parseInt(hex.slice(3,5),16);
  const b = parseInt(hex.slice(5,7),16);
  return `${r},${g},${b}`;
}

function drawNode(layer, n, t) {
  const g = svgEl('g', { id: `node-${n.id}` });
  const { s: stroke, f: fill } = nodeColors(n.type, t.color);
  const isBlackboard = n.type === 'blackboard';
  const isEnv        = n.type === 'environment';
  const isDashed     = n.type === 'dashed';

  if (isBlackboard) {
    const bw = 116, bh = 52;
    g.appendChild(svgEl('rect', {
      x: n.x-bw/2, y: n.y-bh/2, width: bw, height: bh, rx: 3,
      fill, stroke, 'stroke-width': 1.5,
      id: `ring-${n.id}`, class: 'svg-node-ring',
    }));
  } else if (isEnv) {
    g.appendChild(svgEl('ellipse', {
      cx: n.x, cy: n.y, rx: 56, ry: 40,
      fill, stroke, 'stroke-width': 1.5,
      id: `ring-${n.id}`, class: 'svg-node-ring',
    }));
  } else {
    const r = n.type === 'special' ? 28 : 24;
    const ring = svgEl('circle', {
      cx: n.x, cy: n.y, r, fill, stroke,
      'stroke-width': isDashed ? '1.2' : '1.5',
      id: `ring-${n.id}`, class: 'svg-node-ring',
    });
    if (isDashed) ring.setAttribute('stroke-dasharray', '4 3');
    g.appendChild(ring);
    if (n.type === 'special') {
      g.appendChild(svgEl('circle', {
        cx: n.x, cy: n.y, r: 20,
        fill: 'none', stroke, 'stroke-width': 0.5, opacity: 0.35,
      }));
    }
  }

  // label
  const fontSize = n.label.length > 11 ? 7 : 8;
  const lbl = svgEl('text', {
    x: n.x, y: n.y + 4,
    'text-anchor': 'middle', 'dominant-baseline': 'middle',
    fill: '#d4cde8', 'font-family': 'JetBrains Mono,monospace',
    'font-size': fontSize, 'font-weight': 500, 'letter-spacing': '0.03em',
  });
  lbl.textContent = n.label;
  g.appendChild(lbl);

  // special sub-labels
  if (n.id === 'editor') {
    const sub = svgEl('text', {
      x: n.x, y: n.y+17, 'text-anchor': 'middle',
      fill: '#f59e0b', 'font-family': 'JetBrains Mono,monospace',
      'font-size': 6.5, 'letter-spacing': '0.08em',
    });
    sub.textContent = '⟨GATE⟩';
    g.appendChild(sub);
  }
  if (n.id === 'sysprompt') {
    const sub = svgEl('text', {
      x: n.x, y: n.y+17, 'text-anchor': 'middle',
      fill: '#06b6d4', 'font-family': 'JetBrains Mono,monospace',
      'font-size': 7, id: 'sp-rule-lbl',
    });
    sub.textContent = `rules: ${spRuleCount}`;
    g.appendChild(sub);
  }

  layer.appendChild(g);
}

function edgeStroke(style, topoColor) {
  return {
    red:     '#ef4444',
    green:   '#4ade80',
    amber:   '#f59e0b',
    cyan:    '#06b6d4',
    accent:  topoColor || '#7c6df0',
    default: '#2f2840',
  }[style] || '#2f2840';
}

function edgeMarkerUrl(style, topoColor) {
  if (style === 'red')    return 'url(#arr-red)';
  if (style === 'green')  return 'url(#arr-green)';
  if (style === 'amber')  return 'url(#arr-amber)';
  if (style === 'cyan')   return 'url(#arr-cyan)';
  if (style === 'accent') return 'url(#arr-active)';
  return 'url(#arr-default)';
}

function getNodeCenter(t, id) {
  const n = t.nodes.find(n => n.id === id);
  return n ? { x: n.x, y: n.y } : { x: 0, y: 0 };
}

function getNodeRadius(t, id) {
  const n = t.nodes.find(n => n.id === id);
  if (!n) return 24;
  if (n.type === 'special') return 28;
  if (n.type === 'environment') return 44;
  if (n.type === 'blackboard') return 0;
  return 24;
}

function buildPath(t, from, to, curve) {
  const a = getNodeCenter(t, from);
  const b = getNodeCenter(t, to);
  const dx = b.x - a.x, dy = b.y - a.y;
  const len = Math.sqrt(dx*dx + dy*dy) || 1;
  const rA = getNodeRadius(t, from);
  const rB = getNodeRadius(t, to);
  const nx = dx/len, ny = dy/len;
  const x1 = a.x + nx*rA, y1 = a.y + ny*rA;
  const x2 = b.x - nx*(rB+6), y2 = b.y - ny*(rB+6);
  if (curve) {
    const mx = (x1+x2)/2 + curve*(-ny);
    const my = (y1+y2)/2 + curve*(nx);
    return `M${x1},${y1} Q${mx},${my} ${x2},${y2}`;
  }
  return `M${x1},${y1} L${x2},${y2}`;
}

function drawEdge(layer, t, e) {
  const d = buildPath(t, e.from, e.to, e.curve);
  layer.appendChild(svgEl('path', {
    d, fill: 'none',
    stroke: edgeStroke(e.style, t.color),
    'stroke-width': 1.4,
    'marker-end': edgeMarkerUrl(e.style, t.color),
    id: `edge-${e.from}-${e.to}`,
    opacity: 0.4,
  }));
  if (e.label) {
    const a = getNodeCenter(t, e.from);
    const b = getNodeCenter(t, e.to);
    const mx = (a.x+b.x)/2 + 5, my = (a.y+b.y)/2 - 7;
    const lbl = svgEl('text', {
      x: mx, y: my, 'text-anchor': 'start',
      fill: edgeStroke(e.style, t.color),
      'font-family': 'JetBrains Mono,monospace',
      'font-size': 7, opacity: 0.65,
    });
    lbl.textContent = e.label;
    layer.appendChild(lbl);
  }
}

function drawForbiddenEdge(layer, t, f) {
  const a = getNodeCenter(t, f.a);
  const b = getNodeCenter(t, f.b);
  layer.appendChild(svgEl('line', {
    x1: a.x, y1: a.y, x2: b.x, y2: b.y,
    stroke: '#ef4444', 'stroke-width': 1,
    'stroke-dasharray': '5 4', opacity: 0.28,
  }));
  const mx = (a.x+b.x)/2, my = (a.y+b.y)/2;
  const xt = svgEl('text', {
    x: mx, y: my+1, 'text-anchor': 'middle', 'dominant-baseline': 'middle',
    fill: '#ef4444', 'font-size': 9,
    'font-family': 'JetBrains Mono,monospace', opacity: 0.5,
  });
  xt.textContent = '✕';
  layer.appendChild(xt);
}

// ────────────────────────────────────────────────────────────────
// STEP SYSTEM
// ────────────────────────────────────────────────────────────────
function applyStep(t, idx) {
  currentStep = idx;
  const step  = t.steps[idx];

  // reset nodes
  t.nodes.forEach(n => {
    const ring = document.getElementById(`ring-${n.id}`);
    if (!ring) return;
    ring.className.baseVal = 'svg-node-ring';
    ring.setAttribute('opacity', 0.6);
  });

  // reset edges
  t.edges.forEach(e => {
    const el = document.getElementById(`edge-${e.from}-${e.to}`);
    if (el) { el.setAttribute('opacity', 0.3); el.setAttribute('stroke-width', 1.4); }
  });

  // activate nodes
  (step.active || []).forEach(id => {
    const ring = document.getElementById(`ring-${id}`);
    if (!ring) return;
    const n = t.nodes.find(n => n.id === id);
    if (!n) return;
    const cls = {
      'agent-red':   'active-red',
      'agent-green': 'active-green',
      'environment': 'active',
      'output':      'active-green',
      'special':     'active-amber',
      'dashed':      'active-cyan',
    }[n.type] || 'active';
    ring.className.baseVal = `svg-node-ring ${cls}`;
    ring.setAttribute('opacity', 1);
  });

  // highlight + animate edge
  if (step.edge) {
    const { from, to } = step.edge;
    const el = document.getElementById(`edge-${from}-${to}`);
    if (el) { el.setAttribute('opacity', 1); el.setAttribute('stroke-width', 2.5); }
    const edgeDef = t.edges.find(e => e.from === from && e.to === to);
    animateParticle(t, from, to, edgeDef?.style);
  }

  // master-apprentice: grow system prompt
  if (t.id === 'master_apprentice' && (step.active||[]).includes('sysprompt')) {
    spRuleCount = Math.min(spRuleCount + 2, 8);
    const lbl = document.getElementById('sp-rule-lbl');
    if (lbl) lbl.textContent = `rules: ${spRuleCount}`;
    const ring = document.getElementById('ring-sysprompt');
    if (ring) {
      const cur = parseFloat(ring.getAttribute('r') || 24);
      ring.setAttribute('r', Math.min(cur + 2.5, 34));
    }
  }

  // swarm: add pheromone dot on scout deposits
  if (t.id === 'swarm' && step.edge && step.edge.from !== 'env') {
    addPheromoneDot();
  }

  updateInfoPanel(t, step, idx);
  updatePlayback(t, idx);
}

function updateInfoPanel(t, step, idx) {
  const total = t.steps.length;
  document.getElementById('ip-counter').textContent = `STEP ${idx + 1} / ${total}`;
  document.getElementById('ip-title').textContent   = step.title;
  document.getElementById('ip-what').innerHTML      = step.what;
  document.getElementById('ip-why').innerHTML       = step.why;

  const ruleEl = document.getElementById('ip-rule');
  document.getElementById('ip-rule-text').textContent = step.rule || '';
  ruleEl.classList.toggle('hidden', !step.rule);

  const msgEl = document.getElementById('ip-msg');
  document.getElementById('ip-msg-text').textContent = step.msg || '';
  msgEl.classList.toggle('hidden', !step.msg);
}

function updatePlayback(t, idx) {
  const total = t.steps.length;
  document.getElementById('pb-label').textContent  = `${idx + 1} / ${total}`;
  document.getElementById('pb-fill').style.width   = `${(idx / (total - 1)) * 100}%`;

  const pips = document.getElementById('pb-pips');
  pips.innerHTML = '';
  for (let i = 0; i < total; i++) {
    const pip = document.createElement('div');
    pip.className = 'pb-pip' + (i <= idx ? ' done' : '');
    pip.style.left = `${(i / (total - 1)) * 100}%`;
    pips.appendChild(pip);
  }
}

// ────────────────────────────────────────────────────────────────
// PARTICLE ANIMATION
// ────────────────────────────────────────────────────────────────
function animateParticle(t, fromId, toId, style) {
  const pLayer = document.getElementById('layer-particles');
  if (!pLayer) return;

  const edgeDef = t.edges.find(e => e.from === fromId && e.to === toId);
  const d       = buildPath(t, fromId, toId, edgeDef?.curve);

  const measure = document.createElementNS(SVG_NS, 'path');
  measure.setAttribute('d', d);
  measure.setAttribute('fill', 'none');
  measure.setAttribute('stroke', 'none');
  pLayer.appendChild(measure);

  const totalLen = measure.getTotalLength();
  const col = edgeStroke(style, TOPOLOGIES[currentTopoIdx].color);

  const dot = svgEl('circle', { r: 4, fill: col, cx: 0, cy: 0, opacity: 1 });
  pLayer.appendChild(dot);

  const start = performance.now();
  const dur   = 720;

  (function tick(now) {
    const p = Math.min((now - start) / dur, 1);
    const e = p < .5 ? 2*p*p : -1+(4-2*p)*p;
    const pt = measure.getPointAtLength(e * totalLen);
    dot.setAttribute('cx', pt.x);
    dot.setAttribute('cy', pt.y);
    dot.setAttribute('opacity', p < .85 ? 1 : 1-(p-.85)/.15);
    if (p < 1) requestAnimationFrame(tick);
    else { dot.remove(); measure.remove(); }
  })(start);
}

// ────────────────────────────────────────────────────────────────
// SWARM PHEROMONE
// ────────────────────────────────────────────────────────────────
function addPheromoneDot() {
  const bg = document.getElementById('layer-bg');
  if (!bg) return;
  const cx = 242 + Math.random() * 76;
  const cy = 148 + Math.random() * 46;
  const dot = svgEl('circle', { cx, cy, r: 3, fill: '#a855f7', opacity: 0 });
  bg.appendChild(dot);
  requestAnimationFrame(() => {
    dot.style.transition = 'opacity .4s';
    dot.style.opacity = '0.55';
  });
}

// ────────────────────────────────────────────────────────────────
// PLAYBACK
// ────────────────────────────────────────────────────────────────
function nextStep() {
  const t = TOPOLOGIES[currentTopoIdx];
  if (currentStep < t.steps.length - 1) applyStep(t, currentStep + 1);
  else stopPlay();
}

function prevStep() {
  const t = TOPOLOGIES[currentTopoIdx];
  if (currentStep > 0) applyStep(t, currentStep - 1);
}

function firstStep() {
  stopPlay();
  const t = TOPOLOGIES[currentTopoIdx];
  spRuleCount = 0;
  renderGraph(t);
  applyStep(t, 0);
}

function lastStep() {
  stopPlay();
  const t = TOPOLOGIES[currentTopoIdx];
  applyStep(t, t.steps.length - 1);
}

function togglePlay() {
  isPlaying ? stopPlay() : startPlay();
}

function startPlay() {
  isPlaying = true;
  const btn = document.getElementById('pb-play-btn');
  btn.textContent = '⏸';
  btn.classList.add('playing');
  playTimer = setInterval(() => {
    const t = TOPOLOGIES[currentTopoIdx];
    if (currentStep < t.steps.length - 1) applyStep(t, currentStep + 1);
    else stopPlay();
  }, 2800);
}

function stopPlay() {
  isPlaying = false;
  clearInterval(playTimer);
  playTimer = null;
  const btn = document.getElementById('pb-play-btn');
  if (btn) { btn.textContent = '▶'; btn.classList.remove('playing'); }
}

function seekClick(e) {
  const rect  = document.getElementById('pb-track').getBoundingClientRect();
  const pct   = (e.clientX - rect.left) / rect.width;
  const t     = TOPOLOGIES[currentTopoIdx];
  const idx   = Math.round(pct * (t.steps.length - 1));
  applyStep(t, Math.max(0, Math.min(idx, t.steps.length - 1)));
}

// ────────────────────────────────────────────────────────────────
// KEYBOARD
// ────────────────────────────────────────────────────────────────
function onKey(e) {
  if (e.key === 'ArrowRight') nextStep();
  else if (e.key === 'ArrowLeft') prevStep();
  else if (e.key === ' ') { e.preventDefault(); togglePlay(); }
  else if (e.key === 'Home') firstStep();
  else if (e.key === 'End') lastStep();
}
