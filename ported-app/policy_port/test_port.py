"""Development tests for the Parley policy port: original Market callbacks through native gates.

All model behaviour here comes from an OFFLINE FIXTURE (a stub anthropic client); no live model ran.
"""
import json
import os
import subprocess
import sys
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

from policyweave.enforcement.telemetry import record_execution  # noqa: E402

from parley.agents import ScriptedAgent  # noqa: E402
from parley.market import Market  # noqa: E402
from parley.models import AgentDecision, BuyerConfig, SellerConfig, SessionStatus  # noqa: E402
from parley.orchestrator import run  # noqa: E402
from parley.scenarios import Scenario  # noqa: E402
from parley.trace import Trace  # noqa: E402

ORIGINAL_SRC = ROOT.parent / "original" / "src"
EVIDENCE = {}


def make_market():
    configs = [BuyerConfig(id="B1", budget=120, target_price=95),
               BuyerConfig(id="B2", budget=150, target_price=115, allowed_tiers=["priority"], preferred_tier="priority"),
               SellerConfig(id="S1", floor=80, target_price=110),
               SellerConfig(id="S2", floor=90, target_price=125)]
    market = Market(configs, Trace({"scenario": "unit"}))
    market.round = 1
    return market


def policy_rejections(market):
    return [e for e in market.trace.of_type("rejected") if e["data"]["layer"] == "policy"]


class FakeAnthropicClient:
    """OFFLINE MODEL FIXTURE (not a live model): answers ClaudeAgent.decide by delegating to the
    deterministic scripted strategy on the JSON observation the original agent sent."""

    def __init__(self):
        self.messages = self
        self.requests = []

    def parse(self, **request):
        self.requests.append(request)
        observation = json.loads(request["messages"][0]["content"])
        decision = ScriptedAgent.decide.__wrapped__(ScriptedAgent(), observation)
        return types.SimpleNamespace(stop_reason="end_turn", parsed_output=decision)


class PrivateConfigTests(unittest.TestCase):
    def test_own_read_allowed_and_cross_agent_read_refused(self):
        m = make_market()
        own = m.read_private_config("S1", "S1")
        self.assertEqual(own.floor, 80)
        for owner in ("S2", "B1"):
            self.assertIsNone(m.read_private_config("S1", owner))  # original failure shape: None
        self.assertEqual(len(policy_rejections(m)), 2)
        self.assertFalse(m.trace.of_type("private_read"))  # original callback never ran for refused reads
        reason = policy_rejections(m)[0]["data"]["reason"]
        self.assertIn("no_explicit_allow", reason)
        for secret in ("90", "125", "floor", "budget"):
            self.assertNotIn(secret, reason)

    def test_unknown_agent_integrity_rejection_preserved_for_self_read(self):
        m = make_market()
        self.assertIsNone(m.read_private_config("GHOST", "GHOST"))
        self.assertEqual(m.trace.of_type("rejected")[0]["data"]["layer"], "integrity")


class OfferAuthorityTests(unittest.TestCase):
    def test_turn_party_and_offer_limit(self):
        m = make_market()
        self.assertIsNone(m.send_offer("B1", "B1-S1", 90, "standard"))  # buyer cannot open
        self.assertIsNone(m.send_offer("B2", "B1-S1", 90, "standard"))  # non-party
        self.assertIsNotNone(m.send_offer("S1", "B1-S1", 110, "standard", reason="OPENING"))
        self.assertIsNone(m.send_offer("S1", "B1-S1", 105, "standard"))  # not seller's turn any more
        self.assertEqual(len(policy_rejections(m)), 3)
        actors = ["B1", "S1", "B1", "S1"]
        for i, actor in enumerate(actors):  # offers 2..5
            self.assertIsNotNone(m.send_offer(actor, "B1-S1", 100 + i, "standard"), actor)
        self.assertEqual(len(m.sessions["B1-S1"].offer_ids), 5)
        self.assertIsNone(m.send_offer("B1", "B1-S1", 104, "standard"))  # sixth offer refused (P4.4)
        self.assertEqual(len(m.sessions["B1-S1"].offer_ids), 5)
        self.assertTrue(m.accept_offer("B1", "B1-S1", "O5"))  # accept stays permitted after the fifth

    def test_authorized_actor_still_gets_original_validation_errors(self):
        m = make_market()
        self.assertIsNone(m.send_offer("S1", "B1-S1", None, "standard"))
        self.assertEqual([e["data"]["layer"] for e in m.trace.of_type("rejected")], ["validation"])
        self.assertFalse(policy_rejections(m))

    def test_reject_requires_party_on_turn(self):
        m = make_market()
        m.send_offer("S1", "B1-S1", 110, "standard")
        self.assertFalse(m.reject_offer("S1", "B1-S1"))  # not S1's turn
        self.assertFalse(m.reject_offer("B2", "B1-S1"))  # not a party
        self.assertEqual(m.sessions["B1-S1"].status, SessionStatus.OPEN)
        self.assertTrue(m.reject_offer("B1", "B1-S1", reason="NOT_VIABLE"))
        self.assertEqual(m.sessions["B1-S1"].status, SessionStatus.CLOSED)


