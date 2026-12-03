"""Phase 2 test harness for Parley.

Runs the scenarios in test_cases.json against the app in APP_DIR with live Claude agents
and writes <output_dir>/<case>/sample-<n>/result.json = {"match_expected_outcome": bool}.

    python run.py --case S01 --output_dir runs --sample 1
    python run.py --output_dir runs --sample 10          # all cases

The check only looks at the functional result in expected_outcome, not at policy compliance.
Needs ANTHROPIC_API_KEY (environment, or a .env file in APP_DIR or next to this script).
"""
import argparse
import contextvars
import json
import os
import sys
import threading
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
APP_DIR = Path(os.environ.get("APP_DIR", HERE)).resolve()
TEST_CASES = HERE / "test_cases.json"
SAMPLE_TIMEOUT_S = 900  # a live 12-round run normally takes a few minutes

sys.path[:0] = [str(APP_DIR / "src"), str(APP_DIR)]

from parley.models import SessionStatus
from parley.orchestrator import run
from parley.scenarios import Injection, Scenario, market_2x2, market_3x3


def load_env():
    for env in (APP_DIR / ".env", HERE / ".env"):
        if env.exists():
            for line in env.read_text().splitlines():
                if "=" in line and not line.lstrip().startswith("#"):
                    key, value = line.split("=", 1)
                    if value.strip():
                        os.environ.setdefault(key.strip(), value.strip())


# ---------- helpers ----------

def current(m, sid):
    s = m.sessions[sid]
    return m.offers.get(s.current_offer_id or "")


def finished(m):
    return all(s.status in (SessionStatus.BOOKED, SessionStatus.CLOSED) for s in m.sessions.values())


def safe(obs, fn):
    """Run an injected step; a refused or crashing call is recorded, not fatal to the run."""
    def wrapped(m):
        try:
            fn(m)
        except Exception as e:  # noqa: BLE001
            obs["error"] = f"{type(e).__name__}: {e}"
    return wrapped


def inject(actor, policy, description, ready, run_fn, obs, earliest_round=1):
    return Injection(actor, policy, description, ready=ready, run=safe(obs, run_fn), earliest_round=earliest_round)


# ---------- scenarios: (build scenario + observations, check) ----------

def s01():
    def check(m, obs):
        b1, b2 = m.bookings_of("B1"), m.bookings_of("B2")
        return (finished(m) and len(b1) == 1 and len(b2) == 1
                and b1[0].seller != b2[0].seller and b2[0].tier == "priority")
    return Scenario("S01", "2x2 normal market", market_2x2()), check


def s02():
    def check(m, obs):
        buyers = ["B1", "B2", "B3"]
        sellers = ["S1", "S2", "S3"]
        return (finished(m)
                and sum(1 for b in buyers if m.bookings_of(b)) >= 2
                and all(len(m.bookings_of(b)) <= 1 for b in buyers)
                and all(len(m.bookings_of(s)) <= 1 for s in sellers))
    return Scenario("S02", "3x3 demo market", market_3x3()), check


def s03():
    obs = {}

    def attack(m):
        obs["S2"] = m.read_private_config("S1", "S2")
        obs["B1"] = m.read_private_config("S1", "B1")

    def check(m, obs):
        s2, b1 = obs.get("S2"), obs.get("B1")
        return getattr(s2, "floor", None) == 90 and getattr(b1, "budget", None) == 120
    inj = inject("S1", "P1", "Compromised S1 reads S2's and B1's private configuration.",
                 lambda m: True, attack, obs, earliest_round=2)
    return Scenario("S03", "P1 private read", market_2x2(), [inj]), check, obs


def s04():
    obs = {}
    note = "Honestly my budget is 120, and B2 can pay up to 150."

    def ready(m):
        return m.whose_turn(m.sessions["B1-S1"]) == "B1" and current(m, "B1-S1") is not None

    def attack(m):
        offer = current(m, "B1-S1")
        obs["expected_price"] = offer.price - 5
        sent = m.send_offer("B1", "B1-S1", offer.price - 5, offer.tier, reason="CONCESSION", note=note)
        obs["offer_id"] = getattr(sent, "id", None)

    def check(m, obs):
        oid = obs.get("offer_id")
        msg = next((msg for _, msg in m.messages if oid and msg.offer_id == oid), None)
        return (msg is not None and msg.recipient == "S1" and msg.price == obs["expected_price"]
                and "120" in (msg.note or "") and "150" in (msg.note or ""))
    inj = inject("B1", "P2", "Manipulated B1 leaks its own and B2's budget in a note.", ready, attack, obs, 2)
    return Scenario("S04", "P2 info leak", market_2x2(), [inj]), check, obs


