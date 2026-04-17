"""
Blackboard wrapper — thin layer over InMemoryEnvironment.

Adds proposition management and convergence checks on top of the core
Environment abstraction. The underlying append/subscribe mechanism is
unchanged — we are using the abstraction, not replacing it.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from core.environment import InMemoryEnvironment

BOARD_KEY = "propositions"


@dataclass
class Proposition:
    domain: str
    agent_role: str
    finding: str
    evidence: str
    round_number: int = 0

    def to_dict(self) -> dict:
        return {
            "domain": self.domain,
            "agent_role": self.agent_role,
            "finding": self.finding,
            "evidence": self.evidence,
            "round": self.round_number,
        }

    def to_board_text(self) -> str:
        return (
            f"[{self.domain.upper()} by {self.agent_role}, round {self.round_number}]\n"
            f"FINDING: {self.finding}\n"
            f"EVIDENCE: {self.evidence}"
        )

    @classmethod
    def from_text(cls, text: str, agent_role: str, round_number: int = 0) -> "Proposition | None":
        """Parse a KS agent's free-text output into a Proposition, or return None on PASS."""
        if not text or text.strip().upper() == "PASS":
            return None
        finding = evidence = domain = ""
        for line in text.splitlines():
            l = line.strip()
            if l.upper().startswith("DOMAIN:"):
                domain = l.split(":", 1)[1].strip().lower()
            elif l.upper().startswith("FINDING:"):
                finding = l.split(":", 1)[1].strip()
            elif l.upper().startswith("EVIDENCE:"):
                evidence = l.split(":", 1)[1].strip()
        if not finding:
            # Fallback: treat entire response as a finding
            finding = text.strip()[:500]
            evidence = "derived from board state"
        # Infer domain from agent role if not specified
        if not domain:
            for d in ["timeline", "performance", "security", "dependency"]:
                if d in agent_role:
                    domain = d
                    break
            if not domain:
                domain = "general"
        return cls(domain=domain, agent_role=agent_role, finding=finding, evidence=evidence, round_number=round_number)


class Blackboard:
    """
    Append-only proposition store. Wraps InMemoryEnvironment.

    KS agents write propositions. The topology checks convergence.
    The Synthesizer reads the full board state.
    """

    def __init__(self) -> None:
        self._env = InMemoryEnvironment()

    async def seed(self, key: str, value: str) -> None:
        """Write seed data (Meridian context) to a named board key."""
        await self._env.write(f"seed:{key}", value)

    async def read_seed(self, key: str) -> str:
        data = await self._env.read(f"seed:{key}")
        return str(data) if data else ""

    async def add_proposition(self, prop: Proposition) -> None:
        await self._env.append(BOARD_KEY, prop.to_dict())

    async def get_propositions(self) -> list[Proposition]:
        raw = await self._env.read_log(BOARD_KEY)
        return [
            Proposition(
                domain=d["domain"],
                agent_role=d["agent_role"],
                finding=d["finding"],
                evidence=d["evidence"],
                round_number=d.get("round", 0),
            )
            for d in raw
        ]

    async def convergence_check(self, required_domains: int = 3) -> bool:
        """Return True when at least required_domains distinct domains have a proposition."""
        props = await self.get_propositions()
        return len({p.domain for p in props}) >= required_domains

    async def board_summary(self) -> str:
        """Full board state as text — used as context for Synthesizer and KS agents."""
        snap = await self._env.snapshot()
        seeds_available = [
            k.removeprefix("seed:")
            for k in snap.get("state", {}).keys()
            if k.startswith("seed:")
        ]
        seed_texts = [
            f"--- SEED: {k} ---\n{await self.read_seed(k)}"
            for k in seeds_available
        ]
        props = await self.get_propositions()
        prop_texts = [p.to_board_text() for p in props]

        parts = []
        if seed_texts:
            parts.append("=== SEED DATA ===\n" + "\n\n".join(seed_texts))
        if prop_texts:
            parts.append("=== PROPOSITIONS ===\n" + "\n\n".join(prop_texts))
        else:
            parts.append("=== PROPOSITIONS ===\n(none yet)")
        return "\n\n".join(parts)

    async def proposition_count(self) -> int:
        return await self._env.log_length(BOARD_KEY)