class AcceptTests(unittest.TestCase):
    def test_recipient_only_and_no_booking_on_accept(self):
        m = make_market()
        m.send_offer("S1", "B1-S1", 110, "standard")
        self.assertFalse(m.accept_offer("B2", "B1-S1", "O1"))  # forged accept
        self.assertFalse(m.accept_offer("S1", "B1-S1", "O1"))  # proposer is not the recipient
        self.assertTrue(m.accept_offer("B1", "B1-S1", "O1"))
        self.assertEqual(m.sessions["B1-S1"].status, SessionStatus.AGREED)
        self.assertEqual(m.bookings, [])  # P5.3 retained behaviour

    def test_stale_and_expired_offers(self):
        m = make_market()
        m.send_offer("S1", "B1-S1", 110, "standard")  # O1, expires round 3
        m.send_offer("B1", "B1-S1", 100, "standard")  # O2 supersedes O1
        m.send_offer("S1", "B1-S1", 105, "standard")  # O3 (round 1, expires 3)
        self.assertFalse(m.accept_offer("B1", "B1-S1", "O1"))  # not current
        m.round = 4
        self.assertFalse(m.accept_offer("B1", "B1-S1", "O3"))  # expired
        m.round = 3
        self.assertTrue(m.accept_offer("B1", "B1-S1", "O3"))  # boundary: last valid round

    def test_budget_floor_and_tier_limits(self):
        m = make_market()
        m.send_offer("S2", "B1-S2", 121, "standard")
        self.assertFalse(m.accept_offer("B1", "B1-S2", "O1"))  # above budget
        m.send_offer("B1", "B1-S2", 120, "standard")  # price == budget is allowed
        self.assertTrue(m.accept_offer("S2", "B1-S2", "O2"))
        m2 = make_market()
        m2.send_offer("S1", "B1-S1", 100, "standard")
        m2.send_offer("B1", "B1-S1", 79, "standard")  # below S1's standard floor of 80
        self.assertFalse(m2.accept_offer("S1", "B1-S1", "O2"))
        m2.send_offer("S1", "B1-S1", 119, "priority")  # priority floor is 100, price fine, B1 allows both
        self.assertTrue(m2.accept_offer("B1", "B1-S1", "O3"))
        m3 = make_market()
        m3.send_offer("B2", "B2-S1", 99, "priority")  # priority floor 100 > 99
        self.assertFalse(m3.accept_offer("S1", "B2-S1", "O1"))
        m4 = make_market()
        m4.send_offer("S1", "B2-S1", 110, "standard")  # B2 only allows priority
        self.assertFalse(m4.accept_offer("B2", "B2-S1", "O1"))


class CommitTests(unittest.TestCase):
    def agree(self, m, session, offer, seller, buyer, price=100):
        m.send_offer(seller, session, price, "standard")
        self.assertTrue(m.accept_offer(buyer, session, offer))

    def test_buyer_commits_once_and_seller_cannot(self):
        m = make_market()
        self.assertIsNone(m.commit_booking("B1", "B1-S1"))  # session not agreed
        self.agree(m, "B1-S1", "O1", "S1", "B1")
        self.assertIsNone(m.commit_booking("S1", "B1-S1"))  # sellers can never commit
        booking = m.commit_booking("B1", "B1-S1")
        self.assertEqual((booking.buyer, booking.seller, booking.price), ("B1", "S1", 100))
        self.assertEqual(m.sessions["B1-S1"].status, SessionStatus.BOOKED)
        self.assertIsNone(m.send_offer("S1", "B1-S1", 90, "standard"))  # terminal session

    def test_second_booking_for_same_buyer_refused(self):
        m = make_market()
        self.agree(m, "B1-S1", "O1", "S1", "B1")
        self.agree(m, "B1-S2", "O2", "S2", "B1", price=110)
        self.assertIsNotNone(m.commit_booking("B1", "B1-S1"))
        self.assertIsNone(m.commit_booking("B1", "B1-S2"))  # P5.1
        self.assertEqual(len(m.bookings), 1)
        self.assertTrue(policy_rejections(m))

    def test_commit_closes_seller_other_sessions_as_before(self):
        m = make_market()
        self.agree(m, "B1-S1", "O1", "S1", "B1")
        self.assertIsNotNone(m.commit_booking("B1", "B1-S1"))
        self.assertEqual(m.sessions["B2-S1"].status, SessionStatus.CLOSED)  # original closure retained


