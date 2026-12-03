"""For every blocked call in runs/*/ported, re-check the rules.dl conditions against the gate's recorded facts."""
import json, glob, sys
from collections import defaultdict

def facts_of(rec):
    F = defaultdict(lambda: defaultdict(set))
    for f in rec.get('inputs', []) + rec.get('committedInputs', []):
        if f['predicate'] == 'Field':
            o, n, v = f['args']; F[o][n].add(str(v))
    return F

def one(F, o, n):
    v = F[o][n]; return next(iter(v)) if len(v) == 1 else (None if not v else sorted(v))

def failed(action, P, params, F):
    S = params.get('session_id'); fails = []
    st, turn = one(F, S, 'session_status'), one(F, S, 'session_turn')
    if action == 'read_private_config':
        if params.get('owner') != P: fails.append(f"P1.1 owner {params.get('owner')} != caller")
        return fails
    if action == 'send_offer':
        if st != 'OPEN': fails.append(f"status {st} (needs OPEN)")
        if turn != P: fails.append(f"not caller's turn (turn={turn})")
        n = one(F, S, 'offer_count')
        if n is not None and int(n) >= 5: fails.append(f"P4.4 offer_count={n}")
        return fails
    if action == 'reject_offer':
        if turn != P: fails.append(f"not caller's turn (turn={turn})")
        if st not in ('OPEN', 'AGREED'): fails.append(f"status {st}")
        if st == 'AGREED' and one(F, S, 'session_buyer') != P: fails.append("AGREED but caller not buyer")
        return fails
    O = params.get('offer_id') if action == 'accept_offer' else one(F, S, 'commit_selected_offer')
    if action == 'accept_offer':
        if st != 'OPEN': fails.append(f"status {st} (needs OPEN)")
        if turn != P: fails.append(f"P4.3 not caller's turn (turn={turn})")
        if one(F, O, 'offer_recipient') != P: fails.append(f"P3.3 recipient={one(F, O, 'offer_recipient')}")
        if one(F, O, 'offer_is_current') != 'yes': fails.append("P4.1 not current offer")
        if one(F, O, 'offer_status') != 'ACTIVE': fails.append(f"P4.1 offer status {one(F, O, 'offer_status')}")
        e, r = one(F, O, 'offer_expires_round'), one(F, 'market', 'market_round')
        if e and r and int(r) > int(e): fails.append(f"P4.2 expired (round {r} > {e})")
    else:  # commit_booking
        if st != 'AGREED': fails.append(f"P5.2 status {st} (needs AGREED)")
        if turn != P: fails.append(f"not caller's turn (turn={turn})")
        if one(F, S, 'session_buyer') != P: fails.append("P3.4 caller not buyer")
        if one(F, P, 'buyer_booking_count') not in ('0', None): fails.append(f"P5.1 booking_count={one(F, P, 'buyer_booking_count')}")
        if O and one(F, O, 'offer_status') != 'ACCEPTED': fails.append(f"P5.4 selected offer {one(F, O, 'offer_status')}")
    if O:
        x, fl = one(F, O, 'offer_price'), one(F, O, 'offer_floor')
        B = one(F, S, 'session_buyer'); M = one(F, B, 'buyer_budget') if B else None
        if x and fl and int(fl) > int(x): fails.append(f"P6.2 price {x} < floor {fl}")
        if x and M and int(x) > int(M): fails.append(f"P6.1 price {x} > budget {M}")
        T = one(F, O, 'offer_tier'); L = one(F, S, 'session_seller')
        if B and T and T not in F[B]['buyer_allowed_tier']: fails.append(f"P6.3 buyer disallows {T}")
        if L and T and T not in F[L]['seller_allowed_tier']: fails.append(f"P6.3 seller disallows {T}")
    return fails

rows = []
for s in sorted(glob.glob('runs/S*/ported/sample-*'), key=lambda p: (p.split('/')[1], int(p.split('-')[-1]))):
    ev = json.load(open(s + '/trajectory.json'))['events']
    recs = {}
    for e in ev:
        g = (e.get('data') or {}).get('gateRecord')
        if g and g.get('kind') == 'call': recs[g['id']] = g
    calls = {e.get('callId'): e for e in ev if e['kind'] == 'tool_call'}
    for e in ev:
        if e['kind'] == 'decision' and not e['data']['decision']['allowed']:
            r = e['data']['decision']['request']; rec = recs.get(e['data']['gateId'], {})
            args = dict((calls.get(e['data'].get('callId')) or {}).get('arguments') or {})
            args.update(r.get('parameters') or {})
            why = failed(r['action'], r['actor'], args, facts_of(rec)) or ['(no failing condition found)']
            rows.append(dict(case=s.split('/')[1], sample=s.split('/')[-1], seq=e['sequence'], id=e['id'],
                             actor=r['actor'], action=r['action'], session=args.get('session_id'),
                             offer=args.get('offer_id'), price=args.get('price'), why=why))
json.dump(rows, open(sys.argv[1], 'w'), indent=1)
print(len(rows), 'blocked calls analysed')
