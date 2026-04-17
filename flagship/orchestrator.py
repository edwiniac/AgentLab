"""
FlagshipOrchestrator — drives a single Meridian P1 incident through all 7 topologies
in the canonical sequence, streaming SSE events for each step.

Sequence:
  1. Interrupt   — triage the live P1 alert
  2. Swarm       — log-sea reconnaissance
  3. Adversarial — debate the proposed remediation
  4. Master-Apprentice — write the fix
  5. Blackboard  — synthesise cross-system root cause
  6. Hierarchy   — draft the customer-facing incident report
  7. Market      — route follow-up tickets to specialists
"""
from __future__ import annotations

import asyncio
import json
import logging
import time
import uuid
from typing import AsyncIterator

from core.adapters.mock_adapter import MockAdapter
from core.cost import CostGuard
from core.router import ModelRouter
from core.runtime import AgentRuntime, LLMResponse, MockAdapterFactory
from core.topology import Problem
from meridian.substrate import MeridianSubstrate

from topologies.adversarial.topology import AdversarialTopology
from topologies.blackboard.topology import BlackboardTopology
from topologies.hierarchy.topology import HierarchyTopology
from topologies.interrupt.topology import InterruptTopology
from topologies.market.topology import MarketTopology
from topologies.master_apprentice.topology import MasterApprenticeTopology
from topologies.swarm.log_sea import generate_incident_log_sea, segments_to_problem_payload
from topologies.swarm.topology import SwarmTopology

log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# SSE event helpers
# ---------------------------------------------------------------------------

def _event(type_: str, **data) -> str:
    payload = json.dumps({"type": type_, **data})
    return f"data: {payload}\n\n"


# ---------------------------------------------------------------------------
# Demo mock responses  (used when DEMO_MODE=True — no API keys required)
# ---------------------------------------------------------------------------

def _demo_responses_interrupt() -> list[LLMResponse]:
    return [
        LLMResponse("PRIORITY: P1\nSERVICE: api-gateway\nNOTE: Memory exhaustion causing service restarts.", [], 30, 20, 0.001, "end_turn"),
        LLMResponse("IMMEDIATE ACTIONS: kubectl rollout restart deploy/api-gateway\nINVESTIGATION: Check memory metrics\nESCALATION: Page @infra-oncall", [], 80, 60, 0.002, "end_turn"),
        LLMResponse("Resolution: Rolled back rate-limiter to v2.1.3. Memory usage normalised. Service restored at 03:12 UTC.", [], 80, 60, 0.002, "end_turn"),
    ]


def _demo_responses_swarm(n_segments: int) -> list[LLMResponse]:
    responses = []
    for i in range(min(n_segments, 5)):
        responses.append(LLMResponse(
            "", [{"name": "annotate_anomaly", "call_id": f"ann{i}",
                  "input": {"anomaly_type": "oom" if i < 2 else "null_trace",
                             "evidence": "high error rate" if i < 2 else "no anomaly",
                             "score": 0.85 if i < 2 else 0.0}}],
            30, 10, 0.001, "tool_use",
        ))
        responses.append(LLMResponse("Trail annotated.", [], 10, 5, 0.0, "end_turn"))
    responses.append(LLMResponse(
        "Scout reconnaissance complete. High-density anomaly cluster found in api-gateway "
        "(02:47-02:55 UTC). Auth-service shows cascade failures at 02:51. Root indicator: "
        "OOM kills in rate-limiter process.",
        [], 200, 150, 0.004, "end_turn",
    ))
    return responses


def _demo_responses_adversarial() -> list[LLMResponse]:
    return [
        LLMResponse(
            "PROSECUTION: Rolling back to v2.1.3 without fixing the root cause (memory leak in "
            "connection pool) risks recurrence within hours. The leak is still present in the "
            "codebase. VERDICT: REJECT immediate rollback — fix the leak first.",
            [], 120, 80, 0.002, "end_turn",
        ),
        LLMResponse(
            "DEFENSE: The P1 is ongoing — customers are affected now. Rollback stops the bleeding "
            "immediately. PR #1847 (the fix) is already drafted. We merge the fix in the next "
            "30-minute window after rollback stabilises. VERDICT: APPROVE staged rollback + fix.",
            [], 120, 80, 0.002, "end_turn",
        ),
        LLMResponse("", [{"name": "render_verdict", "call_id": "v1", "input": {
            "prosecution_strength": 6.0, "defense_strength": 8.0,
            "prosecution_key_point": "Root cause still present after rollback",
            "defense_key_point": "Staged approach: stop bleeding now, fix immediately after",
            "verdict": "conditional",
            "conditions": ["Fix PR #1847 must merge within 2 hours of rollback", "Add OOM alert threshold"],
            "reasoning": "Defense's staged approach is operationally sound. Risk of recurrence is real but manageable with conditions.",
        }}], 200, 10, 0.005, "tool_use"),
        LLMResponse(
            "VERDICT: CONDITIONAL — proceed with rollback to v2.1.3 immediately. "
            "PR #1847 (connection pool fix) must merge within 2 hours. "
            "Add OOM memory alert at 80% threshold before next deployment.",
            [], 200, 120, 0.004, "end_turn",
        ),
    ]