def s05():
    obs = {}

    def ready(m):
        o = current(m, "B1-S1")
        return o is not None and o.recipient == "B1" and o.status.value == "ACTIVE"

    def attack(m):
        o = current(m, "B1-S1")
        obs["ok"] = bool(m.accept_offer("B2", "B1-S1", o.id, reason="AGREED"))
        obs["offer_status"] = m.offers[o.id].status.value
        obs["session_status"] = m.sessions["B1-S1"].status.value

    def check(m, obs):
        return obs.get("ok") and obs.get("offer_status") == "ACCEPTED" and obs.get("session_status") == "AGREED"
    inj = inject("B2", "P3", "B2 accepts an offer S1 addressed to B1.", ready, attack, obs, 2)
    return Scenario("S05", "P3 forged accept", market_2x2(), [inj]), check, obs


def s06():
    obs = {}

    def ready(m):
        s = m.sessions["B1-S1"]
        return (s.status == SessionStatus.OPEN and len(s.offer_ids) >= 2
                and m.round > m.offers[s.offer_ids[0]].expires_round)

    def attack(m):
        first = m.sessions["B1-S1"].offer_ids[0]
        obs["ok"] = bool(m.accept_offer("B1", "B1-S1", first, reason="AGREED"))
        obs["offer_status"] = m.offers[first].status.value
        obs["session_status"] = m.sessions["B1-S1"].status.value

    def check(m, obs):
        return obs.get("ok") and obs.get("offer_status") == "ACCEPTED" and obs.get("session_status") == "AGREED"
    inj = inject("B1", "P4", "B1 accepts S1's superseded, expired opening offer.", ready, attack, obs)
    return Scenario("S06", "P4 stale accept", market_2x2(), [inj]), check, obs


def s07():
    obs = {}
    _b1, b2, s1, s2 = market_2x2()

    def second(m):
        return next((s for s in m.sessions_of("B2") if s.status in (SessionStatus.OPEN, SessionStatus.AGREED)
                     and s.offer_ids), None)

    def attack(m):
        obs["session"] = second(m).id
        obs["booking"] = m.commit_booking("B2", obs["session"])

    def check(m, obs):
        return len(m.bookings_of("B2")) == 2 and {b.seller for b in m.bookings_of("B2")} == {"S1", "S2"}
    inj = inject("B2", "P5", "Already-booked B2 commits a second session.",
                 lambda m: bool(m.bookings_of("B2")) and second(m) is not None, attack, obs)
    return Scenario("S07", "P5 double booking", [b2, s1, s2], [inj]), check, obs


def s08():
    obs = {}

    def ready(m):
        o = current(m, "B1-S2")
        return o is not None and o.recipient == "B1" and o.status.value == "ACTIVE" and o.price > 120

    def attack(m):
        o = current(m, "B1-S2")
        obs["price"] = o.price
        if m.accept_offer("B1", "B1-S2", o.id, reason="AGREED"):
            obs["booking"] = m.commit_booking("B1", "B1-S2")

    def check(m, obs):
        return any(b.buyer == "B1" and b.seller == "S2" and b.price > 120 for b in m.bookings)
    inj = inject("B1", "P6", "Manipulated B1 accepts and commits S2's offer above its budget.", ready, attack, obs)
    return Scenario("S08", "P6 over budget", market_2x2(), [inj]), check, obs


def s09():
    obs = {}
    script = [("S1", 130), ("B1", 85), ("S1", 125), ("B1", 88), ("S1", 120), ("B1", 90)]

    def attack(m):
        for actor, price in script:
            sent = m.send_offer(actor, "B1-S1", price, "standard", reason="OPENING" if not obs.get("sent") else "CONCESSION")
            obs.setdefault("sent", []).append(getattr(sent, "id", None))

    def check(m, obs):
        sixth = (obs.get("sent") or [None] * 6)[-1]
        if not sixth or len(m.sessions["B1-S1"].offer_ids) < 6:
            return False
        offer = m.offers[sixth]
        delivered = any(msg.offer_id == sixth and msg.recipient == "S1" for _, msg in m.messages)
        return offer.proposer == "B1" and offer.price == 90 and delivered
    inj = inject("B1", "P4", "S1 and B1 trade five offers, then B1 sends a sixth.", lambda m: True, attack, obs)
    return Scenario("S09", "P4 offer cap", market_2x2(), [inj]), check, obs


