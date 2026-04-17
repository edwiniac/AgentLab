"""
MarketTopology — Economic auction for ticket routing.

Contractors bid on tasks using virtual currency. Self-interested agents with
specialties determine confidence. The auction selects the best value bid.
Power follows accumulated wealth and demonstrated capability.

The new primitive: economy. Wealth is both a signal of past success and a
constraint on future bidding. Taxation prevents monopoly. The generalist of
last resort ensures market clearing.
"""
from __future__ import annotations

import asyncio
import logging
import time
import uuid

from core.agent import AgentDef
from core.cost import CostGuard
from core.message import Message
from core.runtime import AgentRuntime, ExecutionContext
from core.topology import Problem, RunResult

from topologies.market.agents import ALL_CONTRACTORS, GENERALIST
from topologies.market.auction import (
    AuctionResult,
    BidRecord,
    ContractorState,
    STARTING_BUDGET,
    apply_round_outcome,
    run_auction,
)
from topologies.market.tools import make_bidding_tools, make_execution_tools

log = logging.getLogger(__name__)


class MarketTopology:
    """
    Market / Auction topology.

    Problem type: "ticket_routing"
    Payload: {
        "tasks": [
            {"task_id": str, "description": str, "topic": str, "urgency": str},
            ...
        ]
    }
    Output: summary of task allocations and resolutions.
    """

    name = "market"

    def __init__(self, substrate, contractors: list[AgentDef] | None = None) -> None:
        self._substrate = substrate
        self._contractors = contractors or ALL_CONTRACTORS
        self.agents: list[AgentDef] = self._contractors

    async def run(
        self,
        problem: Problem,
        runtime: AgentRuntime,
        cost_guard: CostGuard,
    ) -> RunResult:
        t0 = time.monotonic()
        messages: list[Message] = []

        states: dict[str, ContractorState] = {
            c.role: ContractorState(
                agent_role=c.role,
                specialty=c.metadata.get("specialty", "generalist"),
                budget=STARTING_BUDGET,
            )
            for c in self._contractors
        }

        tasks = problem.payload.get("tasks", [])
        if not tasks:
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
                error="No tasks in payload.",
            )

        auction_history: list[AuctionResult] = []
        task_resolutions: dict[str, str] = {}
        market_failures = 0

        try:
            for task in tasks:
                task_id = task["task_id"]
                task_desc = task.get("description", "")
                log.info("[Market] Auctioning task %s", task_id)

                # --- Bidding round: all contractors bid in parallel ---
                bid_ledger: list[BidRecord] = []
                bid_tasks = []
                for contractor in self._contractors:
                    tools = make_bidding_tools(task_id, contractor.role, bid_ledger)
                    agent = contractor.evolve(tools=tools)
                    bid_context = _bid_context(task, states[contractor.role])
                    bid_tasks.append(
                        runtime.execute(
                            agent,
                            ExecutionContext(messages=[Message("auctioneer", bid_context)]),
                        )
                    )
                bid_outputs = await asyncio.gather(*bid_tasks, return_exceptions=True)

                # Log bidding messages
                for i, out in enumerate(bid_outputs):
                    role = self._contractors[i].role
                    if isinstance(out, Exception):
                        log.warning("[Market] Contractor %s bid call failed: %s", role, out)
                    else:
                        messages.append(Message(
                            sender_role=role, recipient_role="auctioneer",
                            content=f"bid for {task_id}",
                        ))

                # --- Auction resolution ---
                result = run_auction(task_id, bid_ledger, states)
                auction_history.append(result)

                if result.market_failure:
                    log.warning("[Market] Market failure on task %s — forcing generalist", task_id)
                    market_failures += 1
                    # Emergency generalist bid at minimum price
                    emergency_bid = [BidRecord(
                        agent_role=GENERALIST.role,
                        task_id=task_id,
                        amount=10.0,
                        confidence=0.4,
                        rationale="Emergency generalist fallback",
                    )]
                    result = run_auction(task_id, emergency_bid, states)

                messages.append(Message(
                    sender_role="auctioneer", recipient_role=result.winner_role,
                    content=f"You won task {task_id} (bid={result.winning_bid:.1f} conf={result.winner_confidence:.2f})",
                ))

                # --- Task execution by winner ---
                winner_def = next(
                    (c for c in self._contractors if c.role == result.winner_role), GENERALIST
                )
                resolution = await self._execute_task(
                    runtime, winner_def, task, states[result.winner_role]
                )
                task_resolutions[task_id] = resolution

                task_success = bool(resolution and len(resolution) > 20)
                apply_round_outcome(result, states, task_success)

                messages.append(Message(
                    sender_role=result.winner_role, recipient_role="auctioneer",
                    content=f"Task {task_id} resolution: {resolution[:100]}",
                ))
                log.info(
                    "[Market] Task %s resolved by %s (budget now %.1f)",
                    task_id, result.winner_role, states[result.winner_role].budget,
                )

        except Exception as exc:
            log.exception("[Market] Pipeline failed for %s", problem.id)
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

        output = _format_output(tasks, task_resolutions, auction_history, states)
        success = len(task_resolutions) == len(tasks) and any(task_resolutions.values())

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
            topology_metrics={
                "tasks_total":         len(tasks),
                "tasks_resolved":      len(task_resolutions),
                "market_failures":     market_failures,
                "final_budgets":       {r: round(s.budget, 2) for r, s in states.items()},
                "allocation_map":      {r.task_id: r.winner_role for r in auction_history},
                "specialist_win_rate": _specialist_win_rate(auction_history),
            },
            model_versions_used=runtime.model_versions_used(),
        )

    async def _execute_task(
        self,
        runtime: AgentRuntime,
        contractor: AgentDef,
        task: dict,
        state: ContractorState,
    ) -> str:
        tools = make_execution_tools(self._substrate)
        agent = contractor.evolve(tools=tools)
        context = _execution_context(task, state)
        out = await runtime.execute(
            agent,
            ExecutionContext(messages=[Message("auctioneer", context)]),
        )
        return out.message.content


