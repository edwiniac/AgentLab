"""
MasterApprenticeTopology — Iterative mentorship with intra-run prompt evolution.

New primitive: self-modification. The Apprentice's system prompt evolves within
a single run based on Master feedback. Each iteration the Apprentice produces
output, the Master evaluates it, emits rule updates, and the Apprentice's prompt
is mutated before the next attempt.

This is not hierarchy: the Master evaluates and suggests; the Apprentice
decides what to internalise (by restating rules). The Master cannot force
the Apprentice to use specific words — only to demonstrate understanding.
"""
from __future__ import annotations

import logging
import time
import uuid

from core.agent import AgentDef
from core.cost import CostGuard
from core.message import Message
from core.runtime import AgentRuntime, ExecutionContext
from core.topology import Problem, RunResult

from topologies.master_apprentice.agents import MASTER_BASE, APPRENTICE_BASE_PROMPT, make_apprentice
from topologies.master_apprentice.prompt_evolution import (
    PromptEvolutionState,
    parse_master_feedback,
    parse_restatement,
)

log = logging.getLogger(__name__)

MAX_ITERATIONS = 5
APPROVED_SIGNAL = "APPROVE"


class MasterApprenticeTopology:
    """
    Master-Apprentice topology.

    Problem type: "mentored_task"
    Payload: {
        "task":        str,   # the assignment
        "context":     str,   # Meridian context (incident, PR, etc.)
        "criteria":    str,   # what "good" looks like — used by Master for evaluation
        "max_iter":    int,   # optional override of MAX_ITERATIONS
    }
    Output: Apprentice's final (approved or best-effort) output text.
    """

    name = "master-apprentice"

    def __init__(self, substrate, max_iterations: int = MAX_ITERATIONS) -> None:
        self._substrate = substrate
        self._max_iter = max_iterations
        self.agents: list[AgentDef] = [MASTER_BASE, make_apprentice()]

    async def run(
        self,
        problem: Problem,
        runtime: AgentRuntime,
        cost_guard: CostGuard,
    ) -> RunResult:
        t0 = time.monotonic()
        messages: list[Message] = []
        max_iter = problem.payload.get("max_iter", self._max_iter)

        evolution = PromptEvolutionState(
            base_prompt=APPRENTICE_BASE_PROMPT,
        )

        metrics: dict = {
            "iterations_run": 0,
            "rules_added": 0,
            "rules_removed": 0,
            "approved_at_iteration": None,
            "compressions": 0,
            "final_rule_count": 0,
            "restatement_count": 0,
        }

        last_output = ""
        approved = False

        try:
            for iteration in range(1, max_iter + 1):
                evolution.iteration = iteration
                log.info("[MA] Iteration %d/%d — %d rules in prompt", iteration, max_iter, len(evolution.learned_rules))

                # --- Apprentice attempts the task ---
                apprentice = make_apprentice(evolution.current_prompt())
                task_context = _build_task_context(problem, iteration, evolution)
                apprentice_out = await runtime.execute(
                    apprentice,
                    ExecutionContext(messages=[Message("master", task_context)]),
                )
                last_output = apprentice_out.message.content
                messages.append(Message(
                    sender_role="apprentice", recipient_role="master",
                    content=last_output[:300],
                ))

                # Count restatements (meaningful only on iteration > 1)
                if iteration > 1:
                    restatements = parse_restatement(last_output)
                    metrics["restatement_count"] += len(restatements)

                # --- Master evaluates ---
                master_context = _build_master_context(problem, last_output, evolution, iteration)
                master_out = await runtime.execute(
                    MASTER_BASE,
                    ExecutionContext(messages=[Message("apprentice", master_context)]),
                )
                feedback = master_out.message.content
                messages.append(Message(
                    sender_role="master", recipient_role="apprentice",
                    content=feedback[:300],
                ))

                metrics["iterations_run"] = iteration

                if APPROVED_SIGNAL in feedback.upper():
                    approved = True
                    metrics["approved_at_iteration"] = iteration
                    log.info("[MA] APPROVED at iteration %d", iteration)
                    break

                # --- Apply rule updates ---
                add_rules, remove_ids = parse_master_feedback(feedback)
                added = evolution.add_rules(add_rules)
                metrics["rules_added"] += len(added)
                for rid in remove_ids:
                    if evolution.remove_rule(rid):
                        metrics["rules_removed"] += 1

                # --- Prompt compression if needed ---
                if evolution.should_compress():
                    compressed = await self._compress_rules(runtime, evolution, messages)
                    if compressed:
                        evolution.compress(compressed)
                        metrics["compressions"] += 1
                        log.info("[MA] Compressed rules to %d", len(evolution.learned_rules))

        except Exception as exc:
            log.exception("[MA] Pipeline failed for %s", problem.id)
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

        metrics["final_rule_count"] = len(evolution.learned_rules)
        success = approved or bool(last_output and len(last_output) > 5)

        return RunResult(
            run_id=str(uuid.uuid4()),
            topology=self.name,
            problem_id=problem.id,
            success=success,
            output=last_output,
            cost_usd=cost_guard.spent,
            tokens_used=_total_tokens(runtime),
            messages=messages,
            wall_time_s=time.monotonic() - t0,
            topology_metrics=metrics,
            model_versions_used=runtime.model_versions_used(),
        )

    async def _compress_rules(
        self,
        runtime: AgentRuntime,
        evolution: PromptEvolutionState,
        messages: list[Message],
    ) -> list[str]:
        compress_context = (
            f"The Apprentice has accumulated {len(evolution.learned_rules)} rules.\n"
            f"Current rules:\n{evolution.rules_summary()}\n\n"
            f"Synthesise these into at most 8 concise, non-overlapping rules. "
            f"Respond with one rule per line, prefixed 'ADD_RULE:'. "
            f"Drop redundant or superseded rules."
        )
        out = await runtime.execute(
            MASTER_BASE,
            ExecutionContext(messages=[Message("system", compress_context)]),
        )
        messages.append(Message(
            sender_role="master", recipient_role="system",
            content="[COMPRESSION]",
        ))
        add_rules, _ = parse_master_feedback(out.message.content)
        return add_rules


# ---------------------------------------------------------------------------
# Context builders
# ---------------------------------------------------------------------------

def _build_task_context(problem: Problem, iteration: int, evolution: PromptEvolutionState) -> str:
    task = problem.payload.get("task", "")
    context = problem.payload.get("context", "")
    header = f"Iteration {iteration}" if iteration == 1 else f"Iteration {iteration} — apply your learned rules"
    parts = [header, f"\nTASK:\n{task}"]
    if context:
        parts.append(f"\nCONTEXT:\n{context}")
    if iteration > 1 and evolution.learned_rules:
        parts.append(
            f"\nYour current rules (restate each new one with UNDERSTOOD:):\n"
            f"{evolution.rules_summary()}"
        )
    return "\n".join(parts)


def _build_master_context(problem: Problem, apprentice_output: str, evolution: PromptEvolutionState, iteration: int) -> str:
    criteria = problem.payload.get("criteria", "Produce a correct, clear, and complete response.")
    return (
        f"Apprentice output (iteration {iteration}):\n{apprentice_output}\n\n"
        f"Evaluation criteria:\n{criteria}\n\n"
        f"Current rules in Apprentice's prompt:\n{evolution.rules_summary()}\n\n"
        f"Emit ADD_RULE:/REMOVE_RULE: updates, or APPROVE if the output is satisfactory."
    )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _total_tokens(runtime: AgentRuntime) -> int:
    return sum(e["tokens_in"] + e["tokens_out"] for e in runtime.call_log)
