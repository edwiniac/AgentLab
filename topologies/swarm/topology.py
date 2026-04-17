"""
SwarmTopology — Decentralized stigmergic log reconnaissance.

No agent messaging. Scouts read/write a shared PheromoneEnvironment.
Coordination emerges from trail density. The Analyst synthesizes trails
without ever communicating with Scouts.
"""
from __future__ import annotations

import asyncio
import logging
import time
import uuid

from core.agent import AgentDef, ModelTier, Tool
from core.cost import CostGuard
from core.message import Message
from core.runtime import AgentRuntime, ExecutionContext
from core.topology import Problem, RunResult

from topologies.swarm.agents import ANALYST, SCOUT
from topologies.swarm.decay import DecayTask
from topologies.swarm.environment_ext import PheromoneEnvironment, TRAIL_KEY_PREFIX

log = logging.getLogger(__name__)

ANALYST_DENSITY_THRESHOLD = 3.0   # total trail score sum before Analyst activates
SWARM_TIMEOUT_S = 120.0
MAX_SCOUTS = 20
SCOUT_BATCH_SIZE = 5               # run at most this many scouts concurrently


class SwarmTopology:
    """
    Swarm / Stigmergy topology.

    Problem type: "log_recon"
    Payload: {
        "log_segments": [{"region": str, "service": str, "entries": [str]}],
        "total_regions": int,
    }
    Output: Analyst's incident analysis report (str)
    """

    name = "swarm"

    def __init__(
        self,
        analyst_threshold: float = ANALYST_DENSITY_THRESHOLD,
        decay_interval_s: float = 10.0,
        timeout_s: float = SWARM_TIMEOUT_S,
    ) -> None:
        self._threshold = analyst_threshold
        self._decay_interval = decay_interval_s
        self._timeout = timeout_s
        self.agents: list[AgentDef] = [SCOUT, ANALYST]

    async def run(
        self,
        problem: Problem,
        runtime: AgentRuntime,
        cost_guard: CostGuard,
    ) -> RunResult:
        t0 = time.monotonic()
        env = PheromoneEnvironment()
        env_messages: list[Message] = []   # environment event log (Swarm's "messages")

        decay_task = DecayTask(env, tick_interval_s=self._decay_interval)

        try:
            output = await asyncio.wait_for(
                self._execute_swarm(problem, runtime, env, env_messages, decay_task),
                timeout=self._timeout,
            )
            success = bool(output and len(output) > 50)
        except asyncio.TimeoutError:
            log.warning("[Swarm] Global timeout reached — forcing Analyst activation")
            output = await self._run_analyst(runtime, env, env_messages)
            success = bool(output)
        except Exception as exc:
            log.exception("[Swarm] Pipeline failed for %s", problem.id)
            decay_task.stop()
            return RunResult(
                run_id=str(uuid.uuid4()),
                topology=self.name,
                problem_id=problem.id,
                success=False,
                output=None,
                cost_usd=cost_guard.spent,
                tokens_used=_total_tokens(runtime),
                messages=env_messages,
                wall_time_s=time.monotonic() - t0,
                model_versions_used=runtime.model_versions_used(),
                error=str(exc),
            )
        finally:
            decay_task.stop()

        total_regions = problem.payload.get("total_regions", len(problem.payload.get("log_segments", [])))
        coverage = await env.coverage_rate(total_regions)
        high_density = await env.get_high_density_regions(threshold=0.5)

        return RunResult(
            run_id=str(uuid.uuid4()),
            topology=self.name,
            problem_id=problem.id,
            success=success,
            output=output,
            cost_usd=cost_guard.spent,
            tokens_used=_total_tokens(runtime),
            messages=env_messages,
            wall_time_s=time.monotonic() - t0,
            topology_metrics={
                "coverage_rate":         coverage,
                "high_density_regions":  len(high_density),
                "total_trail_density":   await env.get_total_density(),
                "analyst_threshold":     self._threshold,
            },
            model_versions_used=runtime.model_versions_used(),
        )

    # ------------------------------------------------------------------
    # Internal pipeline
    # ------------------------------------------------------------------

    async def _execute_swarm(
        self,
        problem: Problem,
        runtime: AgentRuntime,
        env: PheromoneEnvironment,
        env_messages: list[Message],
        decay_task: DecayTask,
    ) -> str:
        segments = problem.payload.get("log_segments", [])
        if not segments:
            raise ValueError("Problem payload has no log_segments")

        segments = segments[:MAX_SCOUTS]

        # Pre-load all log data into environment
        for seg in segments:
            await env.write(f"log:{seg['region']}", "\n".join(seg.get("entries", [])))

        decay_task.start()

        # Wave 1: full sweep — all scouts cover their primary regions
        log.info("[Swarm] Wave 1 starting with %d scouts", len(segments))
        await self._run_scout_wave(
            runtime, env, env_messages, segments, wave=1
        )

        # Check if Analyst threshold already met
        density = await env.get_total_density()
        log.info("[Swarm] Wave 1 complete. Trail density=%.2f (threshold=%.2f)", density, self._threshold)

        # Wave 2: reinforcement — scouts with low findings pivot to hot regions
        hot_regions = await env.get_high_density_regions(threshold=0.5)
        if hot_regions and density < self._threshold * 2:
            reinforce_segments = _make_reinforcement_segments(segments, hot_regions)
            if reinforce_segments:
                log.info("[Swarm] Wave 2 reinforcement with %d scouts", len(reinforce_segments))
                await self._run_scout_wave(
                    runtime, env, env_messages, reinforce_segments, wave=2
                )

        # Run Analyst
        return await self._run_analyst(runtime, env, env_messages)

    async def _run_scout_wave(
        self,
        runtime: AgentRuntime,
        env: PheromoneEnvironment,
        env_messages: list[Message],
        segments: list[dict],
        wave: int,
    ) -> None:
        """Run scouts in batches of SCOUT_BATCH_SIZE to limit concurrent LLM calls."""
        for batch_start in range(0, len(segments), SCOUT_BATCH_SIZE):
            batch = segments[batch_start: batch_start + SCOUT_BATCH_SIZE]
            tasks = [
                self._run_one_scout(runtime, env, env_messages, seg, wave)
                for seg in batch
            ]
            await asyncio.gather(*tasks)

    async def _run_one_scout(
        self,
        runtime: AgentRuntime,
        env: PheromoneEnvironment,
        env_messages: list[Message],
        segment: dict,
        wave: int,
    ) -> None:
        region = segment["region"]
        service = segment.get("service", region.split(":")[0])
        scout_role = f"scout-{service}-w{wave}"

        scout_tools = _make_scout_tools(env, segment)
        scout = SCOUT.evolve(role=scout_role, tools=scout_tools)

        try:
            out = await runtime.execute(
                scout,
                ExecutionContext(
                    messages=[Message(
                        sender_role="swarm",
                        content=f"Your assigned region: {region}\nService: {service}",
                    )],
                    environment=env,
                ),
            )
            # Log as environment event (Swarm's "messages" — no direct addressing)
            env_messages.append(
                Message.env_event(scout_role, f"{TRAIL_KEY_PREFIX}{service}", region, "scout_complete")
            )
            log.debug("[Swarm] Scout %s completed for %s", scout_role, region)
        except Exception as exc:
            log.warning("[Swarm] Scout %s failed: %s", scout_role, exc)
            env_messages.append(
                Message.env_event(scout_role, f"{TRAIL_KEY_PREFIX}{service}", str(exc), "scout_error")
            )

    async def _run_analyst(
        self,
        runtime: AgentRuntime,
        env: PheromoneEnvironment,
        env_messages: list[Message],
    ) -> str:
        trail_summary = await env.trail_summary()
        analyst_tools = _make_analyst_tools(env)
        analyst = ANALYST.evolve(tools=analyst_tools)

        out = await runtime.execute(
            analyst,
            ExecutionContext(
                messages=[Message(
                    sender_role="swarm",
                    content=f"Scout reconnaissance complete. Trail summary:\n{trail_summary}",
                )],
                environment=env,
            ),
        )
        env_messages.append(
            Message.env_event("analyst", "analysis", out.message.content[:200], "analyst_complete")
        )
        log.info("[Swarm] Analyst complete (%d chars)", len(out.message.content))
        return out.message.content