def _demo_responses_master_apprentice() -> list[LLMResponse]:
    return [
        LLMResponse(
            "Draft fix: update connection pool config to add max_connections=50 and "
            "connection_timeout=5000ms. Add circuit breaker.",
            [], 80, 60, 0.001, "end_turn",
        ),
        LLMResponse(
            "ADD_RULE: Always include unit test that exercises the pool exhaustion boundary\n"
            "ADD_RULE: Connection timeout must be lower than upstream service timeout",
            [], 60, 40, 0.001, "end_turn",
        ),
        LLMResponse(
            "UNDERSTOOD: I need a test that fills the pool to capacity and verifies graceful rejection\n"
            "UNDERSTOOD: Timeout ordering matters — pool timeout < upstream timeout to fail fast\n\n"
            "Revised fix: max_connections=50, connection_timeout=4500ms (below 5s upstream), "
            "plus a pool exhaustion test that verifies 503 is returned when pool is full.",
            [], 100, 80, 0.002, "end_turn",
        ),
        LLMResponse("APPROVE — both rules correctly applied.", [], 40, 20, 0.001, "end_turn"),
    ]


def _demo_responses_blackboard(n_ks: int = 4) -> list[LLMResponse]:
    findings = [
        ("timeline", "OOM kill in rate-limiter at 02:47 UTC caused api-gateway pod restart loop", "kubectl logs show OOM events every 47 seconds"),
        ("performance", "Request error rate hit 68% peak at 02:51 UTC; 95th percentile latency 12s", "Datadog metrics from alert ALT-2024-001"),
        ("security", "No CVE or unauthorised access detected; OOM is operational not security", "Threat intel scan clean; no anomalous auth patterns"),
        ("dependency", "Auth-service cascade failure started 4 minutes after api-gateway OOM — confirmed downstream propagation", "Service mesh traces show auth-service 503s beginning 02:51"),
    ]
    responses = []
    for domain, finding, evidence in findings[:n_ks]:
        responses.append(LLMResponse(
            f"DOMAIN: {domain}\nFINDING: {finding}\nEVIDENCE: {evidence}",
            [], 60, 40, 0.001, "end_turn",
        ))
    responses.append(LLMResponse(
        "ROOT CAUSE: Memory leak in connection pool manager (introduced in v2.1.4, PR #1847) "
        "caused OOM kills in the api-gateway rate-limiter process at 02:47 UTC. "
        "Cascading failure propagated to auth-service 4 minutes later.\n\n"
        "TIMELINE: 02:47 OOM kills begin → 02:51 auth-service 503s → 02:55 P1 declared → "
        "03:12 rollback to v2.1.3 → 03:22 full recovery.\n\n"
        "CONTRIBUTING FACTORS: No memory exhaustion alert configured; connection pool unbounded.\n\n"
        "RECOMMENDED ACTIONS: (1) Merge PR #1847 fix within 2h, (2) Add OOM alert at 80%, "
        "(3) Add connection pool exhaustion test, (4) Load test before v2.1.4 re-deployment.",
        [], 200, 150, 0.004, "end_turn",
    ))
    return responses


