import pytest

from meridian.models import IncidentStatus, Severity, TicketStatus
from meridian.substrate import MeridianSubstrate


@pytest.fixture
def substrate():
    return MeridianSubstrate(seed=42)


def test_load_alerts(substrate):
    alerts = substrate.get_alerts()
    assert len(alerts) >= 3
    assert all(hasattr(a, "id") for a in alerts)


def test_filter_alerts_by_severity(substrate):
    p1s = substrate.get_alerts(severity=Severity.P1)
    assert all(a.severity == Severity.P1 for a in p1s)
    assert len(p1s) > 0


def test_get_alert_by_id(substrate):
    alert = substrate.get_alert("alert-001")
    assert alert.id == "alert-001"
    assert alert.service == "api-gateway"


def test_get_alert_missing_raises(substrate):
    with pytest.raises(KeyError):
        substrate.get_alert("does-not-exist")


def test_random_alert_deterministic_with_seed(substrate):
    a1 = substrate.get_alert()
    a2 = MeridianSubstrate(seed=42).get_alert()
    assert a1.id == a2.id


def test_load_incidents(substrate):
    incidents = substrate.get_incidents()
    assert len(incidents) >= 2


def test_filter_incidents_by_status(substrate):
    resolved = substrate.get_incidents(status=IncidentStatus.RESOLVED)
    assert all(i.status == IncidentStatus.RESOLVED for i in resolved)


def test_incident_has_timeline(substrate):
    inc = substrate.get_incident("inc-2024-001")
    assert len(inc.timeline) >= 3
    assert inc.root_cause is not None


def test_load_prs(substrate):
    prs = substrate.get_prs()
    assert len(prs) >= 3


def test_filter_prs_by_label(substrate):
    sec_prs = substrate.get_prs(label="security")
    assert all("security" in pr.labels for pr in sec_prs)


def test_load_tickets(substrate):
    tickets = substrate.get_tickets()
    assert len(tickets) >= 3


def test_filter_tickets_by_status(substrate):
    open_tickets = substrate.get_tickets(status=TicketStatus.OPEN)
    assert all(t.status == TicketStatus.OPEN for t in open_tickets)


def test_load_threat_intel(substrate):
    threats = substrate.get_threat_intel()
    assert len(threats) >= 3


def test_filter_threat_intel_by_type(substrate):
    cves = substrate.get_threat_intel(type_filter="cve")
    assert all(t.type == "cve" for t in cves)


def test_get_runbook_exists(substrate):
    rb = substrate.get_runbook("api_gateway")
    assert "API Gateway" in rb
    assert "rollback" in rb.lower()


def test_get_runbook_missing_returns_placeholder(substrate):
    rb = substrate.get_runbook("nonexistent-service")
    assert "No runbook found" in rb


def test_list_runbooks(substrate):
    books = substrate.list_runbooks()
    assert "api_gateway" in books
    assert "database" in books


def test_incident_context(substrate):
    ctx = substrate.incident_context("inc-2024-001")
    assert "incident" in ctx
    assert "related_alerts" in ctx
    assert "runbooks" in ctx
    assert ctx["incident"].id == "inc-2024-001"


def test_alert_to_prompt(substrate):
    alert = substrate.get_alert("alert-001")
    prompt = alert.to_prompt()
    assert "P1" in prompt
    assert "api-gateway" in prompt


def test_incident_to_prompt(substrate):
    inc = substrate.get_incident("inc-2024-001")
    prompt = inc.to_prompt()
    assert "P1" in prompt
    assert "api-gateway" in prompt


def test_ticket_to_prompt(substrate):
    tickets = substrate.get_tickets()
    prompt = tickets[0].to_prompt()
    assert "[TICKET" in prompt


def test_threat_intel_to_prompt(substrate):
    threats = substrate.get_threat_intel(type_filter="cve")
    prompt = threats[0].to_prompt()
    assert "CVE" in prompt or "THREAT" in prompt
