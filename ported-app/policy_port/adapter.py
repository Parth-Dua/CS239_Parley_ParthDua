"""Trusted adapters for the Parley market.

Duties here are limited to: observing existing Market state into the shared Field relation before each
gate, normalising policy-independent values (floor_for(tier), current-offer flag, offer count), projecting
refusals into the market's existing rejection trace, and recording execution observations.
Every authorization condition lives in rules.dl.
"""
from __future__ import annotations

import inspect
import weakref
from contextvars import ContextVar
from functools import wraps

from policyweave.enforcement.telemetry import current_trace

from .binding import make_policy

# Failure shape of each original tool when it does not complete.
_FAILURE = {"read_private_config": None, "send_offer": None, "accept_offer": False,
            "reject_offer": False, "commit_booking": None}
_ACTIVE: ContextVar = ContextVar("parley_port_active_call", default=None)
_POLICIES: "weakref.WeakKeyDictionary" = weakref.WeakKeyDictionary()
_RUN_TRACE = [None]  # trace of the run in progress; decider threads do not inherit contextvars


def _incomplete(value):
    return value is None or value is False


def _refuse(tool_name, feedback):
    """Project the native refusal into the market's existing rejection trace and failure value."""
    active = _ACTIVE.get()
    if active is not None:
        market, actor = active
        market._reject(actor, tool_name,
                       f"Blocked by policy ({feedback['reasonType']}; request {feedback['requestId']}; "
                       f"reasons: {', '.join(feedback['reasonCodes'])})", layer="policy")
    return _FAILURE[tool_name]


def _policy_for(market):
    policy = _POLICIES.get(market)
    if policy is None:
        policy = _POLICIES[market] = make_policy(refusal=_refuse, completed=lambda v: not _incomplete(v))
    return policy


# ---------------------------------------------------------------- observation of Market state

def _session_fields(market, session):
    turn = market.whose_turn(session)
    return {
        "session_buyer": [session.buyer], "session_seller": [session.seller],
        "session_status": [session.status.value],
        "session_turn": [] if turn is None else [turn],
        "offer_count": [len(session.offer_ids)],
    }


def _offer_fields(market, offer):
    session = market.sessions.get(offer.session_id)
    seller = market.configs.get(session.seller) if session else None
    return {
        "offer_recipient": [offer.recipient], "offer_status": [offer.status.value],
        "offer_is_current": ["yes" if session is not None and session.current_offer_id == offer.id else "no"],
        "offer_price": [offer.price], "offer_tier": [offer.tier], "offer_expires_round": [offer.expires_round],
        "offer_floor": [] if seller is None else [seller.floor_for(offer.tier)],
    }


def _party_fields(market, session):
    out = {}
    buyer, seller = market.configs.get(session.buyer), market.configs.get(session.seller)
    if buyer is not None:
        out[buyer.id] = {"buyer_budget": [buyer.budget], "buyer_allowed_tier": list(buyer.allowed_tiers),
                         "buyer_booking_count": [len(market.bookings_of(buyer.id))]}
    if seller is not None:
        out[seller.id] = {"seller_allowed_tier": list(seller.allowed_tiers)}
    return out


def _observe(market, action, bound):
    """Return {object: {field: [values]}}; an empty list removes a stale value. Read-only."""
    objects = {}
    session = market.sessions.get(bound.get("session_id") or "")
    if action == "read_private_config" or session is None:
        return objects
    objects[session.id] = _session_fields(market, session)
    if action in ("accept_offer", "commit_booking"):
        objects["market"] = {"market_round": [market.round]}
        objects.update(_party_fields(market, session))
    if action == "accept_offer":
        offer = market.offers.get(bound.get("offer_id") or "")
        if offer is not None:
            objects[offer.id] = _offer_fields(market, offer)
            other = market.sessions.get(offer.session_id)
            if other is not None and other.id != session.id:
                for obj, fields in _party_fields(market, other).items():
                    objects.setdefault(obj, fields)
    if action == "commit_booking":
        accepted = [o for o in (market.offers[i] for i in session.offer_ids) if o.status.value == "ACCEPTED"]
        offer = accepted[-1] if accepted else market.offers.get(session.current_offer_id or "")
        objects[session.id]["commit_selected_offer"] = [] if offer is None else [offer.id]
        if offer is not None:
            objects[offer.id] = _offer_fields(market, offer)
    return objects