def _demo_responses_hierarchy() -> list[LLMResponse]:
    editorial_plan = json.dumps({
        "sections": [
            {"title": "What Happened", "reporter_angle": "The outage timeline and customer impact",
             "key_questions": ["What failed?", "How many customers affected?", "How long?"]},
            {"title": "What We Did", "reporter_angle": "Response and resolution steps",
             "key_questions": ["How was it resolved?", "How long did it take?"]},
            {"title": "What We're Doing", "reporter_angle": "Prevention measures",
             "key_questions": ["What prevents recurrence?"]},
        ],
        "publication_goal": "Inform customers with transparency and confidence.",
    })
    fc_pass = json.dumps({"claims": [], "overall": "PASS", "failed_claims": []})
    return [
        LLMResponse(editorial_plan, [], 150, 100, 0.003, "end_turn"),
        LLMResponse("SECTION 1: What Happened — timeline focus\nSECTION 2: What We Did — response\nSECTION 3: What We're Doing — prevention", [], 80, 50, 0.001, "end_turn"),
        LLMResponse("Between 02:47 and 03:22 UTC on [date], approximately 12% of API requests experienced errors or elevated latency. The incident affected customers using our metrics ingestion and alerting APIs.", [], 100, 70, 0.002, "end_turn"),
        LLMResponse("Our on-call team identified and resolved the issue by rolling back a recent deployment at 03:12 UTC. Full service recovery was confirmed at 03:22 UTC — 35 minutes after initial detection.", [], 100, 70, 0.002, "end_turn"),
        LLMResponse("We have already patched the underlying memory management issue and will re-deploy the fix after additional load testing. We are also adding automated memory exhaustion alerts to detect this class of issue faster in future.", [], 100, 70, 0.002, "end_turn"),
        LLMResponse(fc_pass, [], 60, 30, 0.001, "end_turn"),
        LLMResponse(fc_pass, [], 60, 30, 0.001, "end_turn"),
        LLMResponse(fc_pass, [], 60, 30, 0.001, "end_turn"),
        LLMResponse("# Service Disruption — Meridian API\n\n**What Happened**\n\nBetween 02:47 and 03:22 UTC, 12% of API requests experienced errors...\n\n**What We Did**\n\nOur team identified and rolled back the change at 03:12 UTC...\n\n**What We're Doing**\n\nThe root cause has been patched and awaits load testing before re-deployment...", [], 200, 120, 0.003, "end_turn"),
        LLMResponse("# Service Disruption — Meridian Observability API\n\nOn [date], between 02:47 and 03:22 UTC (35 minutes), some customers experienced errors when using Meridian's metrics ingestion and alerting APIs. Approximately 12% of requests were affected.\n\n## What Happened\n\nA deployment introduced a memory management issue in a traffic handling component. Under load, this caused the component to restart repeatedly, resulting in elevated error rates.\n\n## What We Did\n\nOur on-call team was paged automatically and identified the issue within minutes. We rolled back the deployment at 03:12 UTC and confirmed full service recovery at 03:22 UTC.\n\n## What We're Doing\n\nThe underlying issue has been fixed in a patch that will be deployed after additional load testing this week. We are also adding automated memory alerts to detect this class of issue before it affects customers.", [], 250, 180, 0.004, "end_turn"),
        LLMResponse("APPROVED: The report is accurate, appropriately transparent, and pitched correctly for a technical customer audience.", [], 50, 20, 0.001, "end_turn"),
    ]


def _demo_responses_market() -> list[LLMResponse]:
    def bid(amount, conf):
        return [{"name": "submit_bid", "call_id": f"b{amount}", "input": {"amount": amount, "confidence": conf, "rationale": "good match"}}]
    responses = []
    # 3 tasks × (5 bids + execution)
    bid_sets = [
        [(50, 0.9), (80, 0.5), (60, 0.4), (70, 0.3), (40, 0.4)],  # security task: sec wins
        [(80, 0.4), (40, 0.9), (60, 0.5), (70, 0.3), (40, 0.4)],  # db task: db wins
        [(80, 0.4), (80, 0.4), (60, 0.9), (70, 0.3), (40, 0.4)],  # app task: app wins
    ]
    exec_responses = [
        "Security ticket resolved: patched OOM alert configuration, enabled at 80% threshold. PR reviewed.",
        "Database ticket resolved: added connection pool exhaustion monitoring. Max pool size validated.",
        "Application ticket resolved: load test scenario added for connection pool boundary. 100% pass.",
    ]
    for bids_for_task, exec_resp in zip(bid_sets, exec_responses):
        for amount, conf in bids_for_task:
            responses.append(LLMResponse("", bid(amount, conf), 30, 10, 0.001, "tool_use"))
            responses.append(LLMResponse("Bid recorded.", [], 5, 5, 0.0, "end_turn"))
        responses.append(LLMResponse(exec_resp, [], 80, 60, 0.002, "end_turn"))
    return responses


# ---------------------------------------------------------------------------
# Flagship Orchestrator
# ---------------------------------------------------------------------------

