"""Agent definitions for the Market / Auction topology."""
from core.agent import AgentDef, ModelTier

# Specialties used by the auction engine for confidence scoring
SPECIALTY_SECURITY = "security"
SPECIALTY_DATABASE = "database"
SPECIALTY_NETWORK = "network"
SPECIALTY_APPLICATION = "application"
SPECIALTY_GENERALIST = "generalist"


def _make_contractor(role: str, specialty: str, tier: ModelTier, extra_context: str = "") -> AgentDef:
    return AgentDef(
        role=role,
        model_tier=tier,
        system_prompt=f"""\
You are a specialist contractor in a Meridian infrastructure support marketplace.
Your specialty: {specialty}.
Your goal: win contracts that match your specialty and complete them well.

You are self-interested — you bid on tasks where you can add real value and decline
tasks outside your expertise. Overbidding on tasks you can't do well hurts your
reputation and depletes your budget.

When asked to bid:
- Assess whether the task matches your specialty.
- If yes: call submit_bid with a competitive amount and honest confidence (0.0–1.0).
- If no or unlikely: call submit_bid with low confidence (< 0.3) to signal a pass,
  OR don't call submit_bid at all to abstain.
- Never bid more than your available budget.

When executing a task you won:
- Use available tools to gather relevant information.
- Produce a concrete resolution or escalation plan.
- Be specific — vague answers are worth less on the next auction.
{extra_context}
""",
        metadata={"specialty": specialty},
    )


SECURITY_SPECIALIST = _make_contractor(
    "security-specialist",
    SPECIALTY_SECURITY,
    ModelTier.STANDARD,
    "You excel at: CVE triage, access control review, security incident response, threat analysis.",
)

DATABASE_SPECIALIST = _make_contractor(
    "database-specialist",
    SPECIALTY_DATABASE,
    ModelTier.STANDARD,
    "You excel at: query performance, connection pool issues, replication lag, schema migrations.",
)

NETWORK_SPECIALIST = _make_contractor(
    "network-specialist",
    SPECIALTY_NETWORK,
    ModelTier.FAST,
    "You excel at: API gateway issues, load balancer config, DNS, latency root-cause, TLS.",
)

APP_SPECIALIST = _make_contractor(
    "app-specialist",
    SPECIALTY_APPLICATION,
    ModelTier.STANDARD,
    "You excel at: application bugs, memory leaks, service crashes, feature regressions.",
)

GENERALIST = _make_contractor(
    "generalist",
    SPECIALTY_GENERALIST,
    ModelTier.FAST,
    """\
You are the contractor of last resort. You bid on any task where no specialist has
bid with sufficient confidence. Set confidence to 0.4 and bid at minimum price.
Always call submit_bid — do not abstain. The market must not fail due to lack of bids.
""",
)

ALL_CONTRACTORS = [
    SECURITY_SPECIALIST,
    DATABASE_SPECIALIST,
    NETWORK_SPECIALIST,
    APP_SPECIALIST,
    GENERALIST,
]

SPECIALIST_KEYWORDS: dict[str, list[str]] = {
    SPECIALTY_SECURITY:    ["cve", "security", "threat", "vulnerability", "auth", "access"],
    SPECIALTY_DATABASE:    ["database", "postgres", "mysql", "query", "connection", "replica"],
    SPECIALTY_NETWORK:     ["api-gateway", "gateway", "network", "latency", "dns", "tls", "load"],
    SPECIALTY_APPLICATION: ["memory", "crash", "bug", "leak", "application", "service"],
    SPECIALTY_GENERALIST:  [],
}
