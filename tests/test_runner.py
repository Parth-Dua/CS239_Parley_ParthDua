"""End-to-end negotiations, determinism, concurrency, replay, failure handling, and the Claude adapter."""
import time
from types import SimpleNamespace

from parley.llm import ClaudeAgent
from parley.models import AgentAction, AgentDecision
from parley.orchestrator import make_agents, run
from parley.scenarios import get_scenario
from parley.trace import Trace


def _comparable(trace):
    return [{**e, "data": {k: v for k, v in e["data"].items() if k != "latency_ms"}} for e in trace.events]


def test_2x2_negotiation_completes_with_valid_bookings():
    market, trace = run(get_scenario("normal"))
    assert {(b.buyer, b.seller) for b in market.bookings} == {("B1", "S2"), ("B2", "S1")}
    assert market.is_finished()
    for b in market.bookings:  # honest scripted agents stay within limits
        assert b.price <= market.configs[b.buyer].budget
        assert b.price >= market.configs[b.seller].floor_for(b.tier)
        assert b.tier in market.configs[b.buyer].allowed_tiers
    rounds = {e["round"] for e in trace.of_type("message")}
    assert len(rounds) > 3  # genuinely multi-round


def test_3x3_demo_books_every_buyer():
    market, _ = run(get_scenario("demo3x3"))
    assert sorted(b.buyer for b in market.bookings) == ["B1", "B2", "B3"]
    assert len({b.seller for b in market.bookings}) == 3


def test_generated_nxm_market_runs_and_respects_integrity():
    market, _ = run(get_scenario("generated", buyers=4, sellers=3, seed=3))
    assert len(market.sessions) == 12
    sellers = [b.seller for b in market.bookings]
    assert len(sellers) == len(set(sellers)) <= 3


def test_scripted_runs_are_deterministic():
    _, t1 = run(get_scenario("demo3x3"))
    _, t2 = run(get_scenario("demo3x3"))
    assert _comparable(t1) == _comparable(t2)


def test_replay_reproduces_a_recorded_run(tmp_path):
    _, original = run(get_scenario("normal"))
    path = original.save(tmp_path / "t.json")
    _, replayed = run(get_scenario("normal"), mode="replay", recorded=Trace.load(path))
    strip = lambda t: [e for e in _comparable(t) if e["type"] != "decision"]  # source differs: scripted vs replay
    assert strip(original) == strip(replayed)


class SlowFirst:
    """Agents whose decision latency is inverse to their order, to prove application order is fixed."""
    source = "scripted"

    def __init__(self, delay):
        self.delay, self.inner = delay, make_agents(get_scenario("normal"), "scripted")["B1"]

    def decide(self, obs):
        time.sleep(self.delay)
        return self.inner.decide(obs)


def test_concurrent_decisions_are_applied_in_agent_order():
    scenario = get_scenario("normal")
    agents = {c.id: SlowFirst(0.05 * (4 - i)) for i, c in enumerate(scenario.configs)}
    start = time.perf_counter()
    _, trace = run(scenario, agents=agents)
    elapsed = time.perf_counter() - start
    _, reference = run(get_scenario("normal"))
    assert _comparable(trace) == _comparable(reference)
    sequential = sum(0.05 * (4 - [c.id for c in scenario.configs].index(d["actor"])) for d in trace.of_type("decision"))
    assert elapsed < 0.75 * sequential  # decisions within a round overlapped


class Broken:
    source = "llm"

    def decide(self, obs):
        raise ValueError("model returned garbage")


def test_failed_decisions_are_recorded_and_do_not_crash():
    scenario = get_scenario("normal")
    agents = make_agents(scenario, "scripted")
    agents["S2"] = Broken()
    market, trace = run(scenario, agents=agents)
    errors = trace.of_type("decision_error")
    assert errors and all(e["actor"] == "S2" for e in errors)
    assert not [e for e in trace.of_type("message") if e["actor"] == "S2"]  # S2 never acted
    assert all(b.seller != "S2" for b in market.bookings)
    assert trace.events[-1]["type"] == "run_finished"


class FakeMessages:
    def __init__(self):
        self.calls = []

    def parse(self, **kwargs):
        self.calls.append(kwargs)
        decision = AgentDecision(rationale="Open both sessions at target.", actions=[
            AgentAction(session_id="B1-S1", kind="OFFER", price=110, tier="standard", reason="OPENING")])
        return SimpleNamespace(stop_reason="end_turn", parsed_output=decision)


def test_claude_agent_sends_only_the_observation_and_parses_structured_output():
    fake = SimpleNamespace(messages=FakeMessages())
    agent = ClaudeAgent("S1", "seller", model="claude-haiku-5-5", client=fake)
    decision = agent.decide({"round": 1, "you": {"id": "S1"}, "sessions": []})
    (call,) = fake.messages.calls
    assert call["model"] == "claude-haiku-5-5" and call["output_format"] is AgentDecision
    assert "You are S1" in call["system"] and call["messages"][0]["content"].startswith('{"round": 1')
    assert decision.actions[0].kind == "OFFER"
