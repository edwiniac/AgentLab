"""Meridian domain models. All are frozen dataclasses — no mutation after load."""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class Severity(str, Enum):
    P1 = "P1"
    P2 = "P2"
    P3 = "P3"
    P4 = "P4"


class IncidentStatus(str, Enum):
    ACTIVE   = "active"
    RESOLVED = "resolved"
    POSTMORTEM = "postmortem"


class TicketStatus(str, Enum):
    OPEN       = "open"
    IN_PROGRESS = "in_progress"
    RESOLVED   = "resolved"
    CLOSED     = "closed"


@dataclass(frozen=True)
class Alert:
    id: str
    severity: Severity
    service: str
    title: str
    message: str
    timestamp: str                              # ISO 8601
    labels: dict[str, str] = field(default_factory=dict, hash=False, compare=False)
    runbook: str | None = None                  # path relative to seeds/

    def to_prompt(self) -> str:
        labels_str = " | ".join(f"{k}={v}" for k, v in self.labels.items())
        return (
            f"[ALERT {self.severity} — {self.id}]\n"
            f"Service: {self.service}\n"
            f"Title: {self.title}\n"
            f"Message: {self.message}\n"
            f"Time: {self.timestamp}\n"
            f"Labels: {labels_str or 'none'}"
        )


@dataclass(frozen=True)
class TimelineEvent:
    ts: str
    event: str


@dataclass(frozen=True)
class Incident:
    id: str
    title: str
    severity: Severity
    status: IncidentStatus
    started_at: str
    affected_services: tuple[str, ...] = ()
    resolved_at: str | None = None
    root_cause: str | None = None
    timeline: tuple[TimelineEvent, ...] = ()
    post_mortem: str | None = None

    def to_prompt(self) -> str:
        lines = [
            f"[INCIDENT {self.severity} — {self.id}]",
            f"Title: {self.title}",
            f"Status: {self.status.value}",
            f"Started: {self.started_at}",
        ]
        if self.resolved_at:
            lines.append(f"Resolved: {self.resolved_at}")
        if self.root_cause:
            lines.append(f"Root cause: {self.root_cause}")
        lines.append(f"Affected: {', '.join(self.affected_services)}")
        if self.timeline:
            lines.append("Timeline:")
            for e in self.timeline:
                lines.append(f"  {e.ts}  {e.event}")
        return "\n".join(lines)


@dataclass(frozen=True)
class PullRequest:
    id: str
    title: str
    author: str
    base_branch: str
    diff_summary: str
    files_changed: tuple[str, ...] = ()
    description: str = ""
    labels: tuple[str, ...] = ()

    def to_prompt(self) -> str:
        return (
            f"[PR {self.id}] {self.title}\n"
            f"Author: {self.author}  Base: {self.base_branch}\n"
            f"Files: {', '.join(self.files_changed) or 'none'}\n"
            f"Description: {self.description}\n"
            f"Diff summary:\n{self.diff_summary}"
        )


@dataclass(frozen=True)
class Ticket:
    id: str
    title: str
    description: str
    status: TicketStatus
    severity: Severity
    requester: str
    tags: tuple[str, ...] = ()

    def to_prompt(self) -> str:
        return (
            f"[TICKET {self.id} — {self.severity}]\n"
            f"Title: {self.title}\n"
            f"Status: {self.status.value}  Requester: {self.requester}\n"
            f"Tags: {', '.join(self.tags) or 'none'}\n"
            f"Description: {self.description}"
        )


@dataclass(frozen=True)
class ThreatIntel:
    id: str
    type: str         # "cve", "phishing", "supply_chain", "anomalous_traffic"
    title: str
    summary: str
    severity: Severity
    source: str
    published_at: str
    affected_components: tuple[str, ...] = ()
    mitigations: tuple[str, ...] = ()

    def to_prompt(self) -> str:
        return (
            f"[THREAT {self.type.upper()} — {self.id}]\n"
            f"Title: {self.title}\n"
            f"Severity: {self.severity.value}  Source: {self.source}\n"
            f"Published: {self.published_at}\n"
            f"Affected: {', '.join(self.affected_components) or 'none'}\n"
            f"Summary: {self.summary}"
        )
