from __future__ import annotations


class CostCeilingExceeded(Exception):
    """Raised when a run exceeds its configured cost ceiling."""


class CostGuard:
    """
    Tracks spending for a single run and raises CostCeilingExceeded if the
    configured ceiling is hit.

    Every topology's run() method receives a CostGuard instance. AgentRuntime
    calls charge() after each LLM response. Topologies must not bypass this.
    """

    def __init__(self, ceiling_usd: float = 1.00) -> None:
        if ceiling_usd <= 0:
            raise ValueError(f"ceiling_usd must be positive, got {ceiling_usd}")
        self._ceiling = ceiling_usd
        self._spent = 0.0

    def charge(self, amount: float) -> None:
        """Add amount to running total. Raises CostCeilingExceeded if over limit."""
        if amount < 0:
            raise ValueError(f"charge amount must be non-negative, got {amount}")
        self._spent += amount
        if self._spent > self._ceiling:
            raise CostCeilingExceeded(
                f"Run exceeded ${self._ceiling:.2f} ceiling "
                f"(spent ${self._spent:.4f})"
            )

    @property
    def spent(self) -> float:
        return self._spent

    @property
    def remaining(self) -> float:
        return max(0.0, self._ceiling - self._spent)

    @property
    def ceiling(self) -> float:
        return self._ceiling

    def __repr__(self) -> str:
        return (
            f"CostGuard(spent=${self._spent:.4f}, "
            f"ceiling=${self._ceiling:.2f}, "
            f"remaining=${self.remaining:.4f})"
        )
