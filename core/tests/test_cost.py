import pytest

from core.cost import CostCeilingExceeded, CostGuard


def test_charge_accumulates():
    g = CostGuard(ceiling_usd=1.00)
    g.charge(0.10)
    g.charge(0.25)
    assert abs(g.spent - 0.35) < 1e-9


def test_remaining_decreases():
    g = CostGuard(ceiling_usd=1.00)
    g.charge(0.30)
    assert abs(g.remaining - 0.70) < 1e-9


def test_remaining_never_negative():
    g = CostGuard(ceiling_usd=0.50)
    with pytest.raises(CostCeilingExceeded):
        g.charge(0.60)
    assert g.remaining == 0.0


def test_raises_on_ceiling_exceeded():
    g = CostGuard(ceiling_usd=0.10)
    with pytest.raises(CostCeilingExceeded) as exc_info:
        g.charge(0.11)
    assert "0.10" in str(exc_info.value)


def test_raises_exactly_at_boundary():
    g = CostGuard(ceiling_usd=0.10)
    g.charge(0.10)      # exactly at ceiling — should NOT raise (<=, not <)
    with pytest.raises(CostCeilingExceeded):
        g.charge(0.001)  # one more cent → raises


def test_invalid_ceiling_raises():
    with pytest.raises(ValueError):
        CostGuard(ceiling_usd=0)
    with pytest.raises(ValueError):
        CostGuard(ceiling_usd=-1)


def test_negative_charge_raises():
    g = CostGuard(1.0)
    with pytest.raises(ValueError):
        g.charge(-0.01)


def test_ceiling_property():
    g = CostGuard(ceiling_usd=2.50)
    assert g.ceiling == 2.50