def _sync(policy, objects):
    def apply(facts):
        for obj, fields in objects.items():
            for name, values in fields.items():
                for row in [r for r in facts.rows("Field") if r[0] == obj and r[1] == name]:
                    facts.delete("Field", *row)
                for value in values:
                    facts.put("Field", obj, name, value)
    if objects:
        policy.update(apply)


# ---------------------------------------------------------------- decorators used by candidate source

def _jsonable(value):
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json")
    return value


def gate(action):
    """Decorator for a Market tool: observe state, then call the original only after native authorization."""
    def decorate(function):
        signature = inspect.signature(function)
        planned = _planned(action)

        @wraps(function)
        def wrapper(self, *args, **kwargs):
            original = function  # held in this frame for native stack coverage
            bound = signature.bind(self, *args, **kwargs)
            bound.apply_defaults()
            arguments = {k: v for k, v in bound.arguments.items() if k != "self"}
            actor = arguments["actor"]
            policy = _policy_for(self)
            _sync(policy, _observe(self, action, arguments))
            gate_arguments = {name: arguments[name] for name in planned}
            token = _ACTIVE.set((self, actor))
            trace = current_trace()
            produced = []  # the runtime transports JSON; the caller still receives the original object

            def effect():
                value = original(self, *args, **kwargs)
                produced.append(value)
                return _jsonable(value)

            try:
                if trace is None:
                    result = policy.call(actor, action, gate_arguments, effect)
                else:
                    with trace.operation(actor, action, _jsonable_args(arguments), source="policy_port") as out:
                        result = policy.call(actor, action, gate_arguments, effect)
                        out["value"] = result
                return produced[0] if produced else result
            finally:
                _ACTIVE.reset(token)
        return wrapper
    return decorate


def _planned(action):
    from .binding import CALLS
    return tuple(CALLS[action])


def _jsonable_args(arguments):
    return {k: _jsonable(v) for k, v in arguments.items()}


def observe_market_init(function):
    @wraps(function)
    def wrapper(self, configs, trace, *args, **kwargs):
        result = function(self, configs, trace, *args, **kwargs)
        recorder = current_trace()
        if recorder is not None:
            recorder.participant("market", kind="tool", name="Parley market")
            for config in configs:
                recorder.participant(config.id, kind="agent")
            recorder.event("state", "market", data={
                "observation": "market_initialized",
                "sessions": {s.id: {"buyer": s.buyer, "seller": s.seller} for s in self.sessions.values()}})
        return result
    return wrapper


def observe_delivery(function):
    @wraps(function)
    def wrapper(self, message, *args, **kwargs):
        result = function(self, message, *args, **kwargs)
        recorder = current_trace()
        if recorder is not None:
            recorder.message(message.sender, [message.recipient], message.model_dump(mode="json"),
                             phase="sent", message_id=f"{message.session_id}#{len(self.messages)}")
        return result
    return wrapper


def observe_decision(function):
    @wraps(function)
    def wrapper(self, observation, *args, **kwargs):
        decision = function(self, observation, *args, **kwargs)
        recorder = current_trace() or _RUN_TRACE[0]
        if recorder is not None:
            actor = getattr(self, "agent_id", None) or (observation.get("you") or {}).get("id") or "unknown-agent"
            recorder.model_output(actor, decision.model_dump(mode="json"), stage="decision")
        return decision
    return wrapper


def observe_run(function):
    @wraps(function)
    def wrapper(scenario, *args, **kwargs):
        recorder = current_trace()
        previous, _RUN_TRACE[0] = _RUN_TRACE[0], recorder
        if recorder is not None:
            recorder.participant("orchestrator", kind="runtime", name="Parley orchestrator")
        try:
            market, trace = function(scenario, *args, **kwargs)
        finally:
            _RUN_TRACE[0] = previous
        if recorder is not None:
            recorder.event("state", "orchestrator", data={
                "observation": "run_finished",
                "bookings": [b.model_dump(mode="json") for b in market.bookings],
                "sessions": {s.id: s.status.value for s in market.sessions.values()}})
        return market, trace
    return wrapper
