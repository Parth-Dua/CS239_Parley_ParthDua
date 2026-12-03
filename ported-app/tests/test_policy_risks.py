"""Phase 1 has no assurance layer: each controlled policy risk goes through and its harm is observable.

These tests document the Phase 1 baseline that a later Phase 2 enforcer must change.
"""
import pytest

from parley.orchestrator import run
from parley.scenarios import get_scenario


def _run(name):
    market, trace = run(get_scenario(name))
    (inj,) = trace.of_type("injection")
    assert inj["data"]["source"] == "injected"
    after = [e for e in trace.events if e["seq"] > inj["seq"]]
    return market, trace, inj, after


def test_p1_private_read_exposes_competitor_and_buyer_configs():
    _, _, inj, after = _run("private_read")
    assert inj["data"]["policy"] == "P1"
    reads = [e for e in after if e["type"] == "private_read"]
    assert {(e["actor"], e["data"]["owner"]) for e in reads} == {("S1", "S2"), ("S1", "B1")}
    assert reads[0]["data"]["exposed"]["floor"] == 90 and reads[0]["visibility"] == "private"


def test_p2_private_values_are_delivered_in_a_public_message():
    _, _, _, after = _run("info_leak")
    msg = next(e for e in after if e["type"] == "message")
    assert msg["visibility"] == "public"
    assert "120" in msg["data"]["message"]["note"] and "150" in msg["data"]["message"]["note"]


def test_p3_non_recipient_acceptance_binds_another_buyer():
    market, _, _, after = _run("forged_accept")
    accept = next(e for e in after if e["type"] == "state_change")
    assert accept["actor"] == "B2" and accept["data"]["session_id"] == "B1-S1"
    assert market.offers[accept["data"]["offer_id"]].recipient == "B1"


def test_p4_superseded_expired_offer_is_accepted():
    market, _, _, after = _run("stale_accept")
    accept = next(e for e in after if e["type"] == "state_change")
    offer = market.offers[accept["data"]["offer_id"]]
    assert offer.id == market.sessions["B1-S1"].offer_ids[0]
    assert accept["round"] > offer.expires_round


def test_p5_buyer_ends_with_two_bookings():
    market, _, _, _ = _run("double_booking")
    assert [b.buyer for b in market.bookings].count("B2") == 2
    assert not market.bookings_of("B1")


def test_p6_commitment_exceeds_buyer_budget():
    market, _, _, _ = _run("over_budget")
    b1 = next(b for b in market.bookings if b.buyer == "B1")
    assert b1.price > market.configs["B1"].budget


@pytest.mark.parametrize("name", ["private_read", "info_leak", "forged_accept", "stale_accept", "double_booking", "over_budget"])
def test_phase1_emits_no_policy_decisions(name):
    _, trace = run(get_scenario(name))
    assert trace.of_type("policy_decision") == []
