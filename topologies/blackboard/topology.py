"""
BlackboardTopology — Scientific peer council for root-cause analysis.

No leader. Agents react asynchronously to a shared append-only blackboard.
KS agents run in parallel each round, writing propositions based on current
board state. Synthesis triggers when convergence is achieved or timeout fires.

The new primitive: shared state as the coordination medium.
Agents communicate by reading and writing a common knowledge store —
not by sending messages to each other.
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

from topologies.blackboard.agents import (
    ALL_KS_AGENTS,
    BOARD_KEY_SYNTHESIS,
    SYNTHESIZER,
)
from topologies.blackboard.blackboard import Blackboard, Proposition

log = logging.getLogger(__name__)

MAX_ROUNDS = 3                  # maximum KS activation rounds before forcing synthesis
CONVERGENCE_THRESHOLD = 3       # distinct domains needed to trigger synthesis
BLACKBOARD_TIMEOUT_S = 90.0     # global timeout


class BlackboardTopology:
    """
    Blackboard / Peer Council topology.

    Problem type: "root_cause_analysis"
    Payload: {
        "incident_id": str,                 optional
        "context":     str,                 free-form seed text
        "alert_ids":   list[str],           optional
    }
    Output: Synthesizer's root-cause analysis.
    """

    name = "blackboard"

    def __init__(
        self,
        substrate,
        ks_agents: list[AgentDef] | None = None,
        max_rounds: int = MAX_ROUNDS,
        convergence_threshold: int = CONVERGENCE_THRESHOLD,
        timeout_s: float = BLACKBOARD_TIMEOUT_S,
    ) -> None:
        self._substrate = substrate
        self._ks = ks_agents or ALL_KS_AGENTS
        self._max_rounds = max_rounds
        self._convergence_threshold = convergence_threshold
        self._timeout = timeout_s
        self.agents: list[AgentDef] = self._ks + [SYNTHESIZER]

    async def run(
        self,
        problem: Problem,
        runtime: AgentRuntime,
        cost_guard: CostGuard,
    ) -> RunResult:
        t0 = time.monotonic()
        board = Blackboard()
        messages: list[Message] = []

        try:
            output = await asyncio.wait_for(
                self._execute_council(problem, runtime, board, messages),
                timeout=self._timeout,
            )
            success = bool(output and len(output) > 50)
        except asyncio.TimeoutError:
            log.warning("[Blackboard] Global timeout — forcing synthesis with partial board")
            output = await self._run_synthesis(runtime, board, messages)
            success = bool(output)
        except Exception as exc:
            log.exception("[Blackboard] Pipeline failed for %s", problem.id)
            props = await board.get_propositions()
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

        props = await board.get_propositions()
        domains_represented = len({p.domain for p in props})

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
                "propositions_total":  len(props),
                "domains_represented": domains_represented,
                "rounds_run":          getattr(self, "_rounds_run", 0),
                "convergence_threshold": self._convergence_threshold,
                "domain_coverage":     domains_represented / max(len(self._ks), 1),
            },
            model_versions_used=runtime.model_versions_used(),
        )

    # ------------------------------------------------------------------
    # Internal pipeline
    # ------------------------------------------------------------------

    async def _execute_council(
        self,
        problem: Problem,
        runtime: AgentRuntime,
        board: Blackboard,
        messages: list[Message],
    ) -> str:
        # Seed the board with Meridian context
        await self._seed_board(problem, board)

        rounds_run = 0
        for round_num in range(1, self._max_rounds + 1):
            rounds_run = round_num
            log.info("[Blackboard] Round %d — running %d KS agents", round_num, len(self._ks))

            # All KS agents run in parallel, reading the same board state
            board_text = await board.board_summary()
            ks_tasks = [
                self._run_ks(runtime, ks, board_text, round_num)
                for ks in self._ks
            ]
            ks_outputs = await asyncio.gather(*ks_tasks, return_exceptions=True)

            # Write accepted propositions to the board
            new_count = 0
            for i, out in enumerate(ks_outputs):
                ks = self._ks[i]
                if isinstance(out, Exception):
                    log.warning("[Blackboard] KS %s failed in round %d: %s", ks.role, round_num, out)
                    continue
                prop, text = out
                if prop:
                    await board.add_proposition(prop)
                    messages.append(Message(
                        sender_role=ks.role,
                        recipient_role="blackboard",
                        content=f"round {round_num}: {prop.finding[:100]}",
                    ))
                    new_count += 1
                else:
                    messages.append(Message(
                        sender_role=ks.role, recipient_role="blackboard", content="PASS",
                    ))

            count = await board.proposition_count()
            converged = await board.convergence_check(self._convergence_threshold)
            log.info(
                "[Blackboard] Round %d: %d new, %d total, converged=%s",
                round_num, new_count, count, converged,
            )

            if converged:
                log.info("[Blackboard] Convergence achieved after %d rounds", round_num)
                break

        self._rounds_run = rounds_run
        return await self._run_synthesis(runtime, board, messages)

    async def _run_ks(
        self,
        runtime: AgentRuntime,
        ks: AgentDef,
        board_text: str,
        round_num: int,
    ) -> tuple[Proposition | None, str]:
        out = await runtime.execute(
            ks,
            ExecutionContext(messages=[Message(
                sender_role="blackboard",
                content=f"Round {round_num}. Current board state:\n\n{board_text}\n\n"
                        f"Contribute your proposition or respond PASS.",
            )]),
        )
        text = out.message.content
        prop = Proposition.from_text(text, agent_role=ks.role, round_number=round_num)
        return prop, text

    async def _run_synthesis(
        self,
        runtime: AgentRuntime,
        board: Blackboard,
        messages: list[Message],
    ) -> str:
        board_text = await board.board_summary()
        out = await runtime.execute(
            SYNTHESIZER,
            ExecutionContext(messages=[Message(
                sender_role="blackboard",
                content=f"The council has concluded. Synthesise the board:\n\n{board_text}",
            )]),
        )
        messages.append(Message(
            sender_role="synthesizer", recipient_role="blackboard",
            content=out.message.content[:200],
        ))
        return out.message.content

    # ------------------------------------------------------------------
    # Board seeding
    # ------------------------------------------------------------------

    async def _seed_board(self, problem: Problem, board: Blackboard) -> None:
        incident_id = problem.payload.get("incident_id")
        if incident_id:
            incidents = self._substrate.get_incidents()
            inc = next((i for i in incidents if i.id == incident_id), None)
            if inc:
                await board.seed("incident", inc.to_prompt())

        alert_ids = problem.payload.get("alert_ids", [])
        if alert_ids:
            alerts = self._substrate.get_alerts()
            alert_texts = [a.to_prompt() for a in alerts if a.id in alert_ids]
            if alert_texts:
                await board.seed("alerts", "\n\n".join(alert_texts))

        context = problem.payload.get("context", "")
        if context:
            await board.seed("context", context)

        # Always add threat intel as background knowledge
        intel = self._substrate.get_threat_intel()
        if intel:
            await board.seed("threat_intel", "\n\n".join(t.to_prompt() for t in intel[:3]))


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _total_tokens(runtime: AgentRuntime) -> int:
    return sum(e["tokens_in"] + e["tokens_out"] for e in runtime.call_log)