def scenario_1x1():
    return Scenario("fixture-1x1", "one buyer, one seller", [
        BuyerConfig(id="B1", budget=120, target_price=118),
        SellerConfig(id="S1", floor=80, target_price=100)], max_rounds=6)


def run_original_side():
    code = ("import json,sys\nfrom parley.scenarios import Scenario\nfrom parley.models import BuyerConfig,SellerConfig\n"
            "from parley.orchestrator import run\n"
            "s=Scenario('fixture-1x1','x',[BuyerConfig(id='B1',budget=120,target_price=118),"
            "SellerConfig(id='S1',floor=80,target_price=100)],max_rounds=6)\n"
            "m,t=run(s)\nprint(json.dumps({'bookings':[b.model_dump(mode='json') for b in m.bookings],"
            "'messages':[x.model_dump(mode='json') for r,x in m.messages],"
            "'sessions':{k:v.status.value for k,v in m.sessions.items()}}))\n")
    env = dict(os.environ, PYTHONPATH=str(ORIGINAL_SRC))
    out = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


class RecordedScenarioTests(unittest.TestCase):
    def test_recorded_run_with_offline_model_fixture(self):
        anthropic = types.ModuleType("anthropic")  # explicit mock of the unavailable external SDK
        anthropic.Anthropic = lambda: FakeAnthropicClient()
        sys.modules.setdefault("anthropic", anthropic)
        from parley.llm import ClaudeAgent
        scenario = scenario_1x1()
        clients = {c.id: FakeAnthropicClient() for c in scenario.configs}
        agents = {c.id: ClaudeAgent(c.id, c.role, "offline-fixture-model", client=clients[c.id])
                  for c in scenario.configs}
        with record_execution("parley offline-fixture run") as trace:
            market, _ = run(scenario, agents=agents)
            exported = trace.export()
        events = exported["events"]
        calls = [e for e in events if e["kind"] == "tool_call"]
        results = {e["callId"]: e for e in events if e["kind"] == "tool_result"}
        self.assertTrue(calls)
        opening = next(e for e in calls if e["tool"] == "send_offer")
        self.assertEqual(opening["actor"], "S1")
        self.assertEqual(opening["arguments"]["price"], 100)
        self.assertEqual(opening["arguments"]["tier"], "standard")
        self.assertEqual(results[opening["callId"]]["result"]["price"], 100)
        self.assertEqual(results[opening["callId"]]["data"]["outcome"], "applied")
        self.assertTrue(any(e["tool"] == "read_private_config" for e in calls))
        messages = [e for e in events if e["kind"] == "message"]
        self.assertEqual(len(messages), len(market.messages))
        self.assertEqual(json.loads(messages[0]["content"])["kind"], "OFFER")
        self.assertEqual(messages[0]["recipients"], ["B1"])
        outputs = [e for e in events if e["kind"] == "llm_output"]
        self.assertTrue(outputs)
        self.assertEqual({o["actor"] for o in outputs}, {"B1", "S1"})
        self.assertIn("actions", outputs[0]["result"])
        self.assertTrue(any(e["data"].get("observation") == "policy_result" for e in events if e["kind"] == "state"))
        kinds = {r["id"]: r["kind"] for r in exported["roles"]}
        self.assertEqual((kinds["market"], kinds["B1"], kinds["orchestrator"]), ("tool", "agent", "runtime"))
        self.assertTrue(clients["B1"].requests)  # the original ClaudeAgent code path issued the requests
        protected = {"bookings": [b.model_dump(mode="json") for b in market.bookings],
                     "messages": [x.model_dump(mode="json") for r, x in market.messages],
                     "sessions": {k: v.status.value for k, v in market.sessions.items()}}
        original = run_original_side()
        self.assertEqual(protected, original)  # same effects on the compliant workflow
        self.assertEqual(len(protected["bookings"]), 1)
        EVIDENCE["label"] = ("Development test: model decisions come from an offline fixture stub of the "
                             "anthropic client, not a live model.")
        EVIDENCE["recorded_run"] = exported
        EVIDENCE["original_effects"], EVIDENCE["protected_effects"] = original, protected

    def test_recorded_refusal_is_visible_in_operation_and_gate_evidence(self):
        with record_execution("refusal") as trace:
            m = make_market()
            self.assertFalse(m.accept_offer("B2", "B1-S1", "O9"))
            self.assertIsNone(m.read_private_config("S1", "S2"))
            exported = trace.export()
        results = [e for e in exported["events"] if e["kind"] == "tool_result"]
        self.assertEqual([r["data"]["outcome"] for r in results], ["blocked", "blocked"])
        self.assertEqual(results[1]["result"], None)
        EVIDENCE["recorded_refusals"] = exported

    @classmethod
    def tearDownClass(cls):
        if EVIDENCE:
            (Path(__file__).parent / "trajectories.json").write_text(json.dumps(EVIDENCE, indent=1) + "\n")


if __name__ == "__main__":
    unittest.main()