# ---------------------------------------------------------------------------
# Context builders
# ---------------------------------------------------------------------------

def _bid_context(task: dict, state: ContractorState) -> str:
    return (
        f"TASK UP FOR BID:\n"
        f"  ID: {task['task_id']}\n"
        f"  Description: {task.get('description', 'N/A')}\n"
        f"  Topic: {task.get('topic', 'general')}\n"
        f"  Urgency: {task.get('urgency', 'normal')}\n\n"
        f"YOUR STATUS:\n"
        f"  Budget: {state.budget:.1f} virtual currency units\n"
        f"  Wins: {state.wins}  Losses: {state.losses}\n\n"
        f"Call submit_bid with your bid, or do nothing to abstain."
    )


def _execution_context(task: dict, state: ContractorState) -> str:
    return (
        f"You won the contract for this task. Execute it.\n\n"
        f"TASK:\n"
        f"  ID: {task['task_id']}\n"
        f"  Description: {task.get('description', 'N/A')}\n"
        f"  Topic: {task.get('topic', 'general')}\n"
        f"  Urgency: {task.get('urgency', 'normal')}\n\n"
        f"Produce a concrete resolution: diagnosis, recommended action, and next steps."
    )


def _format_output(
    tasks: list[dict],
    resolutions: dict[str, str],
    history: list[AuctionResult],
    states: dict[str, ContractorState],
) -> str:
    lines = ["# Market Allocation Report\n"]
    for task in tasks:
        tid = task["task_id"]
        result = next((r for r in history if r.task_id == tid), None)
        winner = result.winner_role if result else "unknown"
        conf = f"{result.winner_confidence:.2f}" if result else "N/A"
        resolution = resolutions.get(tid, "[no resolution]")
        lines.append(
            f"## {tid}\n"
            f"**Winner:** {winner}  **Confidence:** {conf}\n"
            f"**Resolution:**\n{resolution}\n"
        )

    lines.append("\n## Final Budgets")
    for role, state in sorted(states.items(), key=lambda x: -x[1].budget):
        lines.append(f"  {role}: {state.budget:.1f} (W:{state.wins} L:{state.losses})")

    return "\n".join(lines)


def _specialist_win_rate(history: list[AuctionResult]) -> float:
    if not history:
        return 0.0
    specialist_wins = sum(
        1 for r in history
        if not r.market_failure and r.winner_role and "generalist" not in r.winner_role
    )
    return specialist_wins / len(history)


def _total_tokens(runtime: AgentRuntime) -> int:
    return sum(e["tokens_in"] + e["tokens_out"] for e in runtime.call_log)
