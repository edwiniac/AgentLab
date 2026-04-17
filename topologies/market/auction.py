"""
Pure auction logic — no LLM calls, fully deterministic.

The auction engine collects bids, applies constraints, scores them, and picks
a winner. The topology code calls this after gathering bids from contractor agents.
"""
from __future__ import annotations

from dataclasses import dataclass, field

TASK_BASE_VALUE = 100.0         # virtual currency reward for task completion
STARTING_BUDGET = 500.0         # each contractor starts with this
MIN_BID_CONFIDENCE = 0.3        # bids below this are rejected (kamikaze protection)
TAX_RATE = 0.05                 # fraction of budget taxed per round (anti-monopoly)
GENERALIST_ROLE = "generalist"  # role that is always the last-resort bidder


@dataclass
class BidRecord:
    agent_role: str
    task_id: str
    amount: float
    confidence: float
    rationale: str = ""


@dataclass
class ContractorState:
    agent_role: str
    specialty: str
    budget: float = field(default_factory=lambda: STARTING_BUDGET)
    wins: int = 0
    losses: int = 0

    def can_bid(self, amount: float) -> bool:
        return amount > 0 and amount <= self.budget

    def apply_tax(self) -> None:
        self.budget *= (1.0 - TAX_RATE)

    def charge(self, amount: float) -> None:
        self.budget -= amount

    def credit(self, amount: float) -> None:
        self.budget += amount


@dataclass
class AuctionResult:
    task_id: str
    winner_role: str | None
    winning_bid: float
    winner_confidence: float
    all_bids: list[BidRecord] = field(default_factory=list)
    market_failure: bool = False


def run_auction(
    task_id: str,
    bids: list[BidRecord],
    states: dict[str, ContractorState],
) -> AuctionResult:
    """
    Select the winning bid for a task.

    Scoring formula: confidence * (TASK_BASE_VALUE / (amount + TASK_BASE_VALUE))
    This rewards high confidence and low cost equally.

    Constraints applied:
    - Confidence must be >= MIN_BID_CONFIDENCE
    - Amount must not exceed contractor's current budget
    - Generalist is only eligible if no specialist bid qualifies

    Tie-break: contractor with higher current budget wins.
    """
    # Filter invalid bids
    valid: list[BidRecord] = []
    for bid in bids:
        if bid.confidence < MIN_BID_CONFIDENCE:
            continue
        state = states.get(bid.agent_role)
        if state is None:
            continue
        if not state.can_bid(bid.amount):
            continue
        valid.append(bid)

    if not valid:
        return AuctionResult(
            task_id=task_id,
            winner_role=None,
            winning_bid=0.0,
            winner_confidence=0.0,
            all_bids=bids,
            market_failure=True,
        )

    # Separate specialist bids from generalist bids
    specialist_bids = [b for b in valid if b.agent_role != GENERALIST_ROLE]
    generalist_bids = [b for b in valid if b.agent_role == GENERALIST_ROLE]

    # Prefer specialists; only use generalist if no specialist bid qualifies
    candidates = specialist_bids if specialist_bids else generalist_bids

    def score(bid: BidRecord) -> tuple[float, float]:
        s = bid.confidence * (TASK_BASE_VALUE / (bid.amount + TASK_BASE_VALUE))
        budget = states[bid.agent_role].budget
        return (s, budget)

    winner = max(candidates, key=score)
    return AuctionResult(
        task_id=task_id,
        winner_role=winner.agent_role,
        winning_bid=winner.amount,
        winner_confidence=winner.confidence,
        all_bids=bids,
        market_failure=False,
    )


def apply_round_outcome(
    result: AuctionResult,
    states: dict[str, ContractorState],
    task_success: bool,
) -> None:
    """Update budgets after a task round. Called by topology after winner executes."""
    if result.market_failure or result.winner_role is None:
        return

    state = states[result.winner_role]
    state.charge(result.winning_bid)

    if task_success:
        state.credit(TASK_BASE_VALUE)  # earn back the task value
        state.wins += 1
    else:
        state.losses += 1

    # Apply anti-monopoly tax to all contractors
    for s in states.values():
        s.apply_tax()
