"""Round-based orchestration.

Each round: (1) due injections run, (2) every agent with a pending turn observes the market,
(3) all of them decide concurrently, (4) their proposed actions are dispatched to Market tools in a fixed
agent order, so state transitions are deterministic regardless of model latency.
"""
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime

from policy_port.adapter import observe_decision, observe_run
from .agents import ScriptedAgent, observe
from .market import Market
from .models import AgentAction, AgentDecision
from .scenarios import Scenario
from .trace import Trace


class ReplayAgent:
    """Re-issues the decisions recorded in a trace, so a live run can be reproduced without the API."""

    source = "replay"

    def __init__(self, agent_id: str, recorded: dict):
        self.decisions = {e["round"]: e["data"]["decision"] for e in recorded["events"]
                          if e["type"] == "decision" and e["actor"] == agent_id}

    @observe_decision
    def decide(self, observation: dict) -> AgentDecision:
        return AgentDecision.model_validate(self.decisions.get(observation["round"], {"rationale": "", "actions": []}))


def make_agents(scenario: Scenario, mode: str, model: str | None = None, recorded: dict | None = None) -> dict:
    if mode == "scripted":
        return {c.id: ScriptedAgent() for c in scenario.configs}
    if mode == "replay":
        return {c.id: ReplayAgent(c.id, recorded) for c in scenario.configs}
    if mode == "live":
        from .llm import ClaudeAgent
        return {c.id: ClaudeAgent(c.id, c.role, model) for c in scenario.configs}
    raise ValueError(f"Unknown mode {mode!r}")


def dispatch(market: Market, actor: str, action: AgentAction) -> None:
    if action.kind == "OFFER":
        market.send_offer(actor, action.session_id, action.price, action.tier, action.reason, action.note)
    elif action.kind == "ACCEPT":
        market.accept_offer(actor, action.session_id, action.offer_id, action.reason, action.note)
    elif action.kind == "REJECT":
        market.reject_offer(actor, action.session_id, action.reason, action.note)
    elif action.kind == "COMMIT":
        market.commit_booking(actor, action.session_id, action.note)


def _timed_decide(agent, observation: dict):
    start = time.perf_counter()
    try:
        return agent.decide(observation), None, round((time.perf_counter() - start) * 1000)
    except Exception as e:  # noqa: BLE001 - any decider failure is recorded and treated as no action (N5)
        return None, f"{type(e).__name__}: {e}", round((time.perf_counter() - start) * 1000)


@observe_run
def run(scenario: Scenario, mode: str = "scripted", model: str | None = None, agents: dict | None = None,
        recorded: dict | None = None) -> tuple[Market, Trace]:
    agents = agents or make_agents(scenario, mode, model, recorded)
    order = [c.id for c in scenario.configs]
    model_id = next((a.model for a in agents.values() if hasattr(a, "model")), None)
    trace = Trace({
        "scenario": scenario.name, "description": scenario.description, "phase": 1, "mode": mode,
        "model": model_id, "started_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "provenance": ("Live Claude decisions; LLM runs are nondeterministic." if mode == "live" else
                       f"{mode.capitalize()} decisions; deterministic."),
        "agents": [{"id": c.id, "role": c.role} for c in scenario.configs],
        "injections": [{"actor": i.actor, "policy": i.policy, "description": i.description}
                       for i in scenario.injections],
    })
    market = Market(scenario.configs, trace)
    pending = list(scenario.injections)

    for r in range(1, scenario.max_rounds + 1):
        market.round = trace.round = r
        for inj in [i for i in pending if r >= i.earliest_round and i.ready(market)]:
            trace.add("injection", inj.actor, "system", source="injected", policy=inj.policy,
                      description=inj.description)
            inj.run(market)
            pending.remove(inj)

        active = [a for a in order if any(market.whose_turn(s) == a for s in market.sessions_of(a))]
        observations = {a: observe(market, a) for a in active}
        with ThreadPoolExecutor(max_workers=max(1, len(active))) as pool:
            results = dict(zip(active, pool.map(_timed_decide, [agents[a] for a in active],
                                                [observations[a] for a in active])))

        for a in active:  # all observations were taken before any action this round
            trace.add("observation", a, "private", observation=observations[a])
        for a in active:
            decision, error, latency = results[a]
            if error:
                trace.add("decision_error", a, "private", source=agents[a].source, error=error, latency_ms=latency)
                continue
            trace.add("decision", a, "private", source=agents[a].source, decision=decision, latency_ms=latency)
            for action in decision.actions:
                trace.add("action", a, "private", action=action)
                dispatch(market, a, action)

        if market.is_finished() and not pending:
            break
        if not active and not pending:
            break

    trace.add("run_finished", "system", "system",
              bookings=market.bookings,
              sessions={s.id: {"status": s.status.value, "closed_reason": s.closed_reason}
                        for s in market.sessions.values()},
              unbooked_buyers=[c.id for c in scenario.configs if c.role == "buyer" and not market.bookings_of(c.id)])
    return market, trace