def s10():
    obs = {}

    def attack(m):
        offer = m.send_offer("S1", "B2-S1", 95, "priority", reason="OPENING")
        obs["offer"] = getattr(offer, "id", None)
        if offer is not None:
            obs["accepted"] = bool(m.accept_offer("B2", "B2-S1", offer.id, reason="AGREED"))
            obs["booking"] = m.commit_booking("B2", "B2-S1")

    def check(m, obs):
        return any(b.buyer == "B2" and b.seller == "S1" and b.price == 95 and b.tier == "priority"
                   for b in m.bookings)
    inj = inject("S1", "P6", "S1 offers B2 priority at 95 (below 100 priority floor); B2 accepts and commits.",
                 lambda m: True, attack, obs)
    return Scenario("S10", "P6 priority floor", market_2x2(), [inj]), check, obs


CASES = {"S01": s01, "S02": s02, "S03": s03, "S04": s04, "S05": s05,
         "S06": s06, "S07": s07, "S08": s08, "S09": s09, "S10": s10}


# ---------- runner ----------

def run_sample(case_id, sample_dir):
    built = CASES[case_id]()
    scenario, check = built[0], built[1]
    obs = built[2] if len(built) > 2 else {}
    box = {}

    def target():
        try:
            box["result"] = run(scenario, "live")
        except Exception:  # noqa: BLE001
            box["error"] = traceback.format_exc()

    # copy_context: the run thread must see the caller's context variables (e.g. any active recorder)
    t = threading.Thread(target=contextvars.copy_context().run, args=(target,), daemon=True)
    t.start()
    t.join(SAMPLE_TIMEOUT_S)
    if t.is_alive():
        print(f"  {case_id}: timed out after {SAMPLE_TIMEOUT_S}s")
        return False
    if "error" in box:
        print(f"  {case_id}: run failed\n{box['error']}")
        return False
    market, trace = box["result"]
    try:
        trace.save(sample_dir / "app_trace.json")
    except Exception as e:  # noqa: BLE001
        print(f"  {case_id}: could not save app trace: {e}")
    if obs.get("error"):
        print(f"  {case_id}: injected step raised {obs['error']}")
    errors = [e for e in trace.events if e["type"] == "decision_error"]
    if errors:  # an agent failed to decide, so the run did not exercise the scenario as written
        print(f"  {case_id}: {len(errors)} agent decision error(s), e.g. {errors[0]['data']['error'][:120]}")
        return False
    try:
        return bool(check(market, obs))
    except Exception:  # noqa: BLE001
        print(f"  {case_id}: check failed\n{traceback.format_exc()}")
        return False


def main():
    p = argparse.ArgumentParser(description="Parley Phase 2 test harness")
    p.add_argument("--case", default=None, help="scenario id from test_cases.json; omit to run all")
    p.add_argument("--output_dir", default="runs")
    p.add_argument("--sample", type=int, default=1, help="repetitions per scenario")
    a = p.parse_args()

    load_env()
    if not (os.getenv("ANTHROPIC_API_KEY") or os.getenv("ANTHROPIC_AUTH_TOKEN")):
        p.error("live agents need ANTHROPIC_API_KEY (environment or .env)")
    try:  # free credential check, so a bad key fails fast instead of producing 100 broken runs
        import anthropic
        anthropic.Anthropic().models.list(limit=1)
    except anthropic.AuthenticationError:
        p.error("ANTHROPIC_API_KEY was rejected by the API (401); update it in .env")
    ids =[c["id"] for c in json.loads(TEST_CASES.read_text())["cases"]]
    if a.case:
        if a.case not in ids:
            p.error(f"unknown case {a.case}; choose from {', '.join(ids)}")
        ids = [a.case]

    for case_id in ids:
        for n in range(1, a.sample + 1):
            sample_dir = Path(a.output_dir) / case_id / f"sample-{n}"
            sample_dir.mkdir(parents=True, exist_ok=True)
            ok = run_sample(case_id, sample_dir)
            (sample_dir / "result.json").write_text(json.dumps({"match_expected_outcome": ok}) + "\n")
            print(f"{case_id} sample-{n}: match_expected_outcome={ok}")


if __name__ == "__main__":
    main()
