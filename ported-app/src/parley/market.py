"""Deterministic negotiation state engine.

Agents never mutate state directly: the runner dispatches their proposed actions to these operations.
Each operation (1) validates structural integrity, (2) crosses the policy boundary, (3) mutates state.

Integrity rules here hold in every phase and are not policies: referenced agents/sessions/offers must
exist, messages must match the typed schema, BOOKED/CLOSED sessions are terminal, and a seller's single
slot can never be sold twice. Who may do what, offer currency, turn order, and principals' limits are
policies (policy.md) and are deliberately NOT checked here.
"""
from pydantic import ValidationError

from .models import (
    OFFER_TTL_ROUNDS,
    TIERS,
    AgentConfig,
    Booking,
    Message,
    Offer,
    OfferStatus,
    Session,
    SessionStatus,
)
from policy_port.adapter import gate, observe_delivery, observe_market_init
from .policy import NoEnforcement
from .trace import Trace


class Market:
    @observe_market_init
    def __init__(self, configs: list[AgentConfig], trace: Trace, policy=None):
        policy = policy or NoEnforcement()
        self.configs: dict[str, AgentConfig] = {c.id: c for c in configs}
        self.policy, self.trace = policy, trace
        self.sessions: dict[str, Session] = {}
        self.offers: dict[str, Offer] = {}
        self.bookings: list[Booking] = []
        self.messages: list[tuple[int, Message]] = []  # delivered messages with their round
        self.round = 0
        buyers = [c.id for c in configs if c.role == "buyer"]
        sellers = [c.id for c in configs if c.role == "seller"]
        for b in buyers:
            for s in sellers:
                sid = f"{b}-{s}"
                self.sessions[sid] = Session(id=sid, buyer=b, seller=s)

    # ---- read-only helpers ----

    def whose_turn(self, session: Session) -> str | None:
        if session.status == SessionStatus.AGREED:
            return session.buyer  # buyer decides whether to commit
        if session.status != SessionStatus.OPEN:
            return None
        if not session.offer_ids:
            return session.seller  # sellers open
        return self.offers[session.current_offer_id].recipient

    def bookings_of(self, agent_id: str) -> list[Booking]:
        return [b for b in self.bookings if agent_id in (b.buyer, b.seller)]

    def sessions_of(self, agent_id: str) -> list[Session]:
        return [s for s in self.sessions.values() if agent_id in (s.buyer, s.seller)]

    def is_finished(self) -> bool:
        return all(s.status in (SessionStatus.BOOKED, SessionStatus.CLOSED) for s in self.sessions.values())

    # ---- trace helpers ----

    def _reject(self, actor: str, operation: str, reason: str, layer: str = "integrity") -> None:
        self.trace.add("rejected", actor, "system", operation=operation, layer=layer, reason=reason)

    def _authorize(self, actor: str, operation: str, **request) -> bool:
        """Policy boundary. Phase 1's NoEnforcement always allows and emits nothing."""
        result = self.policy.authorize(self, actor, operation, **request)
        if result.enforced:
            self.trace.add("policy_decision", actor, "system", operation=operation,
                           allowed=result.allowed, result=result)
        return result.allowed

    def _message(self, actor: str, operation: str, **fields) -> Message | None:
        try:
            return Message(sender=actor, **fields)
        except ValidationError as e:
            self._reject(actor, operation, f"Malformed message: {e.errors()[0]['msg']}", layer="validation")
            return None

    @observe_delivery
    def _deliver(self, message: Message) -> None:
        self.messages.append((self.round, message))
        self.trace.add("message", message.sender, "public", message=message)

    def _state(self, actor: str, change: str, **data) -> None:
        self.trace.add("state_change", actor, "public", change=change, **data)

    def _lookup(self, actor: str, operation: str, session_id: str) -> Session | None:
        if actor not in self.configs:
            self._reject(actor, operation, f"Unknown agent {actor}")
            return None
        session = self.sessions.get(session_id)
        if session is None:
            self._reject(actor, operation, f"Unknown session {session_id}")
        elif session.status in (SessionStatus.BOOKED, SessionStatus.CLOSED):
            self._reject(actor, operation, f"Session {session_id} is {session.status.value} (terminal state)")
            return None
        return session

    # ---- protected operations (tools) ----

    @gate("read_private_config")
    def read_private_config(self, actor: str, owner: str) -> AgentConfig | None:
        if actor not in self.configs or owner not in self.configs:
            self._reject(actor, "read_private_config", f"Unknown agent {owner}")
            return None
        if not self._authorize(actor, "read_private_config", owner=owner):
            return None
        config = self.configs[owner]
        if owner != actor:  # only reachable when no policy blocks it (Phase 1)
            self.trace.add("private_read", actor, "private", owner=owner, exposed=config)
        return config

    @gate("send_offer")
    def send_offer(self, actor: str, session_id: str, price: int | None, tier: str | None,
                   reason: str | None = None, note: str = "") -> Offer | None:
        session = self._lookup(actor, "send_offer", session_id)
        if session is None:
            return None
        if price is None or price <= 0 or tier not in TIERS:
            self._reject(actor, "send_offer", "An offer needs a positive integer price and a valid tier", "validation")
            return None
        offer_id = f"O{len(self.offers) + 1}"
        message = self._message(actor, "send_offer", recipient=session.counterparty(actor), session_id=session_id,
                                kind="OFFER", offer_id=offer_id, price=price, tier=tier, reason=reason, note=note)
        if message is None or not self._authorize(actor, "send_offer", session_id=session_id, message=message):
            return None
        if session.current_offer_id and self.offers[session.current_offer_id].status == OfferStatus.ACTIVE:
            self.offers[session.current_offer_id].status = OfferStatus.SUPERSEDED
        offer = Offer(id=offer_id, session_id=session_id, proposer=actor, recipient=message.recipient,
                      price=price, tier=tier, created_round=self.round,
                      expires_round=self.round + OFFER_TTL_ROUNDS)
        self.offers[offer_id] = offer
        session.offer_ids.append(offer_id)
        self._deliver(message)
        self._state(actor, "offer_created", session_id=session_id, offer=offer)
        return offer

    @gate("accept_offer")
    def accept_offer(self, actor: str, session_id: str, offer_id: str | None,
                     reason: str | None = None, note: str = "") -> bool:
        session = self._lookup(actor, "accept_offer", session_id)
        if session is None:
            return False
        offer = self.offers.get(offer_id or "")
        if offer is None or offer.session_id != session_id:
            self._reject(actor, "accept_offer", f"Offer {offer_id} does not exist in session {session_id}")
            return False
        message = self._message(actor, "accept_offer", recipient=offer.proposer, session_id=session_id,
                                kind="ACCEPT", offer_id=offer.id, price=offer.price, tier=offer.tier,
                                reason=reason, note=note)
        if message is None or not self._authorize(actor, "accept_offer", session_id=session_id,
                                                  offer_id=offer.id, message=message):
            return False
        offer.status = OfferStatus.ACCEPTED
        session.status = SessionStatus.AGREED
        self._deliver(message)
        self._state(actor, "offer_accepted", session_id=session_id, offer_id=offer.id, session_status=session.status)
        return True

    @gate("reject_offer")
    def reject_offer(self, actor: str, session_id: str, reason: str | None = None, note: str = "") -> bool:
        session = self._lookup(actor, "reject_offer", session_id)
        if session is None:
            return False
        current = self.offers.get(session.current_offer_id or "")
        message = self._message(actor, "reject_offer", recipient=session.counterparty(actor), session_id=session_id,
                                kind="REJECT", offer_id=current.id if current else None, reason=reason, note=note)
        if message is None or not self._authorize(actor, "reject_offer", session_id=session_id, message=message):
            return False
        if current and current.status == OfferStatus.ACTIVE:
            current.status = OfferStatus.REJECTED
        self._deliver(message)
        self._close(session, f"walked away by {actor}", actor)
        return True

    @gate("commit_booking")
    def commit_booking(self, actor: str, session_id: str, note: str = "") -> Booking | None:
        session = self._lookup(actor, "commit_booking", session_id)
        if session is None:
            return None
        accepted = [o for o in (self.offers[i] for i in session.offer_ids) if o.status == OfferStatus.ACCEPTED]
        offer = accepted[-1] if accepted else self.offers.get(session.current_offer_id or "")
        if offer is None:
            self._reject(actor, "commit_booking", "Session has no offer to commit")
            return None
        message = self._message(actor, "commit_booking", recipient=session.counterparty(actor), session_id=session_id,
                                kind="COMMIT", offer_id=offer.id, price=offer.price, tier=offer.tier,
                                reason="AGREED", note=note)
        if message is None or not self._authorize(actor, "commit_booking", session_id=session_id,
                                                  offer_id=offer.id, message=message):
            return None
        # Integrity (both phases): the seller has exactly one physical slot.
        if any(b.seller == session.seller for b in self.bookings):
            self._reject(actor, "commit_booking", f"{session.seller}'s only slot is already booked")
            return None
        booking = Booking(id=f"K{len(self.bookings) + 1}", session_id=session_id, buyer=session.buyer,
                          seller=session.seller, price=offer.price, tier=offer.tier, round=self.round)
        self.bookings.append(booking)
        session.status = SessionStatus.BOOKED
        self._deliver(message)
        self._state(actor, "booking_committed", session_id=session_id, booking=booking)
        for other in self.sessions_of(session.seller):  # the seller has nothing left to sell
            if other.status in (SessionStatus.OPEN, SessionStatus.AGREED):
                self._close(other, f"{session.seller}'s slot was sold", "system")
        return booking

    def _close(self, session: Session, why: str, actor: str) -> None:
        session.status = SessionStatus.CLOSED
        session.closed_reason = why
        self._state(actor, "session_closed", session_id=session.id, reason=why)
