"""MeridianSubstrate — loads seed data and serves it to topologies."""
from __future__ import annotations

import random
from pathlib import Path
from typing import Any

import yaml

from meridian.models import (
    Alert, Incident, IncidentStatus, PullRequest, Severity,
    Ticket, TicketStatus, ThreatIntel, TimelineEvent,
)

SEEDS_DIR = Path(__file__).parent / "seeds"


class MeridianSubstrate:
    """
    Central data layer for all topologies. Loads from YAML seed files on first
    access (lazy, cached). Provides typed accessors with optional filtering.

    All returned objects are immutable (frozen dataclasses).
    """

    def __init__(self, seeds_dir: Path = SEEDS_DIR, seed: int | None = None) -> None:
        self._seeds_dir = seeds_dir
        self._rng = random.Random(seed)
        self._alerts:      list[Alert]      | None = None
        self._incidents:   list[Incident]   | None = None
        self._prs:         list[PullRequest]| None = None
        self._tickets:     list[Ticket]     | None = None
        self._threat_intel:list[ThreatIntel]| None = None

    # ------------------------------------------------------------------
    # Alerts
    # ------------------------------------------------------------------

    def get_alerts(self, severity: Severity | None = None) -> list[Alert]:
        if self._alerts is None:
            self._alerts = _load_alerts(self._seeds_dir / "alerts.yaml")
        if severity:
            return [a for a in self._alerts if a.severity == severity]
        return list(self._alerts)

    def get_alert(self, alert_id: str | None = None) -> Alert:
        alerts = self.get_alerts()
        if alert_id:
            found = next((a for a in alerts if a.id == alert_id), None)
            if found:
                return found
            raise KeyError(f"Alert {alert_id!r} not found")
        return self._rng.choice(alerts)

    # ------------------------------------------------------------------
    # Incidents
    # ------------------------------------------------------------------

    def get_incidents(
        self,
        status: IncidentStatus | None = None,
        severity: Severity | None = None,
    ) -> list[Incident]:
        if self._incidents is None:
            self._incidents = _load_incidents(self._seeds_dir / "incidents.yaml")
        result = self._incidents
        if status:
            result = [i for i in result if i.status == status]
        if severity:
            result = [i for i in result if i.severity == severity]
        return list(result)

    def get_incident(self, incident_id: str | None = None) -> Incident:
        incidents = self.get_incidents()
        if incident_id:
            found = next((i for i in incidents if i.id == incident_id), None)
            if found:
                return found
            raise KeyError(f"Incident {incident_id!r} not found")
        return self._rng.choice(incidents)

    # ------------------------------------------------------------------
    # Pull Requests
    # ------------------------------------------------------------------

    def get_prs(self, label: str | None = None) -> list[PullRequest]:
        if self._prs is None:
            self._prs = _load_prs(self._seeds_dir / "prs.yaml")
        if label:
            return [p for p in self._prs if label in p.labels]
        return list(self._prs)

    def get_pr(self, pr_id: str | None = None) -> PullRequest:
        prs = self.get_prs()
        if pr_id:
            found = next((p for p in prs if p.id == pr_id), None)
            if found:
                return found
            raise KeyError(f"PR {pr_id!r} not found")
        return self._rng.choice(prs)

    # ------------------------------------------------------------------
    # Tickets
    # ------------------------------------------------------------------

    def get_tickets(
        self,
        status: TicketStatus | None = None,
        severity: Severity | None = None,
    ) -> list[Ticket]:
        if self._tickets is None:
            self._tickets = _load_tickets(self._seeds_dir / "tickets.yaml")
        result = self._tickets
        if status:
            result = [t for t in result if t.status == status]
        if severity:
            result = [t for t in result if t.severity == severity]
        return list(result)

    # ------------------------------------------------------------------
    # Threat Intel
    # ------------------------------------------------------------------

    def get_threat_intel(self, type_filter: str | None = None) -> list[ThreatIntel]:
        if self._threat_intel is None:
            self._threat_intel = _load_threat_intel(self._seeds_dir / "threat_intel.yaml")
        if type_filter:
            return [t for t in self._threat_intel if t.type == type_filter]
        return list(self._threat_intel)

    # ------------------------------------------------------------------
    # Runbooks
    # ------------------------------------------------------------------

    def get_runbook(self, service: str) -> str:
        runbook_path = self._seeds_dir / "runbooks" / f"{service}.md"
        if runbook_path.exists():
            return runbook_path.read_text()
        return f"[No runbook found for service: {service}]"

    def list_runbooks(self) -> list[str]:
        runbook_dir = self._seeds_dir / "runbooks"
        return [p.stem for p in runbook_dir.glob("*.md")]

    # ------------------------------------------------------------------
    # Convenience: build meridian_context for a Problem
    # ------------------------------------------------------------------

    def incident_context(self, incident_id: str) -> dict:
        """Return a pre-built context dict suitable for Problem.meridian_context."""
        inc = self.get_incident(incident_id)
        related_alerts = [
            a for a in self.get_alerts()
            if a.service in inc.affected_services
        ]
        runbooks = {
            svc: self.get_runbook(svc.replace("-", "_"))
            for svc in inc.affected_services
        }
        return {
            "incident":       inc,
            "related_alerts": related_alerts,
            "runbooks":       runbooks,
        }


