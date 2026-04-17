"""Meridian tools for Hierarchy topology agents."""
from __future__ import annotations

from core.agent import Tool
from meridian.substrate import MeridianSubstrate


def make_reporter_tools(substrate: MeridianSubstrate) -> tuple[Tool, ...]:
    """Tools available to Reporter and Fact-Checker agents."""

    async def lookup_incident(incident_id: str) -> str:
        try:
            return substrate.get_incident(incident_id).to_prompt()
        except KeyError:
            # Try a fuzzy match — "November 15 outage" → inc-2024-001
            incidents = substrate.get_incidents()
            if incidents:
                return f"Incident not found by ID. Available: {[i.id for i in incidents]}"
            return "No incidents found."

    async def lookup_alert(alert_id: str) -> str:
        try:
            return substrate.get_alert(alert_id).to_prompt()
        except KeyError:
            return f"Alert {alert_id!r} not found."

    async def list_incident_alerts(incident_id: str) -> str:
        try:
            ctx = substrate.incident_context(incident_id)
            alerts = ctx["related_alerts"]
            if not alerts:
                return "No related alerts found for this incident."
            return "\n---\n".join(a.to_prompt() for a in alerts)
        except KeyError:
            return f"Incident {incident_id!r} not found."

    async def get_runbook(service: str) -> str:
        return substrate.get_runbook(service.replace("-", "_"))

    async def list_incidents() -> str:
        incidents = substrate.get_incidents()
        return "\n".join(
            f"{i.id}: {i.title} [{i.severity.value} / {i.status.value}]"
            for i in incidents
        )

    return (
        Tool(
            name="lookup_incident",
            description="Get full details of an incident by its ID (e.g. inc-2024-001)",
            input_schema={
                "type": "object",
                "properties": {"incident_id": {"type": "string", "description": "Incident ID"}},
                "required": ["incident_id"],
            },
            handler=lookup_incident,
        ),
        Tool(
            name="lookup_alert",
            description="Get details of a specific alert by its ID (e.g. alert-001)",
            input_schema={
                "type": "object",
                "properties": {"alert_id": {"type": "string"}},
                "required": ["alert_id"],
            },
            handler=lookup_alert,
        ),
        Tool(
            name="list_incident_alerts",
            description="List all alerts related to a specific incident",
            input_schema={
                "type": "object",
                "properties": {"incident_id": {"type": "string"}},
                "required": ["incident_id"],
            },
            handler=list_incident_alerts,
        ),
        Tool(
            name="get_runbook",
            description="Retrieve the operational runbook for a service (e.g. api_gateway, database)",
            input_schema={
                "type": "object",
                "properties": {"service": {"type": "string"}},
                "required": ["service"],
            },
            handler=get_runbook,
        ),
        Tool(
            name="list_incidents",
            description="List all available incidents",
            input_schema={"type": "object", "properties": {}},
            handler=list_incidents,
        ),
    )


def make_eic_tools(substrate: MeridianSubstrate) -> tuple[Tool, ...]:
    """Tools for the Editor-in-Chief (same as reporter, plus incident summary)."""
    reporter_tools = make_reporter_tools(substrate)

    async def get_incident_summary(incident_id: str) -> str:
        try:
            ctx = substrate.incident_context(incident_id)
            inc = ctx["incident"]
            alerts = ctx["related_alerts"]
            return (
                f"{inc.to_prompt()}\n\n"
                f"Related alerts ({len(alerts)}):\n"
                + "\n".join(f"  - {a.id}: {a.title} [{a.severity.value}]" for a in alerts)
            )
        except KeyError:
            return f"Incident {incident_id!r} not found."

    summary_tool = Tool(
        name="get_incident_summary",
        description="Get a comprehensive summary of an incident including all related alerts",
        input_schema={
            "type": "object",
            "properties": {"incident_id": {"type": "string"}},
            "required": ["incident_id"],
        },
        handler=get_incident_summary,
    )

    return reporter_tools + (summary_tool,)
