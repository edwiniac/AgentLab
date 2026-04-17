"""
AdversarialTopology — Infrastructure security tribunal.

Three agents: Prosecutor argues REJECT, Defender argues APPROVE, Judge evaluates.
Prosecutor and Defender never communicate. All information flow goes through the
Judge (i.e., through the topology orchestrator). The Judge is forced to evaluate
both sides using a structured render_verdict tool before rendering a conclusion.
"""
from __future__ import annotations

import asyncio
import json
import logging
import time
import uuid

from core.agent import AgentDef
from core.cost import CostGuard
from core.message import Message
from core.runtime import AgentRuntime, ExecutionContext
from core.topology import Problem, RunResult

from topologies.adversarial.agents import DEFENDER, JUDGE, PROSECUTOR
from topologies.adversarial.tools import make_evidence_tools, make_judge_tools

log = logging.getLogger(__name__)

MAX_REBUTTAL_ROUNDS = 1         # default: one rebuttal round after opening arguments


class AdversarialTopology:
    """
    Adversarial / Tribunal topology.

    Problem type: "pr_review"
    Payload: {
        "subject":      str,            # one-line description of what is under review
        "pr_id":        str | None,     # Meridian PR to evaluate
        "incident_id":  str | None,     # related incident for context
        "focus":        str | None,     # security | stability | cost | general
    }
    Output: Judge's verdict text + structured verdict in topology_metrics.
    """

    name = "adversarial"

    def __init__(self, substrate, rebuttal_rounds: int = MAX_REBUTTAL_ROUNDS) -> None:
        self._substrate = substrate
        self._rebuttal_rounds = rebuttal_rounds
        self.agents: list[AgentDef] = [PROSECUTOR, DEFENDER, JUDGE]

    async def run(
        self,
        problem: Problem,
        runtime: AgentRuntime,
        cost_guard: CostGuard,
    ) -> RunResult:
        t0 = time.monotonic()
        messages: list[Message] = []
        metrics: dict = {
            "argument_rounds": 0,
            "verdict": None,
            "prosecution_strength": None,
            "defense_strength": None,
        }

        try:
            case_context = _build_case_context(problem, self._substrate)

            # Stage 1: Opening arguments — both sides run in parallel, independently.
            pro_tools = make_evidence_tools(self._substrate)
            def_tools = make_evidence_tools(self._substrate)

            pro_out, def_out = await asyncio.gather(
                _run_side(runtime, PROSECUTOR, pro_tools, case_context, "opening"),
                _run_side(runtime, DEFENDER, def_tools, case_context, "opening"),
            )
            pro_arg = pro_out.message.content
            def_arg = def_out.message.content

            messages.append(Message(sender_role="prosecution", recipient_role="judge", content=pro_arg))
            messages.append(Message(sender_role="defense", recipient_role="judge", content=def_arg))
            metrics["argument_rounds"] = 1

            # Stage 2: Rebuttal round(s).
            # Each side receives a Judge-relayed summary of the opponent's argument.
            # No direct prosecution↔defense communication.
            for _ in range(self._rebuttal_rounds):
                pro_rebuttal_out, def_rebuttal_out = await asyncio.gather(
                    _run_side(
                        runtime, PROSECUTOR, make_evidence_tools(self._substrate),
                        _rebuttal_context(case_context, pro_arg, def_arg, "prosecution"),
                        "rebuttal",
                    ),
                    _run_side(
                        runtime, DEFENDER, make_evidence_tools(self._substrate),
                        _rebuttal_context(case_context, def_arg, pro_arg, "defense"),
                        "rebuttal",
                    ),
                )
                pro_arg = pro_arg + "\n\n[REBUTTAL]\n" + pro_rebuttal_out.message.content
                def_arg = def_arg + "\n\n[REBUTTAL]\n" + def_rebuttal_out.message.content
                messages.append(Message(
                    sender_role="prosecution", recipient_role="judge",
                    content=pro_rebuttal_out.message.content,
                ))
                messages.append(Message(
                    sender_role="defense", recipient_role="judge",
                    content=def_rebuttal_out.message.content,
                ))
                metrics["argument_rounds"] += 1

            # Stage 3: Structured judge evaluation.
            verdict_text, verdict_data = await self._run_judge(
                runtime, case_context, pro_arg, def_arg
            )
            messages.append(Message(sender_role="judge", recipient_role=None, content=verdict_text))

            metrics["verdict"] = verdict_data.get("verdict", "unknown")
            metrics["prosecution_strength"] = verdict_data.get("prosecution_strength")
            metrics["defense_strength"] = verdict_data.get("defense_strength")
            metrics["prosecution_key_point"] = verdict_data.get("prosecution_key_point", "")
            metrics["defense_key_point"] = verdict_data.get("defense_key_point", "")
            metrics["conditions"] = verdict_data.get("conditions", [])

            success = bool(verdict_text and len(verdict_text) > 20)
            output = verdict_text

        except Exception as exc:
            log.exception("[Adversarial] Pipeline failed for %s", problem.id)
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

    async def _run_judge(
        self,
        runtime: AgentRuntime,
        case_context: str,
        pro_arg: str,
        def_arg: str,
    ) -> tuple[str, dict]:
        verdict_store: dict = {}
        judge_tools = make_judge_tools(self._substrate, verdict_store)
        judge = JUDGE.evolve(tools=judge_tools)

        dossier = _format_dossier(case_context, pro_arg, def_arg)
        out = await runtime.execute(
            judge,
            ExecutionContext(messages=[Message(sender_role="tribunal", content=dossier)]),
        )

        if not verdict_store:
            log.warning("[Adversarial] Judge did not call render_verdict — parsing from text")
            verdict_store = _parse_verdict_from_text(out.message.content)

        return out.message.content, verdict_store


