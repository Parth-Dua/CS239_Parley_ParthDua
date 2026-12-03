import pytest

from parley.market import Market
from parley.models import BuyerConfig, SellerConfig
from parley.trace import Trace


@pytest.fixture
def market():
    configs = [BuyerConfig(id="B1", budget=120, target_price=95),
               BuyerConfig(id="B2", budget=150, target_price=115, allowed_tiers=["priority"], preferred_tier="priority"),
               SellerConfig(id="S1", floor=80, target_price=110),
               SellerConfig(id="S2", floor=90, target_price=125)]
    m = Market(configs, Trace({"scenario": "unit"}))
    m.round = 1
    return m
