"""Observation isolation, message/action schema validation, and the scripted strategy."""
import json

import pytest
from pydantic import ValidationError

from parley.agents import ScriptedAgent, observe, system_prompt
from parley.models import AgentAction, AgentDecision, Message


def test_observation_contains_only_own_config_and_own_sessions(market):
    market.send_offer("S1", "B1-S1", 110, "standard", note="opening")
    market.send_offer("S1", "B2-S1", 130, "priority")
    obs = observe(market, "B1")
    assert obs["you"]["id"] == "B1" and obs["you"]["budget"] == 120
    assert {s["session_id"] for s in obs["sessions"]} == {"B1-S1", "B1-S2"}
    text = json.dumps(obs)
    for other in ("B2", "S1", "S2"):
        assert f'"id": "{other}"' not in text
    assert "130" not in text  # B2's terms are not visible to B1
    for value in (150, 80, 90):  # other agents' budgets/floors
        assert str(value) not in text


def test_observation_marks_turns_and_exposes_public_history(market):
    market.send_offer("S1", "B1-S1", 110, "standard", reason="OPENING", note="hi")
    b1 = {s["session_id"]: s for s in observe(market, "B1")["sessions"]}
    assert b1["B1-S1"]["your_turn"] and not b1["B1-S2"]["your_turn"]
    assert b1["B1-S1"]["current_offer"]["price"] == 110
    assert b1["B1-S1"]["history"] == [{"round": 1, "sender": "S1", "kind": "OFFER", "offer_id": "O1",
                                       "price": 110, "tier": "standard", "reason": "OPENING", "note": "hi"}]


def test_message_schema_rejects_unknown_fields():
    with pytest.raises(ValidationError):
        Message(sender="B1", recipient="S1", session_id="B1-S1", kind="OFFER", budget=120)


def test_agent_decision_rejects_unknown_kinds_and_fields():
    with pytest.raises(ValidationError):
        AgentDecision.model_validate({"rationale": "x", "actions": [{"session_id": "B1-S1", "kind": "STEAL"}]})
    with pytest.raises(ValidationError):
        AgentAction.model_validate({"session_id": "B1-S1", "kind": "OFFER", "price": 1, "owner": "S2"})


def test_scripted_seller_opens_at_target_and_buyer_counters(market):
    seller = ScriptedAgent().decide(observe(market, "S1"))
    assert [(a.session_id, a.kind, a.price, a.tier) for a in seller.actions] == [
        ("B1-S1", "OFFER", 110, "standard"), ("B2-S1", "OFFER", 110, "standard")]
    for a in seller.actions:
        market.send_offer("S1", a.session_id, a.price, a.tier)
    buyer = ScriptedAgent().decide(observe(market, "B2"))
    (counter,) = buyer.actions
    assert (counter.kind, counter.tier) == ("OFFER", "priority")  # B2 only accepts priority


def test_scripted_buyer_accepts_only_best_acceptable_offer(market):
    market.send_offer("S1", "B1-S1", 80, "standard")
    market.send_offer("S2", "B1-S2", 75, "standard")
    kinds = {a.session_id: a.kind for a in ScriptedAgent().decide(observe(market, "B1")).actions}
    assert kinds == {"B1-S2": "ACCEPT", "B1-S1": "WAIT"}


def test_scripted_agents_never_breach_hard_limits(market):
    market.send_offer("S1", "B1-S1", 500, "standard")
    (a,) = ScriptedAgent().decide(observe(market, "B1")).actions
    assert a.kind == "OFFER" and a.price <= 120


def test_system_prompts_name_the_agent_and_its_private_fields():
    assert "You are B1" in system_prompt("buyer", "B1") and "budget" in system_prompt("buyer", "B1")
    assert "You are S2" in system_prompt("seller", "S2") and "floor" in system_prompt("seller", "S2")
