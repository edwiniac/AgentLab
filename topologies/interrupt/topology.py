"""
InterruptTopology — ER Triage with priority preemption.

New primitive: preemption with context save/restore.

When a higher-priority alert arrives while the handler is working on a
lower-priority task, the current task is suspended (context saved), the P1
is handled first, and the lower-priority task resumes (with env re-verification).

This is explicitly NOT a hierarchy. The Triage Nurse does not instruct the
Incident Commander. The Nurse's output is a priority signal; the Commander's
activation is driven by that signal, not by delegation.
"""
from __future__ import annotations

import asyncio
import logging
import time
import uuid

from core.agent import AgentDef
from core.cost import CostGuard, CostCeilingExceeded
from core.message import Message
from core.runtime import AgentRuntime, ExecutionContext
from core.topology import Problem, RunResult

from topologies.interrupt.agents import INCIDENT_COMMANDER, RESOLVER, TRIAGE_NURSE
from topologies.interrupt.preemption import (
    InterruptQueue, SavedContext, WorkItem,
    PRIORITY_P1, PRIORITY_P2,
)

log = logging.getLogger(__name__)

INTERRUPT_TIMEOUT_S = 120.0


class InterruptTopology:
    """
    Interrupt-driven / ER Triage topology.

    Problem type: "alert_stream"
    Payload: {
        "alerts": [
            {"alert_id": str, "title": str, "service": str, "severity": str,
             "description": str},
            ...
        ]
    }
    Output: resolution summaries for each processed alert.
    """

    name = "interrupt"

    def __init__(self, substrate, timeout_s: float = INTERRUPT_TIMEOUT_S) -> None:
        self._substrate = substrate
        self._timeout = timeout_s
        self.agents: list[AgentDef] = [TRIAGE_NURSE, INCIDENT_COMMANDER, RESOLVER]

    async def run(
        self,
        problem: Problem,
        runtime: AgentRuntime,
        cost_guard: CostGuard,
    ) -> RunResult:
        t0 = time.monotonic()
        messages: list[Message] = []
        metrics: dict = {
            "alerts_triaged": 0,
            "preemptions": 0,
            "p1_alerts": 0,
            "resolutions": {},
        }

        try:
            output = await asyncio.wait_for(
                self._execute_triage(problem, runtime, messages, metrics),
                timeout=self._timeout,
            )
            success = bool(output)
        except asyncio.TimeoutError:
            log.warning("[Interrupt] Global timeout reached")
            output = _format_partial(metrics)
            success = metrics["alerts_triaged"] > 0
        except Exception as exc:
            log.exception("[Interrupt] Pipeline failed for %s", problem.id)
            return RunResult(
                run_id=str(uuid.uuid4()),
                topology=self.name,
                problem_id=problem.id,
                success=False,
                output=None,
                cost_usd=cost_guard.spent,
                tokens_used=_total_tokens(runtime),
                messages=messages,
                wall_time_s=time.monotonic() - t0,
                model_versions_used=runtime.model_versions_used(),
                error=str(exc),
            )

        return RunResult(
            run_id=str(uuid.uuid4()),
            topology=self.name,
            problem_id=problem.id,
            success=success,
            output=output,
            cost_usd=cost_guard.spent,
            tokens_used=_total_tokens(runtime),
            messages=messages,
            wall_time_s=time.monotonic() - t0,
            topology_metrics=metrics,
            model_versions_used=runtime.model_versions_used(),
        )

    # ------------------------------------------------------------------
    # Internal triage loop
    # ------------------------------------------------------------------

    async def _execute_triage(
        self,
        problem: Problem,
        runtime: AgentRuntime,
        messages: list[Message],
        metrics: dict,
    ) -> str:
        alerts = problem.payload.get("alerts", [])
        queue = InterruptQueue()
        saved_contexts: list[SavedContext] = []
        resolutions: dict[str, str] = {}

        # Step 1: Triage all incoming alerts in parallel
        triage_tasks = [self._triage_alert(runtime, a, messages) for a in alerts]
        triage_results = await asyncio.gather(*triage_tasks, return_exceptions=True)

        # Enqueue triaged alerts by priority
        for i, tr in enumerate(triage_results):
            if isinstance(tr, CostCeilingExceeded):
                raise tr   # propagate — cost ceiling should terminate the run
            if isinstance(tr, Exception):
                log.warning("[Interrupt] Triage failed for alert %d: %s", i, tr)
                continue
            priority, alert = tr
            work = WorkItem(
                priority=priority,
                task_id=alerts[i]["alert_id"],
                description=alerts[i].get("title", ""),
                payload=alerts[i],
            )
            await queue.push(work)
            metrics["alerts_triaged"] += 1
            if priority == PRIORITY_P1:
                metrics["p1_alerts"] += 1

        messages.append(Message(
            sender_role="triage-nurse", recipient_role="incident-commander",
            content=f"Triaged {metrics['alerts_triaged']} alerts. Queue ready.",
        ))

        # Step 2: Process queue in priority order, with preemption simulation
        current_context: SavedContext | None = None

        while await queue.size() > 0:
            next_item = await queue.pop()
            if next_item is None:
                break

            # Check if this preempts a previously saved context
            if current_context and queue.is_preempted_by(
                current_context.work_item.priority, next_item.priority
            ):
                metrics["preemptions"] += 1
                log.info(
                    "[Interrupt] P%d '%s' preempts P%d '%s'",
                    next_item.priority, next_item.task_id,
                    current_context.work_item.priority, current_context.work_item.task_id,
                )
                messages.append(Message(
                    sender_role="interrupt-controller",
                    recipient_role="incident-commander",
                    content=f"PREEMPT: suspend {current_context.work_item.task_id}, handle P{next_item.priority} {next_item.task_id}",
                ))
                saved_contexts.append(current_context)

            # Handle the current work item
            resolution, notes = await self._handle_alert(
                runtime, next_item, current_context, messages
            )
            resolutions[next_item.task_id] = resolution
            metrics["resolutions"][next_item.task_id] = resolution[:100]
            current_context = None

        # Step 3: Resume any saved contexts
        for saved in saved_contexts:
            if saved.work_item.task_id not in resolutions:
                log.info("[Interrupt] Resuming suspended task %s", saved.work_item.task_id)
                messages.append(Message(
                    sender_role="interrupt-controller",
                    recipient_role="incident-commander",
                    content=f"RESUME: {saved.work_item.task_id} (was preempted by {saved.interrupted_by})",
                ))
                resolution, _ = await self._handle_alert(
                    runtime, saved.work_item, saved, messages
                )
                resolutions[saved.work_item.task_id] = resolution
                metrics["resolutions"][saved.work_item.task_id] = resolution[:100]

        return _format_output(resolutions, metrics)

    async def _triage_alert(
        self,
        runtime: AgentRuntime,
        alert: dict,
        messages: list[Message],
    ) -> tuple[int, dict]:
        """Run Triage Nurse on one alert. Returns (priority_int, alert)."""
        nurse_context = (
            f"Alert incoming:\n"
            f"  ID: {alert.get('alert_id', 'unknown')}\n"
            f"  Service: {alert.get('service', 'unknown')}\n"
            f"  Severity: {alert.get('severity', 'unknown')}\n"
            f"  Description: {alert.get('description', '')}\n"
        )
        out = await runtime.execute(
            TRIAGE_NURSE,
            ExecutionContext(messages=[Message("alert-stream", nurse_context)]),
        )
        text = out.message.content
        priority = _parse_triage_priority(text, alert.get("severity", "P3"))
        messages.append(Message(
            sender_role="triage-nurse",
            recipient_role="incident-commander",
            content=f"Triaged {alert.get('alert_id')}: {text[:100]}",
        ))
        return priority, alert

    async def _handle_alert(
        self,
        runtime: AgentRuntime,
        item: WorkItem,
        saved: SavedContext | None,
        messages: list[Message],
    ) -> tuple[str, str]:
        """Run Incident Commander + Resolver for one work item."""
        resume_note = ""
        if saved:
            resume_note = (
                f"\n\nNOTE: You were previously working on this task and were preempted.\n"
                f"Previous progress: {saved.progress_notes}\n"
                f"Re-verify current environment state before continuing.\n"
            )

        runbook = self._substrate.get_runbook(item.payload.get("service", "").replace("-", "_"))

        commander_context = (
            f"P{item.priority} alert: {item.description}\n"
            f"Alert ID: {item.task_id}\n"
            f"Service: {item.payload.get('service', 'unknown')}\n"
            f"Details: {item.payload.get('description', '')}\n"
            f"Runbook:\n{runbook}{resume_note}"
        )
        commander_out = await runtime.execute(
            INCIDENT_COMMANDER,
            ExecutionContext(messages=[Message("triage-nurse", commander_context)]),
        )
        plan = commander_out.message.content
        messages.append(Message(
            sender_role="incident-commander", recipient_role="resolver",
            content=plan[:200],
        ))

        resolver_out = await runtime.execute(
            RESOLVER,
            ExecutionContext(messages=[Message("incident-commander", plan)]),
        )
        resolution = resolver_out.message.content
        messages.append(Message(
            sender_role="resolver", recipient_role="incident-commander",
            content=resolution[:200],
        ))
        return resolution, plan[:200]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _parse_triage_priority(text: str, severity_hint: str = "P3") -> int:
    for line in text.splitlines():
        l = line.strip().upper()
        if l.startswith("PRIORITY:"):
            part = l.split(":", 1)[1].strip()
            for p, v in [("P1", 1), ("P2", 2), ("P3", 3), ("P4", 4)]:
                if p in part:
                    return v
    # Fallback from severity hint
    mapping = {"P1": 1, "CRITICAL": 1, "P2": 2, "HIGH": 2, "P3": 3, "MEDIUM": 3, "P4": 4, "LOW": 4}
    return mapping.get(severity_hint.upper(), 3)


def _format_output(resolutions: dict[str, str], metrics: dict) -> str:
    lines = ["# Triage Summary\n"]
    lines.append(f"Alerts triaged: {metrics['alerts_triaged']}  "
                 f"P1s: {metrics['p1_alerts']}  "
                 f"Preemptions: {metrics['preemptions']}\n")
    for task_id, resolution in resolutions.items():
        lines.append(f"## {task_id}\n{resolution}\n")
    return "\n".join(lines)


def _format_partial(metrics: dict) -> str:
    return f"[TIMEOUT] Partial triage: {metrics['alerts_triaged']} alerts processed."


def _total_tokens(runtime: AgentRuntime) -> int:
    return sum(e["tokens_in"] + e["tokens_out"] for e in runtime.call_log)
