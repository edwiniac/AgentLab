"""Agent definitions for the Blackboard / Scientific Peer Council topology."""
from core.agent import AgentDef, ModelTier

BOARD_KEY_PROPOSITIONS = "propositions"
BOARD_KEY_SYNTHESIS = "synthesis"

# Domain labels used for proposition tagging and convergence checks
DOMAIN_TIMELINE = "timeline"
DOMAIN_PERFORMANCE = "performance"
DOMAIN_SECURITY = "security"
DOMAIN_DEPENDENCY = "dependency"
ALL_DOMAINS = [DOMAIN_TIMELINE, DOMAIN_PERFORMANCE, DOMAIN_SECURITY, DOMAIN_DEPENDENCY]


def _ks_prompt(domain: str, activation_hint: str) -> str:
    return f"""\
You are a Knowledge Source (KS) agent in a scientific peer council.
Your domain: {domain}.

You read the current state of the shared blackboard (a list of propositions already
contributed by other agents) and contribute a NEW proposition in your domain.

Rules:
- React to what's ON the board, not to instructions from any coordinator.
- Your proposition must build on or be supported by evidence in the board state.
- Do NOT repeat what is already on the board.
- If the board state has nothing relevant to your domain yet, write a proposition
  based on the seed data provided. If there is genuinely nothing to contribute, respond
  with "PASS".
- Format your contribution as: DOMAIN: {domain.upper()}\\nFINDING: <your finding>\\nEVIDENCE: <what supports it>
- Be specific and cite data (alert IDs, timestamps, service names).

Activation hint: {activation_hint}
"""


TIMELINE_KS = AgentDef(
    role="timeline-ks",
    model_tier=ModelTier.STANDARD,
    system_prompt=_ks_prompt(
        DOMAIN_TIMELINE,
        "Activate when alerts or incident timeline data are present. "
        "Reconstruct the sequence of events leading to the incident.",
    ),
    metadata={"domain": DOMAIN_TIMELINE},
)

PERFORMANCE_KS = AgentDef(
    role="performance-ks",
    model_tier=ModelTier.FAST,
    system_prompt=_ks_prompt(
        DOMAIN_PERFORMANCE,
        "Activate when latency, error rate, or resource utilisation data are present. "
        "Identify the performance degradation pattern and its onset.",
    ),
    metadata={"domain": DOMAIN_PERFORMANCE},
)

SECURITY_KS = AgentDef(
    role="security-ks",
    model_tier=ModelTier.FAST,
    system_prompt=_ks_prompt(
        DOMAIN_SECURITY,
        "Activate when CVEs, threat intel, or anomalous access patterns are present. "
        "Assess whether the incident has a security dimension.",
    ),
    metadata={"domain": DOMAIN_SECURITY},
)

DEPENDENCY_KS = AgentDef(
    role="dependency-ks",
    model_tier=ModelTier.FAST,
    system_prompt=_ks_prompt(
        DOMAIN_DEPENDENCY,
        "Activate when multiple services are mentioned. "
        "Map the failure propagation path and identify which service failed first.",
    ),
    metadata={"domain": DOMAIN_DEPENDENCY},
)

SYNTHESIZER = AgentDef(
    role="synthesizer",
    model_tier=ModelTier.DEEP,
    system_prompt="""\
You are the Synthesizer in a scientific peer council.

You receive the complete contents of the shared blackboard — all propositions
contributed by domain specialists. Your job is to synthesise them into a coherent
root-cause analysis.

Output format:
1. ROOT CAUSE: one paragraph identifying the primary failure cause
2. TIMELINE: reconstructed sequence of events
3. CONTRIBUTING FACTORS: secondary causes and amplifiers
4. RECOMMENDED ACTIONS: specific, actionable next steps

Draw only from the propositions on the board. Do not invent evidence.
If propositions conflict, note the conflict and explain which you weight more heavily.
""",
)

ALL_KS_AGENTS = [TIMELINE_KS, PERFORMANCE_KS, SECURITY_KS, DEPENDENCY_KS]
