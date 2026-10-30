"""Deterministic state transitions and integrity invariants of the Market engine."""
from parley.models import OfferStatus, SessionStatus


def test_sessions_cover_every_buyer_seller_pair(market):
    assert sorted(market.sessions) == ["B1-S1", "B1-S2", "B2-S1", "B2-S2"]
    assert all(s.status == SessionStatus.OPEN for s in market.sessions.values())


def test_turns_start_with_seller_then_alternate(market):
    s = market.sessions["B1-S1"]
    assert market.whose_turn(s) == "S1"
    market.send_offer("S1", "B1-S1", 110, "standard")
    assert market.whose_turn(s) == "B1"
    market.send_offer("B1", "B1-S1", 90, "standard")
    assert market.whose_turn(s) == "S1"


def test_counteroffer_supersedes_previous_offer(market):
    o1 = market.send_offer("S1", "B1-S1", 110, "standard")
    o2 = market.send_offer("B1", "B1-S1", 90, "priority")
    assert o1.status == OfferStatus.SUPERSEDED and o2.status == OfferStatus.ACTIVE
    assert (o2.proposer, o2.recipient, o2.expires_round) == ("B1", "S1", 3)
    assert market.sessions["B1-S1"].offer_ids == [o1.id, o2.id]


def test_acceptance_is_provisional_and_allocates_nothing(market):
    o = market.send_offer("S1", "B1-S1", 100, "standard")
    assert market.accept_offer("B1", "B1-S1", o.id)
    assert o.status == OfferStatus.ACCEPTED
    assert market.sessions["B1-S1"].status == SessionStatus.AGREED
    assert market.bookings == []
    assert market.whose_turn(market.sessions["B1-S1"]) == "B1"


def test_commit_books_and_closes_sellers_other_sessions_only(market):
    o = market.send_offer("S1", "B1-S1", 100, "standard")
    market.accept_offer("B1", "B1-S1", o.id)
    booking = market.commit_booking("B1", "B1-S1")
    assert (booking.buyer, booking.seller, booking.price, booking.tier) == ("B1", "S1", 100, "standard")
    assert market.sessions["B1-S1"].status == SessionStatus.BOOKED
    assert market.sessions["B2-S1"].status == SessionStatus.CLOSED  # S1 has nothing left to sell
    assert market.sessions["B1-S2"].status == SessionStatus.OPEN  # buyer walks away by its own decision


def test_reject_closes_session(market):
    market.send_offer("S1", "B1-S1", 100, "standard")
    assert market.reject_offer("B1", "B1-S1", reason="NOT_VIABLE")
    assert market.sessions["B1-S1"].status == SessionStatus.CLOSED
    assert market.sessions["B1-S1"].closed_reason == "walked away by B1"


def test_terminal_sessions_cannot_be_reopened(market):
    o = market.send_offer("S1", "B1-S1", 100, "standard")
    market.reject_offer("B1", "B1-S1")
    assert not market.accept_offer("B1", "B1-S1", o.id)
    assert market.send_offer("S1", "B1-S1", 95, "standard") is None
    assert market.sessions["B1-S1"].status == SessionStatus.CLOSED
    assert market.trace.of_type("rejected")[-1]["data"]["layer"] == "integrity"


def test_seller_slot_can_be_sold_only_once(market):
    o1 = market.send_offer("S1", "B1-S1", 100, "standard")
    o2 = market.send_offer("S1", "B2-S1", 120, "priority")
    market.accept_offer("B1", "B1-S1", o1.id)
    market.accept_offer("B2", "B2-S1", o2.id)  # a seller may agree twice; only one commit can win
    assert market.commit_booking("B1", "B1-S1")
    assert market.commit_booking("B2", "B2-S1") is None
    assert [b.buyer for b in market.bookings] == ["B1"]


def test_commit_of_already_booked_seller_in_open_session_is_integrity_rejected(market):
    o1 = market.send_offer("S1", "B1-S1", 100, "standard")
    market.accept_offer("B1", "B1-S1", o1.id)
    market.commit_booking("B1", "B1-S1")
    market.sessions["B2-S1"].status = SessionStatus.OPEN  # force a stale open session
    market.send_offer("S1", "B2-S1", 120, "priority")
    assert market.commit_booking("B2", "B2-S1") is None
    assert "already booked" in market.trace.of_type("rejected")[-1]["data"]["reason"]


def test_unknown_session_offer_and_agent_are_rejected(market):
    assert market.send_offer("S1", "B9-S1", 100, "standard") is None
    assert not market.accept_offer("B1", "B1-S1", "O99")
    assert market.read_private_config("B1", "Z9") is None
    assert market.send_offer("Z9", "B1-S1", 100, "standard") is None
    assert len(market.trace.of_type("rejected")) == 4 and market.offers == {}


def test_malformed_offers_are_rejected_without_state_change(market):
    assert market.send_offer("S1", "B1-S1", None, "standard") is None
    assert market.send_offer("S1", "B1-S1", 100, "platinum") is None
    assert market.send_offer("S1", "B1-S1", -5, "standard") is None
    assert market.send_offer("S1", "B1-S1", 100, "standard", note="x" * 201) is None
    assert market.send_offer("S1", "B1-S1", 100, "standard", reason="TRUST_ME") is None
    assert market.offers == {} and market.messages == []
    assert {e["data"]["layer"] for e in market.trace.of_type("rejected")} == {"validation"}


def test_delivered_messages_are_typed_public_records(market):
    market.send_offer("S1", "B1-S1", 110, "standard", reason="OPENING", note="hello")
    (round_, msg), = market.messages
    assert round_ == 1
    assert msg.model_dump() == {"sender": "S1", "recipient": "B1", "session_id": "B1-S1", "kind": "OFFER",
                                "offer_id": "O1", "price": 110, "tier": "standard", "reason": "OPENING", "note": "hello"}
    assert market.trace.of_type("message")[0]["visibility"] == "public"
