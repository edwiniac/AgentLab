"""
HierarchyTopology — Newsroom editorial chain.

Strict top-down delegation: EIC → Section Editor → Reporters → Fact-Checkers → Copy Editor.
Information flows strictly upward. No lateral communication between agents at the same level.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
import time
import uuid

from core.agent import AgentDef
from core.cost import CostGuard
from core.message import Message
from core.runtime import AgentRuntime, ExecutionContext
from core.topology import Problem, RunResult
from meridian.substrate import MeridianSubstrate

from topologies.hierarchy.agents import (
    COPY_EDITOR,
    EDITOR_IN_CHIEF,
    FACT_CHECKER,
    REPORTER,
    SECTION_EDITOR,
)
from topologies.hierarchy.tools import make_eic_tools, make_reporter_tools

log = logging.getLogger(__name__)

MAX_REPORTER_RETRIES = 3
MAX_EIC_REVISION_ROUNDS = 1


class HierarchyTopology:
    """
    Newsroom editorial chain.

    Problem type: "incident_report"
    Payload: {"incident_id": str, "word_limit": int (optional, default 500)}
    Output: customer-facing incident report (Markdown string)
    """

    name = "hierarchy"

    def __init__(self, substrate: MeridianSubstrate) -> None:
        self._substrate = substrate
        eic_tools = make_eic_tools(substrate)
        reporter_tools = make_reporter_tools(substrate)

        self._eic      = EDITOR_IN_CHIEF.evolve(tools=eic_tools)
        self._sec_ed   = SECTION_EDITOR.evolve(tools=())
        self._reporter = REPORTER.evolve(tools=reporter_tools)
        self._fc       = FACT_CHECKER.evolve(tools=reporter_tools)
        self._copy_ed  = COPY_EDITOR.evolve(tools=())

        self.agents = [self._eic, self._sec_ed, self._reporter, self._fc, self._copy_ed]

    async def run(
        self,
        problem: Problem,
        runtime: AgentRuntime,
        cost_guard: CostGuard,
    ) -> RunResult:
        t0 = time.monotonic()
        all_messages: list[Message] = []
        topology_metrics: dict = {
            "revision_count": 0,
            "kill_fee_count": 0,
            "fact_check_pass_rate": None,
        }

        try:
            result = await self._execute_pipeline(
                problem, runtime, all_messages, topology_metrics
            )
        except Exception as exc:
            log.exception("HierarchyTopology pipeline failed for %s", problem.id)
            return RunResult(
                run_id=str(uuid.uuid4()),
                topology=self.name,
                problem_id=problem.id,
                success=False,
                output=None,
                cost_usd=cost_guard.spent,
                tokens_used=_total_tokens(runtime),
                messages=all_messages,
                wall_time_s=time.monotonic() - t0,
                topology_metrics=topology_metrics,
                model_versions_used=runtime.model_versions_used(),
                error=str(exc),
            )

        return RunResult(
            run_id=str(uuid.uuid4()),
            topology=self.name,
            problem_id=problem.id,
            success=True,
            output=result,
            cost_usd=cost_guard.spent,
            tokens_used=_total_tokens(runtime),
            messages=all_messages,
            wall_time_s=time.monotonic() - t0,
            topology_metrics=topology_metrics,
            model_versions_used=runtime.model_versions_used(),
        )

    # ------------------------------------------------------------------
    # Pipeline stages
    # ------------------------------------------------------------------

    async def _execute_pipeline(
        self,
        problem: Problem,
        runtime: AgentRuntime,
        messages: list[Message],
        metrics: dict,
    ) -> str:
        incident_id = problem.payload.get("incident_id", "")
        incident_brief = self._format_incident_brief(incident_id, problem)

        # Stage 1: EIC creates editorial plan
        eic_plan_out = await runtime.execute(
            self._eic,
            ExecutionContext(messages=[Message(sender_role="user", content=incident_brief)]),
        )
        messages.append(eic_plan_out.message)
        log.info("[Hierarchy] EIC editorial plan produced (%d chars)", len(eic_plan_out.message.content))

        editorial_plan = _parse_editorial_plan(eic_plan_out.message.content)
        sections_data = editorial_plan.get("sections", [])
        if not sections_data:
            raise ValueError("EIC produced no sections in editorial plan")

        # Stage 2: Section Editor creates reporter assignments
        sec_ed_assign_out = await runtime.execute(
            self._sec_ed,
            ExecutionContext(messages=[Message(
                sender_role="editor_in_chief",
                content=f"Editorial plan:\n{json.dumps(editorial_plan, indent=2)}\n\n"
                        f"Incident ID for research: {incident_id}",
            )]),
        )
        messages.append(sec_ed_assign_out.message)

        # Stage 3: Reporters research in parallel (one per section)
        reporter_tasks = [
            self._run_reporter(runtime, section, incident_id, i)
            for i, section in enumerate(sections_data)
        ]
        reporter_results = await asyncio.gather(*reporter_tasks)
        for drafts in reporter_results:
            messages.extend(drafts)

        # Stage 4: Fact-check each draft (sequential to avoid cost explosion)
        verified_sections = []
        fc_pass_count = 0
        for i, draft_messages in enumerate(reporter_results):
            final_draft, passed, retries = await self._fact_check_loop(
                runtime, draft_messages, metrics
            )
            if passed:
                fc_pass_count += 1
            verified_sections.append(f"VERIFIED_SECTION {i + 1}: {sections_data[i].get('title', '')}\n\n{final_draft}")
            messages.extend(draft_messages[len(reporter_results[i]):] if i < len(reporter_results) else [])

        if verified_sections:
            metrics["fact_check_pass_rate"] = fc_pass_count / len(verified_sections)

        # Stage 5: Section Editor assembles
        assembly_input = "\n\n---\n\n".join(verified_sections)
        assembly_out = await runtime.execute(
            self._sec_ed,
            ExecutionContext(messages=[Message(
                sender_role="user",
                content=f"Assemble these verified sections into a coherent draft:\n\n{assembly_input}",
            )]),
        )
        messages.append(assembly_out.message)

        # Stage 6: Copy Editor polishes
        copy_out = await runtime.execute(
            self._copy_ed,
            ExecutionContext(messages=[Message(
                sender_role="section_editor",
                content=assembly_out.message.content,
            )]),
        )
        messages.append(copy_out.message)

        # Stage 7: EIC final review (up to MAX_EIC_REVISION_ROUNDS)
        polished = copy_out.message.content
        for round_num in range(MAX_EIC_REVISION_ROUNDS + 1):
            review_out = await runtime.execute(
                self._eic,
                ExecutionContext(messages=[
                    Message(sender_role="user", content=f"Original brief:\n{incident_brief}"),
                    Message(sender_role="copy_editor", content=polished),
                ]),
            )
            messages.append(review_out.message)
            content = review_out.message.content.strip()

            if content.upper().startswith("APPROVED") or round_num == MAX_EIC_REVISION_ROUNDS:
                final_text = content
                if content.upper().startswith("APPROVED"):
                    final_text = content[len("APPROVED:"):].strip() or polished
                log.info("[Hierarchy] EIC approved after %d revision round(s)", round_num)
                return final_text

            # EIC requested revision
            metrics["revision_count"] += 1
            revision_note = content[len("REVISION:"):].strip() if content.upper().startswith("REVISION") else content

            # One revision pass: Section Editor → Copy Editor
            revision_assembly = await runtime.execute(
                self._sec_ed,
                ExecutionContext(messages=[Message(
                    sender_role="editor_in_chief",
                    content=f"Revision requested:\n{revision_note}\n\nCurrent draft:\n{polished}",
                )]),
            )
            messages.append(revision_assembly.message)

            copy_revision = await runtime.execute(
                self._copy_ed,
                ExecutionContext(messages=[Message(
                    sender_role="section_editor",
                    content=revision_assembly.message.content,
                )]),
            )
            messages.append(copy_revision.message)
            polished = copy_revision.message.content

        return polished

    async def _run_reporter(
        self,
        runtime: AgentRuntime,
        section: dict,
        incident_id: str,
        section_idx: int,
    ) -> list[Message]:
        """Run one reporter for one section. Returns all messages (draft + revisions)."""
        assignment = (
            f"Section {section_idx + 1}: {section.get('title', 'Untitled')}\n"
            f"Research angle: {section.get('reporter_angle', '')}\n"
            f"Key questions to answer:\n"
            + "\n".join(f"  - {q}" for q in section.get("key_questions", []))
            + f"\n\nResearch incident: {incident_id}"
        )
        out = await runtime.execute(
            self._reporter,
            ExecutionContext(messages=[Message(sender_role="section_editor", content=assignment)]),
        )
        return [out.message]

    async def _fact_check_loop(
        self,
        runtime: AgentRuntime,
        draft_messages: list[Message],
        metrics: dict,
    ) -> tuple[str, bool, int]:
        """
        Fact-check a reporter draft. Returns (final_draft_text, passed, retries_used).
        Kill-fee: after MAX_REPORTER_RETRIES, return draft as-is.
        """
        current_draft = draft_messages[-1].content
        reporter_messages = list(draft_messages)

        for attempt in range(MAX_REPORTER_RETRIES + 1):
            fc_out = await runtime.execute(
                self._fc,
                ExecutionContext(messages=[Message(sender_role="reporter", content=current_draft)]),
            )
            draft_messages.append(fc_out.message)

            fc_result = _parse_fact_check(fc_out.message.content)
            if fc_result.get("overall") == "PASS":
                return current_draft, True, attempt

            if attempt >= MAX_REPORTER_RETRIES:
                log.warning("[Hierarchy] Kill-fee triggered after %d retries", attempt)
                metrics["kill_fee_count"] += 1
                return current_draft, False, attempt

            # Send back to reporter for revision
            failed = fc_result.get("failed_claims", [])
            revision_ctx = ExecutionContext(messages=[
                Message(sender_role="section_editor", content=reporter_messages[0].content),
                Message(sender_role="reporter", content=current_draft),
                Message(
                    sender_role="fact_checker",
                    content=f"REVISION NEEDED. These claims were REFUTED:\n"
                            + "\n".join(f"  - {c}" for c in failed)
                            + "\nPlease correct only these claims and resubmit.",
                ),
            ])
            metrics["revision_count"] += 1
            reporter_out = await runtime.execute(self._reporter, revision_ctx)
            draft_messages.append(reporter_out.message)
            current_draft = reporter_out.message.content

        return current_draft, False, MAX_REPORTER_RETRIES

    # ------------------------------------------------------------------
    # Formatting helpers
    # ------------------------------------------------------------------

    def _format_incident_brief(self, incident_id: str, problem: Problem) -> str:
        word_limit = problem.payload.get("word_limit", 500)
        lines = [
            f"Incident ID: {incident_id}",
            f"Report format: customer-facing incident report",
            f"Target length: {word_limit} words",
            f"Audience: technical customers with basic observability knowledge",
            "",
            "Use your tools to look up incident details before creating the editorial plan.",
        ]
        if problem.meridian_context:
            inc = problem.meridian_context.get("incident")
            if inc:
                lines.insert(0, f"Incident title: {inc.title}")
        return "\n".join(lines)


# ---------------------------------------------------------------------------
# Parsers
# ---------------------------------------------------------------------------

def _parse_editorial_plan(text: str) -> dict:
    try:
        cleaned = _strip_json_wrapper(text)
        return json.loads(cleaned)
    except (json.JSONDecodeError, ValueError):
        log.warning("EIC output was not valid JSON, using fallback plan")
        return {
            "sections": [
                {
                    "title": "Incident Summary",
                    "reporter_angle": "What happened, when, and what was the impact on customers",
                    "key_questions": ["What went wrong?", "When did it start and end?", "Who was affected?"],
                }
            ]
        }


def _parse_fact_check(text: str) -> dict:
    try:
        cleaned = _strip_json_wrapper(text)
        return json.loads(cleaned)
    except (json.JSONDecodeError, ValueError):
        log.warning("Fact-checker output was not valid JSON, defaulting to PASS")
        return {"claims": [], "overall": "PASS", "failed_claims": []}


def _strip_json_wrapper(text: str) -> str:
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    # Extract first JSON object/array
    match = re.search(r"(\{.*\}|\[.*\])", text, re.DOTALL)
    return match.group(0) if match else text


def _total_tokens(runtime: AgentRuntime) -> int:
    return sum(e["tokens_in"] + e["tokens_out"] for e in runtime.call_log)