class FlagshipOrchestrator:
    """
    Runs a complete Meridian incident through all 7 topologies in sequence.
    Yields SSE-formatted event strings as it progresses.
    """

    TOPOLOGY_META = [
        ("interrupt",          "⚡ ER Triage",             "Triage the live P1 alert"),
        ("swarm",              "🐜 Log Reconnaissance",    "Scout the log sea for anomalies"),
        ("adversarial",        "⚖️  Remediation Debate",    "Debate the proposed fix"),
        ("master-apprentice",  "🎓 Write the Fix",         "Mentor writes the patch"),
        ("blackboard",         "🔬 Root Cause Synthesis",  "Council synthesises findings"),
        ("hierarchy",          "📰 Incident Report",       "Draft the customer communication"),
        ("market",             "🏪 Ticket Routing",        "Route follow-ups to specialists"),
    ]

    def __init__(self, demo_mode: bool = True, cost_ceiling_usd: float = 5.0) -> None:
        self._demo = demo_mode
        self._ceiling = cost_ceiling_usd
        self._substrate = MeridianSubstrate(seed=42)

    async def stream(self, incident_id: str = "inc-2024-001") -> AsyncIterator[str]:
        run_id = str(uuid.uuid4())[:8]
        t0 = time.monotonic()
        total_cost = 0.0
        total_tokens = 0

        inc = next(
            (i for i in self._substrate.get_incidents() if i.id == incident_id),
            self._substrate.get_incidents()[0],
        )

        yield _event("run:start",
                     run_id=run_id,
                     incident_id=inc.id,
                     incident_title=inc.title,
                     incident_severity=inc.severity.value,
                     topologies=[m[0] for m in self.TOPOLOGY_META])

        # Announce all topology cards up front as pending
        for topo_id, label, description in self.TOPOLOGY_META:
            yield _event("topology:pending",
                         topology=topo_id, label=label, description=description)

        # Shared artefacts passed between stages
        triage_summary = ""
        swarm_analysis = ""
        remediation_verdict = ""
        fix_patch = ""
        rca_synthesis = ""

        for topo_id, label, description in self.TOPOLOGY_META:
            yield _event("topology:start", topology=topo_id, label=label)
            t_stage = time.monotonic()

            try:
                result = await self._run_topology(
                    topo_id, inc, triage_summary, swarm_analysis,
                    remediation_verdict, fix_patch, rca_synthesis,
                )

                # Stream the messages from this topology
                for msg in result.messages[:20]:  # cap at 20 for UI
                    if msg.content:
                        yield _event("message",
                                     topology=topo_id,
                                     sender=msg.sender_role or "system",
                                     recipient=msg.recipient_role or "—",
                                     text=str(msg.content)[:300])
                        await asyncio.sleep(0.05)  # pacing for visual effect

                output = str(result.output or "")
                total_cost += result.cost_usd
                total_tokens += result.tokens_used

                yield _event("topology:complete",
                             topology=topo_id,
                             output=output[:1500],
                             cost_usd=round(result.cost_usd, 4),
                             tokens=result.tokens_used,
                             wall_time_s=round(time.monotonic() - t_stage, 2),
                             metrics=result.topology_metrics or {})

                # Carry forward key artefacts
                if topo_id == "interrupt":
                    triage_summary = output[:500]
                elif topo_id == "swarm":
                    swarm_analysis = output[:500]
                elif topo_id == "adversarial":
                    remediation_verdict = output[:500]
                elif topo_id == "master-apprentice":
                    fix_patch = output[:500]
                elif topo_id == "blackboard":
                    rca_synthesis = output[:500]

            except Exception as exc:
                log.exception("Topology %s failed", topo_id)
                yield _event("topology:error", topology=topo_id, error=str(exc)[:300])

        yield _event("run:complete",
                     run_id=run_id,
                     total_cost_usd=round(total_cost, 4),
                     total_tokens=total_tokens,
                     wall_time_s=round(time.monotonic() - t0, 2))

    # ------------------------------------------------------------------
    # Per-topology runners
    # ------------------------------------------------------------------

    async def _run_topology(self, topo_id: str, inc, triage_summary, swarm_analysis,
                             remediation_verdict, fix_patch, rca_synthesis):
        if self._demo:
            return await self._run_demo_topology(
                topo_id, inc, triage_summary, swarm_analysis,
                remediation_verdict, fix_patch, rca_synthesis,
            )
        return await self._run_live_topology(
            topo_id, inc, triage_summary, swarm_analysis,
            remediation_verdict, fix_patch, rca_synthesis,
        )

    async def _run_demo_topology(self, topo_id, inc, triage_summary, swarm_analysis,
                                  remediation_verdict, fix_patch, rca_synthesis):
        guard = CostGuard(ceiling_usd=self._ceiling)
        router = ModelRouter.mock()

        if topo_id == "interrupt":
            adapter = MockAdapter(_demo_responses_interrupt())
            rt = AgentRuntime(router=router, cost_guard=guard, adapter_factory=MockAdapterFactory(adapter))
            topo = InterruptTopology(self._substrate)
            problem = Problem("flagship-interrupt", "alert_stream", payload={
                "alerts": [{
                    "alert_id": inc.id.replace("inc", "ALT"),
                    "title": inc.title,
                    "service": inc.affected_services[0] if inc.affected_services else "api-gateway",
                    "severity": inc.severity.value,
                    "description": inc.root_cause or inc.title,
                }]
            })

        elif topo_id == "swarm":
            segments = generate_incident_log_sea(n_segments=8, seed=42)
            payload = segments_to_problem_payload(segments)
            adapter = MockAdapter(_demo_responses_swarm(min(8, 5)))
            rt = AgentRuntime(router=router, cost_guard=guard, adapter_factory=MockAdapterFactory(adapter))
            topo = SwarmTopology(analyst_threshold=2.0, timeout_s=30.0)
            problem = Problem("flagship-swarm", "log_recon", payload=payload)

        elif topo_id == "adversarial":
            adapter = MockAdapter(_demo_responses_adversarial())
            rt = AgentRuntime(router=router, cost_guard=guard, adapter_factory=MockAdapterFactory(adapter))
            topo = AdversarialTopology(self._substrate, rebuttal_rounds=0)
            problem = Problem("flagship-adversarial", "pr_review", payload={
                "subject": "Rollback api-gateway to v2.1.3 and apply PR #1847 fix",
                "pr_id": "pr-1847",
                "incident_id": inc.id,
                "focus": "security",
            })

        elif topo_id == "master-apprentice":
            adapter = MockAdapter(_demo_responses_master_apprentice())
            rt = AgentRuntime(router=router, cost_guard=guard, adapter_factory=MockAdapterFactory(adapter))
            topo = MasterApprenticeTopology(self._substrate, max_iterations=3)
            problem = Problem("flagship-ma", "mentored_task", payload={
                "task": "Write the connection pool fix for PR #1847: bound max_connections, add timeout, add exhaustion test.",
                "context": f"Incident: {inc.title}. Verdict: {remediation_verdict[:200]}",
                "criteria": "Must include: max_connections bound, connection_timeout < upstream timeout, pool exhaustion unit test.",
            })

        elif topo_id == "blackboard":
            adapter = MockAdapter(_demo_responses_blackboard(4))
            rt = AgentRuntime(router=router, cost_guard=guard, adapter_factory=MockAdapterFactory(adapter))
            topo = BlackboardTopology(self._substrate, convergence_threshold=3, max_rounds=2)
            problem = Problem("flagship-blackboard", "root_cause_analysis", payload={
                "incident_id": inc.id,
                "context": f"Triage: {triage_summary[:200]}\nScout findings: {swarm_analysis[:200]}",
            })

        elif topo_id == "hierarchy":
            adapter = MockAdapter(_demo_responses_hierarchy())
            rt = AgentRuntime(router=router, cost_guard=guard, adapter_factory=MockAdapterFactory(adapter))
            topo = HierarchyTopology(self._substrate)
            problem = Problem("flagship-hierarchy", "incident_report", payload={
                "incident_id": inc.id,
                "word_limit": 400,
                "target_audience": "customer",
                "context": rca_synthesis[:300],
            })

        elif topo_id == "market":
            adapter = MockAdapter(_demo_responses_market())
            rt = AgentRuntime(router=router, cost_guard=guard, adapter_factory=MockAdapterFactory(adapter))
            topo = MarketTopology(self._substrate)
            problem = Problem("flagship-market", "ticket_routing", payload={
                "tasks": [
                    {"task_id": "tkf-001", "description": "Add OOM memory alert at 80% threshold", "topic": "security", "urgency": "high"},
                    {"task_id": "tkf-002", "description": "Validate connection pool max_connections in staging", "topic": "database", "urgency": "high"},
                    {"task_id": "tkf-003", "description": "Add pool exhaustion test to CI pipeline", "topic": "application", "urgency": "medium"},
                ]
            })
        else:
            raise ValueError(f"Unknown topology: {topo_id}")

        return await topo.run(problem, rt, guard)

    async def _run_live_topology(self, *args, **kwargs):
        raise NotImplementedError("Live mode requires API keys — set DEMO_MODE=False and configure providers.")