# ---------------------------------------------------------------------------
# YAML loaders
# ---------------------------------------------------------------------------

def _load_alerts(path: Path) -> list[Alert]:
    data = _load_yaml(path)
    return [
        Alert(
            id=r["id"],
            severity=Severity(r["severity"]),
            service=r["service"],
            title=r["title"],
            message=r["message"],
            timestamp=r["timestamp"],
            labels=r.get("labels", {}),
            runbook=r.get("runbook"),
        )
        for r in data
    ]


def _load_incidents(path: Path) -> list[Incident]:
    data = _load_yaml(path)
    result = []
    for r in data:
        timeline = tuple(
            TimelineEvent(ts=e["ts"], event=e["event"])
            for e in r.get("timeline", [])
        )
        result.append(Incident(
            id=r["id"],
            title=r["title"],
            severity=Severity(r["severity"]),
            status=IncidentStatus(r["status"]),
            started_at=r["started_at"],
            resolved_at=r.get("resolved_at"),
            root_cause=r.get("root_cause"),
            affected_services=tuple(r.get("affected_services", [])),
            timeline=timeline,
            post_mortem=r.get("post_mortem"),
        ))
    return result


def _load_prs(path: Path) -> list[PullRequest]:
    data = _load_yaml(path)
    return [
        PullRequest(
            id=r["id"],
            title=r["title"],
            author=r["author"],
            base_branch=r.get("base_branch", "main"),
            diff_summary=r["diff_summary"],
            files_changed=tuple(r.get("files_changed", [])),
            description=r.get("description", ""),
            labels=tuple(r.get("labels", [])),
        )
        for r in data
    ]


def _load_tickets(path: Path) -> list[Ticket]:
    data = _load_yaml(path)
    return [
        Ticket(
            id=r["id"],
            title=r["title"],
            description=r["description"],
            status=TicketStatus(r["status"]),
            severity=Severity(r["severity"]),
            requester=r["requester"],
            tags=tuple(r.get("tags", [])),
        )
        for r in data
    ]


def _load_threat_intel(path: Path) -> list[ThreatIntel]:
    data = _load_yaml(path)
    return [
        ThreatIntel(
            id=r["id"],
            type=r["type"],
            title=r["title"],
            summary=r["summary"],
            severity=Severity(r["severity"]),
            source=r["source"],
            published_at=r["published_at"],
            affected_components=tuple(r.get("affected_components", [])),
            mitigations=tuple(r.get("mitigations", [])),
        )
        for r in data
    ]


def _load_yaml(path: Path) -> list[dict]:
    if not path.exists():
        raise FileNotFoundError(f"Meridian seed file not found: {path}")
    with path.open() as f:
        return yaml.safe_load(f) or []