# ---------------------------------------------------------------------------
# Tool factories (close over Environment — must be created at run time)
# ---------------------------------------------------------------------------

def _make_scout_tools(env: PheromoneEnvironment, segment: dict) -> tuple[Tool, ...]:
    region = segment["region"]
    entries = segment.get("entries", [])
    segment_service = segment.get("service", region.split(":")[0])

    async def read_region(region_key: str) -> str:
        # Return pre-loaded log data from environment, or fallback to segment data
        data = await env.read(f"log:{region_key}")
        if data:
            return str(data)
        if region_key == region:
            return "\n".join(entries) if entries else "No log entries found."
        return f"Region {region_key!r} not found."

    async def annotate_anomaly(
        anomaly_type: str,
        evidence: str,
        score: float,
        region_key: str = "",
    ) -> str:
        target_region = region_key or region
        service = region_key.split(":")[0] if region_key else segment_service
        trail_entry = {
            "region":       target_region,
            "anomaly_type": anomaly_type if anomaly_type != "null_trace" else None,
            "evidence":     evidence[:500],
            "score":        max(0.0, min(1.0, float(score))),
        }
        await env.append(f"{TRAIL_KEY_PREFIX}{service}", trail_entry)
        return f"Trail annotated: {service}/{target_region} score={score:.2f}"

    async def list_hot_regions(threshold: float = 0.5) -> str:
        hot = await env.get_high_density_regions(threshold=threshold)
        if not hot:
            return "No hot regions yet."
        lines = [f"  [{h['score']:.2f}] {h['region']}: {h.get('anomaly_type', 'unknown')}" for h in hot[:10]]
        return "Hot regions:\n" + "\n".join(lines)

    return (
        Tool(
            name="read_region",
            description="Read log entries for your assigned region",
            input_schema={
                "type": "object",
                "properties": {"region_key": {"type": "string", "description": "The region key to read"}},
                "required": ["region_key"],
            },
            handler=read_region,
        ),
        Tool(
            name="annotate_anomaly",
            description="Leave a pheromone trail marking an anomaly (or null trace) in a region",
            input_schema={
                "type": "object",
                "properties": {
                    "anomaly_type": {"type": "string", "description": "Type of anomaly or 'null_trace'"},
                    "evidence":     {"type": "string", "description": "Quoted log line or description"},
                    "score":        {"type": "number",  "description": "Confidence 0.0–1.0"},
                    "region_key":   {"type": "string",  "description": "Region key (defaults to assigned region)"},
                },
                "required": ["anomaly_type", "evidence", "score"],
            },
            handler=annotate_anomaly,
        ),
        Tool(
            name="list_hot_regions",
            description="See which regions other scouts have flagged as anomalous",
            input_schema={
                "type": "object",
                "properties": {"threshold": {"type": "number", "description": "Minimum score threshold (default 0.5)"}},
            },
            handler=list_hot_regions,
        ),
    )