# ---------------------------------------------------------------------------
# Context builders
# ---------------------------------------------------------------------------

def _build_case_context(problem: Problem, substrate) -> str:
    parts = [f"SUBJECT OF REVIEW: {problem.payload.get('subject', problem.id)}"]
    focus = problem.payload.get("focus", "general")
    parts.append(f"REVIEW FOCUS: {focus}")

    pr_id = problem.payload.get("pr_id")
    if pr_id:
        prs = substrate.get_prs()
        match = next((p for p in prs if p.id == pr_id), None)
        if match:
            parts.append("\n--- PULL REQUEST ---\n" + match.to_prompt())

    incident_id = problem.payload.get("incident_id")
    if incident_id:
        incidents = substrate.get_incidents()
        match = next((i for i in incidents if i.id == incident_id), None)
        if match:
            parts.append("\n--- RELATED INCIDENT ---\n" + match.to_prompt())

    threat_items = substrate.get_threat_intel()
    if threat_items:
        intel_text = "\n".join(t.to_prompt() for t in threat_items[:3])
        parts.append(f"\n--- RELEVANT THREAT INTEL (top 3) ---\n{intel_text}")

    return "\n\n".join(parts)


def _rebuttal_context(
    case_context: str,
    own_opening: str,
    opponent_summary: str,
    side: str,
) -> str:
    opponent = "Defense" if side == "prosecution" else "Prosecution"
    return (
        f"{case_context}\n\n"
        f"--- YOUR OPENING ARGUMENT ---\n{own_opening}\n\n"
        f"--- {opponent.upper()}'S OPENING ARGUMENT (relayed by Judge) ---\n"
        f"{opponent_summary}\n\n"
        f"You now have the opportunity to rebut. Address the {opponent}'s specific claims "
        f"with evidence. Do not repeat your opening — only address new points or counter-evidence."
    )


def _format_dossier(case_context: str, pro_arg: str, def_arg: str) -> str:
    return (
        f"=== TRIBUNAL DOSSIER ===\n\n"
        f"{case_context}\n\n"
        f"=== PROSECUTION'S ARGUMENT ===\n{pro_arg}\n\n"
        f"=== DEFENSE'S ARGUMENT ===\n{def_arg}\n\n"
        f"=== JUDGE'S TASK ===\n"
        f"Evaluate both arguments. Call render_verdict with independent scores for each side, "
        f"then write your plain-text verdict for the record."
    )


# ---------------------------------------------------------------------------
# Agent runner helpers
# ---------------------------------------------------------------------------

async def _run_side(
    runtime: AgentRuntime,
    agent_def,
    tools,
    context_text: str,
    stage: str,
) -> "AgentOutput":
    agent = agent_def.evolve(tools=tools)
    return await runtime.execute(
        agent,
        ExecutionContext(messages=[Message(
            sender_role="tribunal",
            content=context_text,
        )]),
    )


# ---------------------------------------------------------------------------
# Verdict parsing (fallback if judge skips render_verdict tool)
# ---------------------------------------------------------------------------

def _parse_verdict_from_text(text: str) -> dict:
    """
    Last-resort: attempt to extract verdict from free-form judge text.
    Returns a minimal dict; prosecution/defense strengths default to None.
    """
    lower = text.lower()
    if "approve" in lower and "reject" not in lower:
        verdict = "approve"
    elif "reject" in lower:
        verdict = "reject"
    elif "conditional" in lower:
        verdict = "conditional"
    else:
        verdict = "unknown"
    return {
        "verdict": verdict,
        "prosecution_strength": None,
        "defense_strength": None,
        "prosecution_key_point": "",
        "defense_key_point": "",
        "conditions": [],
        "reasoning": text[:500],
    }


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _total_tokens(runtime: AgentRuntime) -> int:
    return sum(e["tokens_in"] + e["tokens_out"] for e in runtime.call_log)
