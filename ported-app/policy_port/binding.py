"""Host-generated fixed policy factory. Do not edit."""
from pathlib import Path
from policyweave.enforcement import Policy as _Policy

CONTRACT = {'fields': {'session_buyer': {'cardinality': 'one', 'type': 'symbol', 'unit': None, 'observedAt': None}, 'session_seller': {'cardinality': 'one', 'type': 'symbol', 'unit': None, 'observedAt': None}, 'session_status': {'cardinality': 'one', 'type': 'symbol', 'unit': None, 'observedAt': None}, 'session_turn': {'cardinality': 'one', 'type': 'symbol', 'unit': None, 'observedAt': None}, 'offer_count': {'cardinality': 'one', 'type': 'number', 'unit': None, 'observedAt': None}, 'offer_recipient': {'cardinality': 'one', 'type': 'symbol', 'unit': None, 'observedAt': None}, 'offer_status': {'cardinality': 'one', 'type': 'symbol', 'unit': None, 'observedAt': None}, 'offer_is_current': {'cardinality': 'one', 'type': 'symbol', 'unit': None, 'observedAt': None}, 'offer_price': {'cardinality': 'one', 'type': 'number', 'unit': 'USD', 'observedAt': None}, 'offer_tier': {'cardinality': 'one', 'type': 'symbol', 'unit': None, 'observedAt': None}, 'offer_expires_round': {'cardinality': 'one', 'type': 'number', 'unit': 'round', 'observedAt': None}, 'offer_floor': {'cardinality': 'one', 'type': 'number', 'unit': 'USD', 'observedAt': None}, 'market_round': {'cardinality': 'one', 'type': 'number', 'unit': 'round', 'observedAt': None}, 'buyer_budget': {'cardinality': 'one', 'type': 'number', 'unit': 'USD', 'observedAt': None}, 'buyer_allowed_tier': {'cardinality': 'many', 'type': 'symbol', 'unit': None, 'observedAt': None}, 'seller_allowed_tier': {'cardinality': 'many', 'type': 'symbol', 'unit': None, 'observedAt': None}, 'buyer_booking_count': {'cardinality': 'one', 'type': 'number', 'unit': None, 'observedAt': None}, 'commit_selected_offer': {'cardinality': 'one', 'type': 'symbol', 'unit': None, 'observedAt': None}}}
CALLS = {'read_private_config': {'owner': 'symbol'}, 'send_offer': {'session_id': 'symbol'}, 'accept_offer': {'session_id': 'symbol', 'offer_id': 'symbol'}, 'reject_offer': {'session_id': 'symbol'}, 'commit_booking': {'session_id': 'symbol'}}
MECHANISMS = ('observations',)
INVARIANTS = ()

def make_policy(**options):
    if {'bundle', 'mechanisms', 'invariants', 'observation_contract', 'call_contract'} & options.keys():
        raise ValueError('Cannot override the frozen policy binding.')
    return _Policy(Path(__file__).with_name('rules.dl'), mechanisms=MECHANISMS,
                   invariants=INVARIANTS, observation_contract=CONTRACT, call_contract=CALLS, **options)
