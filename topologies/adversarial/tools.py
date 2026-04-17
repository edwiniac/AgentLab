"""Tool factories for Adversarial topology agents."""
from __future__ import annotations

from core.agent import Tool


def make_evidence_tools(substrate) -> tuple[Tool, ...]:
    """Evidence lookup tools for Prosecution and Defense."""

    async def lookup_pr(pr_id: str) -> str:
        prs = substrate.get_prs()
        match = next((p for p in prs if p.id == pr_id), None)
        if not match:
            return f"PR {pr_id!r} not found."
        return match.to_prompt()

    async def lookup_incident(incident_id: str) -> str:
        incidents = substrate.get_incidents()
        match = next((i for i in incidents if i.id == incident_id), None)
        if not match:
            return f"Incident {incident_id!r} not found."
        return match.to_prompt()

    async def list_threat_intel() -> str:
        items = substrate.get_threat_intel()
        if not items:
            return "No threat intel available."
        return "\n\n".join(t.to_prompt() for t in items)

    async def list_prs() -> str:
        prs = substrate.get_prs()
        if not prs:
            return "No PRs available."
        lines = [f"  {p.id}: {p.title}" for p in prs]
        return "Available PRs:\n" + "\n".join(lines)

    async def get_runbook(service: str) -> str:
        return substrate.get_runbook(service)

    return (
        Tool(
            name="lookup_pr",
            description="Look up details of a pull request by its ID (e.g. 'pr-1847')",
            input_schema={
                "type": "object",
                "properties": {"pr_id": {"type": "string"}},
                "required": ["pr_id"],
            },
            handler=lookup_pr,
        ),
        Tool(
            name="lookup_incident",
            description="Look up a historical incident by ID (e.g. 'inc-2024-001')",
            input_schema={
                "type": "object",
                "properties": {"incident_id": {"type": "string"}},
                "required": ["incident_id"],
            },
            handler=lookup_incident,
        ),
        Tool(
            name="list_threat_intel",
            description="List all threat intelligence entries including CVEs and advisories",
            input_schema={"type": "object", "properties": {}},
            handler=list_threat_intel,
        ),
        Tool(
            name="list_prs",
            description="List all available pull requests with their status",
            input_schema={"type": "object", "properties": {}},
            handler=list_prs,
        ),
        Tool(
            name="get_runbook",
            description="Get the runbook for a service (e.g. 'api_gateway', 'database')",
            input_schema={
                "type": "object",
                "properties": {"service": {"type": "string"}},
                "required": ["service"],
            },
            handler=get_runbook,
        ),
    )


def make_judge_tools(substrate, verdict_store: dict) -> tuple[Tool, ...]:
    """Judge-specific tools: evidence lookup + the mandatory render_verdict tool."""

    async def render_verdict(
        prosecution_strength: float,
        defense_strength: float,
        prosecution_key_point: str,
        defense_key_point: str,
        verdict: str,
        conditions: list | None,
        reasoning: str,
    ) -> str:
        verdict_store.update({
            "prosecution_strength": float(prosecution_strength),
            "defense_strength": float(defense_strength),
            "prosecution_key_point": prosecution_key_point,
            "defense_key_point": defense_key_point,
            "verdict": verdict.lower().strip(),
            "conditions": conditions or [],
            "reasoning": reasoning,
        })
        return "Verdict recorded."

    evidence_tools = make_evidence_tools(substrate)
    render_tool = Tool(
        name="render_verdict",
        description=(
            "REQUIRED: Record your structured verdict after evaluating both sides. "
            "prosecution_strength and defense_strength are 0–10 scores. "
            "verdict must be 'approve', 'reject', or 'conditional'. "
            "Call this BEFORE writing your conclusion."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "prosecution_strength": {
                    "type": "number",
                    "description": "How strong was the prosecution's case? 0 (weak) to 10 (overwhelming)",
                },
                "defense_strength": {
                    "type": "number",
                    "description": "How strong was the defense's case? 0 (weak) to 10 (solid)",
                },
                "prosecution_key_point": {
                    "type": "string",
                    "description": "The single strongest prosecution argument in one sentence",
                },
                "defense_key_point": {
                    "type": "string",
                    "description": "The single strongest defense argument in one sentence",
                },
                "verdict": {
                    "type": "string",
                    "enum": ["approve", "reject", "conditional"],
                    "description": "The verdict",
                },
                "conditions": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Required changes for a 'conditional' verdict (empty otherwise)",
                },
                "reasoning": {
                    "type": "string",
                    "description": "One paragraph explaining the verdict",
                },
            },
            "required": [
                "prosecution_strength", "defense_strength",
                "prosecution_key_point", "defense_key_point",
                "verdict", "conditions", "reasoning",
            ],
        },
        handler=render_verdict,
    )
    return (render_tool,) + evidence_tools
