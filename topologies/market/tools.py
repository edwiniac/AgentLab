"""Tool factories for Market topology agents."""
from __future__ import annotations

from core.agent import Tool

from topologies.market.auction import BidRecord


def make_bidding_tools(task_id: str, agent_role: str, bid_ledger: list[BidRecord]) -> tuple[Tool, ...]:
    """One-shot tool: contractor calls submit_bid to enter the auction."""

    async def submit_bid(amount: float, confidence: float, rationale: str = "") -> str:
        bid_ledger.append(BidRecord(
            agent_role=agent_role,
            task_id=task_id,
            amount=max(0.0, float(amount)),
            confidence=max(0.0, min(1.0, float(confidence))),
            rationale=rationale[:300],
        ))
        return f"Bid recorded: amount={amount:.1f} confidence={confidence:.2f}"

    return (
        Tool(
            name="submit_bid",
            description=(
                "Submit a bid for this task. amount is virtual currency you are willing to "
                "accept (lower = more competitive). confidence is 0.0–1.0 likelihood of "
                "successful resolution. Bids with confidence < 0.3 are treated as abstentions."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "amount":     {"type": "number", "description": "Bid in virtual currency units"},
                    "confidence": {"type": "number", "description": "Confidence 0.0–1.0"},
                    "rationale":  {"type": "string", "description": "One sentence why you're bidding"},
                },
                "required": ["amount", "confidence"],
            },
            handler=submit_bid,
        ),
    )


def make_execution_tools(substrate) -> tuple[Tool, ...]:
    """Tools available to the winning contractor when executing a task."""

    async def lookup_ticket(ticket_id: str) -> str:
        tickets = substrate.get_tickets()
        match = next((t for t in tickets if t.id == ticket_id), None)
        if not match:
            return f"Ticket {ticket_id!r} not found."
        return match.to_prompt()

    async def list_open_tickets() -> str:
        from meridian.models import TicketStatus
        tickets = substrate.get_tickets(status=TicketStatus.OPEN)
        if not tickets:
            return "No open tickets."
        lines = [f"  {t.id} [{t.severity.value}]: {t.title}" for t in tickets]
        return "Open tickets:\n" + "\n".join(lines)

    async def lookup_incident(incident_id: str) -> str:
        incidents = substrate.get_incidents()
        match = next((i for i in incidents if i.id == incident_id), None)
        if not match:
            return f"Incident {incident_id!r} not found."
        return match.to_prompt()

    async def get_runbook(service: str) -> str:
        return substrate.get_runbook(service)

    async def list_threat_intel() -> str:
        items = substrate.get_threat_intel()
        if not items:
            return "No threat intel available."
        return "\n\n".join(t.to_prompt() for t in items[:3])

    return (
        Tool(
            name="lookup_ticket",
            description="Look up a ticket by its ID",
            input_schema={
                "type": "object",
                "properties": {"ticket_id": {"type": "string"}},
                "required": ["ticket_id"],
            },
            handler=lookup_ticket,
        ),
        Tool(
            name="list_open_tickets",
            description="List all currently open tickets",
            input_schema={"type": "object", "properties": {}},
            handler=list_open_tickets,
        ),
        Tool(
            name="lookup_incident",
            description="Look up a historical Meridian incident",
            input_schema={
                "type": "object",
                "properties": {"incident_id": {"type": "string"}},
                "required": ["incident_id"],
            },
            handler=lookup_incident,
        ),
        Tool(
            name="get_runbook",
            description="Get the runbook for a Meridian service",
            input_schema={
                "type": "object",
                "properties": {"service": {"type": "string"}},
                "required": ["service"],
            },
            handler=get_runbook,
        ),
        Tool(
            name="list_threat_intel",
            description="List current threat intelligence entries",
            input_schema={"type": "object", "properties": {}},
            handler=list_threat_intel,
        ),
    )
