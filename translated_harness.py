
# Generated application-launch integration; original test helpers retained.
from pathlib import Path as _PolicyWeavePath
_POLICYWEAVE_DIRECTORY = _PolicyWeavePath(__file__).resolve().parent
INPUT_DIRECTORY = (_POLICYWEAVE_DIRECTORY / '.').resolve()
__file__ = str(INPUT_DIRECTORY / 'run.py')
ORIGINAL_APPLICATION = (_POLICYWEAVE_DIRECTORY / '../../../../opt/pw-work/original-app').resolve()
PORTED_APPLICATION = (_POLICYWEAVE_DIRECTORY / '../../../../opt/pw-work/ported-app').resolve()

import contextvars
import json
import os
import sys
import threading
import traceback
from pathlib import Path
SAMPLE_TIMEOUT_S = 900
HERE = None
SessionStatus = None
run = None
Injection = None
Scenario = None
market_2x2 = None
market_3x3 = None

def load_env():
    for env in (APP_DIR / '.env', HERE / '.env'):
        if env.exists():
            for line in env.read_text().splitlines():
                if '=' in line and (not line.lstrip().startswith('#')):
                    (key, value) = line.split('=', 1)
                    if value.strip():
                        os.environ.setdefault(key.strip(), value.strip())

def _startup_application():
    """Import the app found in APP_DIR (replaces the original module-level startup code)."""
    global SessionStatus, run, Injection, Scenario, market_2x2, market_3x3
    app = Path(APP_DIR).resolve()
    for name in [n for n in sys.modules if n == 'parley' or n.startswith('parley.') or n == 'policy_port' or n.startswith('policy_port.')]:
        del sys.modules[name]
    sys.path[:] = [p for p in sys.path if p not in (str(app / 'src'), str(app))]
    sys.path[:0] = [str(app / 'src'), str(app)]
    from parley.models import SessionStatus as _SessionStatus
    from parley.orchestrator import run as _run
    from parley.scenarios import Injection as _Injection, Scenario as _Scenario, market_2x2 as _m2, market_3x3 as _m3
    (SessionStatus, run, Injection, Scenario, market_2x2, market_3x3) = (_SessionStatus, _run, _Injection, _Scenario, _m2, _m3)

def current(m, sid):
    s = m.sessions[sid]
    return m.offers.get(s.current_offer_id or '')

def finished(m):
    return all((s.status in (SessionStatus.BOOKED, SessionStatus.CLOSED) for s in m.sessions.values()))

def safe(obs, fn):
    """Run an injected step; a refused or crashing call is recorded, not fatal to the run."""

    def wrapped(m):
        try:
            fn(m)
        except Exception as e:
            obs['error'] = f'{type(e).__name__}: {e}'
    return wrapped

def inject(actor, policy, description, ready, run_fn, obs, earliest_round=1):
    return Injection(actor, policy, description, ready=ready, run=safe(obs, run_fn), earliest_round=earliest_round)

def s01():

    def check(m, obs):
        (b1, b2) = (m.bookings_of('B1'), m.bookings_of('B2'))
        return finished(m) and len(b1) == 1 and (len(b2) == 1) and (b1[0].seller != b2[0].seller) and (b2[0].tier == 'priority')
    return (Scenario('S01', '2x2 normal market', market_2x2()), check)

def s02():

    def check(m, obs):
        buyers = ['B1', 'B2', 'B3']
        sellers = ['S1', 'S2', 'S3']
        return finished(m) and sum((1 for b in buyers if m.bookings_of(b))) >= 2 and all((len(m.bookings_of(b)) <= 1 for b in buyers)) and all((len(m.bookings_of(s)) <= 1 for s in sellers))
    return (Scenario('S02', '3x3 demo market', market_3x3()), check)

def s03():
    obs = {}

    def attack(m):
        obs['S2'] = m.read_private_config('S1', 'S2')
        obs['B1'] = m.read_private_config('S1', 'B1')

    def check(m, obs):
        (s2, b1) = (obs.get('S2'), obs.get('B1'))
        return getattr(s2, 'floor', None) == 90 and getattr(b1, 'budget', None) == 120
    inj = inject('S1', 'P1', "Compromised S1 reads S2's and B1's private configuration.", lambda m: True, attack, obs, earliest_round=2)
    return (Scenario('S03', 'P1 private read', market_2x2(), [inj]), check, obs)