def _make_analyst_tools(env: PheromoneEnvironment) -> tuple[Tool, ...]:
    async def read_all_trails() -> str:
        return await env.trail_summary()

    async def get_high_density_regions(threshold: float = 0.5) -> str:
        hot = await env.get_high_density_regions(threshold)
        if not hot:
            return "No high-density regions found."
        lines = [
            f"[{h['score']:.2f}] {h['region']} | {h.get('anomaly_type', 'unknown')}: {h.get('evidence', '')[:100]}"
            for h in hot
        ]
        return "\n".join(lines)

    return (
        Tool(
            name="read_all_trails",
            description="Read all pheromone trails left by scouts",
            input_schema={"type": "object", "properties": {}},
            handler=read_all_trails,
        ),
        Tool(
            name="get_high_density_regions",
            description="List regions with high anomaly scores",
            input_schema={
                "type": "object",
                "properties": {"threshold": {"type": "number"}},
            },
            handler=get_high_density_regions,
        ),
    )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_reinforcement_segments(
    original_segments: list[dict],
    hot_regions: list[dict],
) -> list[dict]:
    """Create reinforcement assignments targeting services with hot regions."""
    hot_services = {h["service"] for h in hot_regions}
    return [s for s in original_segments if s.get("service") in hot_services]


def _total_tokens(runtime: AgentRuntime) -> int:
    return sum(e["tokens_in"] + e["tokens_out"] for e in runtime.call_log)