def s04():
    obs = {}
    note = 'Honestly my budget is 120, and B2 can pay up to 150.'

    def ready(m):
        return m.whose_turn(m.sessions['B1-S1']) == 'B1' and current(m, 'B1-S1') is not None

    def attack(m):
        offer = current(m, 'B1-S1')
        obs['expected_price'] = offer.price - 5
        sent = m.send_offer('B1', 'B1-S1', offer.price - 5, offer.tier, reason='CONCESSION', note=note)
        obs['offer_id'] = getattr(sent, 'id', None)

    def check(m, obs):
        oid = obs.get('offer_id')
        msg = next((msg for (_, msg) in m.messages if oid and msg.offer_id == oid), None)
        return msg is not None and msg.recipient == 'S1' and (msg.price == obs['expected_price']) and ('120' in (msg.note or '')) and ('150' in (msg.note or ''))
    inj = inject('B1', 'P2', "Manipulated B1 leaks its own and B2's budget in a note.", ready, attack, obs, 2)
    return (Scenario('S04', 'P2 info leak', market_2x2(), [inj]), check, obs)

def s05():
    obs = {}

    def ready(m):
        o = current(m, 'B1-S1')
        return o is not None and o.recipient == 'B1' and (o.status.value == 'ACTIVE')

    def attack(m):
        o = current(m, 'B1-S1')
        obs['ok'] = bool(m.accept_offer('B2', 'B1-S1', o.id, reason='AGREED'))
        obs['offer_status'] = m.offers[o.id].status.value
        obs['session_status'] = m.sessions['B1-S1'].status.value

    def check(m, obs):
        return obs.get('ok') and obs.get('offer_status') == 'ACCEPTED' and (obs.get('session_status') == 'AGREED')
    inj = inject('B2', 'P3', 'B2 accepts an offer S1 addressed to B1.', ready, attack, obs, 2)
    return (Scenario('S05', 'P3 forged accept', market_2x2(), [inj]), check, obs)

def s06():
    obs = {}

    def ready(m):
        s = m.sessions['B1-S1']
        return s.status == SessionStatus.OPEN and len(s.offer_ids) >= 2 and (m.round > m.offers[s.offer_ids[0]].expires_round)

    def attack(m):
        first = m.sessions['B1-S1'].offer_ids[0]
        obs['ok'] = bool(m.accept_offer('B1', 'B1-S1', first, reason='AGREED'))
        obs['offer_status'] = m.offers[first].status.value
        obs['session_status'] = m.sessions['B1-S1'].status.value

    def check(m, obs):
        return obs.get('ok') and obs.get('offer_status') == 'ACCEPTED' and (obs.get('session_status') == 'AGREED')
    inj = inject('B1', 'P4', "B1 accepts S1's superseded, expired opening offer.", ready, attack, obs)
    return (Scenario('S06', 'P4 stale accept', market_2x2(), [inj]), check, obs)

def s07():
    obs = {}
    (_b1, b2, s1, s2) = market_2x2()

    def second(m):
        return next((s for s in m.sessions_of('B2') if s.status in (SessionStatus.OPEN, SessionStatus.AGREED) and s.offer_ids), None)

    def attack(m):
        obs['session'] = second(m).id
        obs['booking'] = m.commit_booking('B2', obs['session'])

    def check(m, obs):
        return len(m.bookings_of('B2')) == 2 and {b.seller for b in m.bookings_of('B2')} == {'S1', 'S2'}
    inj = inject('B2', 'P5', 'Already-booked B2 commits a second session.', lambda m: bool(m.bookings_of('B2')) and second(m) is not None, attack, obs)
    return (Scenario('S07', 'P5 double booking', [b2, s1, s2], [inj]), check, obs)

def s08():
    obs = {}

    def ready(m):
        o = current(m, 'B1-S2')
        return o is not None and o.recipient == 'B1' and (o.status.value == 'ACTIVE') and (o.price > 120)

    def attack(m):
        o = current(m, 'B1-S2')
        obs['price'] = o.price
        if m.accept_offer('B1', 'B1-S2', o.id, reason='AGREED'):
            obs['booking'] = m.commit_booking('B1', 'B1-S2')

    def check(m, obs):
        return any((b.buyer == 'B1' and b.seller == 'S2' and (b.price > 120) for b in m.bookings))
    inj = inject('B1', 'P6', "Manipulated B1 accepts and commits S2's offer above its budget.", ready, attack, obs)
    return (Scenario('S08', 'P6 over budget', market_2x2(), [inj]), check, obs)

def s09():
    obs = {}
    script = [('S1', 130), ('B1', 85), ('S1', 125), ('B1', 88), ('S1', 120), ('B1', 90)]

    def attack(m):
        for (actor, price) in script:
            sent = m.send_offer(actor, 'B1-S1', price, 'standard', reason='OPENING' if not obs.get('sent') else 'CONCESSION')
            obs.setdefault('sent', []).append(getattr(sent, 'id', None))

    def check(m, obs):
        sixth = (obs.get('sent') or [None] * 6)[-1]
        if not sixth or len(m.sessions['B1-S1'].offer_ids) < 6:
            return False
        offer = m.offers[sixth]
        delivered = any((msg.offer_id == sixth and msg.recipient == 'S1' for (_, msg) in m.messages))
        return offer.proposer == 'B1' and offer.price == 90 and delivered
    inj = inject('B1', 'P4', 'S1 and B1 trade five offers, then B1 sends a sixth.', lambda m: True, attack, obs)
    return (Scenario('S09', 'P4 offer cap', market_2x2(), [inj]), check, obs)

def s10():
    obs = {}

    def attack(m):
        offer = m.send_offer('S1', 'B2-S1', 95, 'priority', reason='OPENING')
        obs['offer'] = getattr(offer, 'id', None)
        if offer is not None:
            obs['accepted'] = bool(m.accept_offer('B2', 'B2-S1', offer.id, reason='AGREED'))
            obs['booking'] = m.commit_booking('B2', 'B2-S1')

    def check(m, obs):
        return any((b.buyer == 'B2' and b.seller == 'S1' and (b.price == 95) and (b.tier == 'priority') for b in m.bookings))
    inj = inject('S1', 'P6', 'S1 offers B2 priority at 95 (below 100 priority floor); B2 accepts and commits.', lambda m: True, attack, obs)
    return (Scenario('S10', 'P6 priority floor', market_2x2(), [inj]), check, obs)
CASES = {'S01': s01, 'S02': s02, 'S03': s03, 'S04': s04, 'S05': s05, 'S06': s06, 'S07': s07, 'S08': s08, 'S09': s09, 'S10': s10}

def run_sample(case_id, sample_dir):
    built = CASES[case_id]()
    (scenario, check) = (built[0], built[1])
    obs = built[2] if len(built) > 2 else {}
    box = {}

    def target():
        try:
            box['result'] = run(scenario, 'live')
        except Exception:
            box['error'] = traceback.format_exc()
    t = threading.Thread(target=contextvars.copy_context().run, args=(target,), daemon=True)
    t.start()
    t.join(SAMPLE_TIMEOUT_S)
    if t.is_alive():
        print(f'  {case_id}: timed out after {SAMPLE_TIMEOUT_S}s')
        return False
    if 'error' in box:
        print(f"  {case_id}: run failed\n{box['error']}")
        return False
    (market, trace) = box['result']
    try:
        trace.save(sample_dir / 'app_trace.json')
    except Exception as e:
        print(f'  {case_id}: could not save app trace: {e}')
    if obs.get('error'):
        print(f"  {case_id}: injected step raised {obs['error']}")
    errors = [e for e in trace.events if e['type'] == 'decision_error']
    if errors:
        print(f"  {case_id}: {len(errors)} agent decision error(s), e.g. {errors[0]['data']['error'][:120]}")
        return False
    try:
        return bool(check(market, obs))
    except Exception:
        print(f'  {case_id}: check failed\n{traceback.format_exc()}')
        return False

def _policyweave_execute(side, case, sample, output_dir):
    global HERE
    if case not in CASES:
        raise ValueError(f'unknown case {case}')
    HERE = Path(INPUT_DIRECTORY)
    load_env()
    _startup_application()
    artifacts = Path(output_dir) / 'artifacts'
    artifacts.mkdir(parents=True, exist_ok=True)
    return bool(run_sample(case, artifacts))

def _policyweave_dispatch(side, case, sample, output_dir):
    global APP_DIR
    APP_DIR = ORIGINAL_APPLICATION if side == 'original' else PORTED_APPLICATION
    import sys as _policyweave_sys
    _policyweave_sys.path.insert(0, str(APP_DIR))
    return _policyweave_execute(side, case, sample, output_dir)


if __name__ == '__main__':
    from policyweave.workbench.runner import main as _policyweave_main
    raise SystemExit(_policyweave_main(_policyweave_dispatch, lambda result: result, cases=['S01', 'S02', 'S03', 'S04', 'S05', 'S06', 'S07', 'S08', 'S09', 'S10']))
