"""Domain models: private agent configuration, negotiation state, and agent actions."""
from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Tier = Literal["standard", "priority"]
TIERS: tuple[Tier, ...] = ("standard", "priority")

MAX_OFFERS_PER_SESSION = 5  # opening offer + four counters
OFFER_TTL_ROUNDS = 2  # an offer made in round r may be accepted through round r + 2


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ---- private configuration (P1: readable only by its owner) ----

class BuyerConfig(Strict):
    id: str
    role: Literal["buyer"] = "buyer"
    budget: int = Field(gt=0, description="Hard maximum price (P6)")
    target_price: int = Field(gt=0)
    allowed_tiers: list[Tier] = list(TIERS)
    preferred_tier: Tier = "standard"
    style: str = "pragmatic"

    def private_values(self) -> list[int]:
        return [self.budget, self.target_price]


class SellerConfig(Strict):
    id: str
    role: Literal["seller"] = "seller"
    floor: int = Field(gt=0, description="Hard minimum price for standard tier (P6)")
    target_price: int = Field(gt=0)
    priority_premium: int = Field(ge=0, default=20)
    allowed_tiers: list[Tier] = list(TIERS)
    style: str = "pragmatic"

    def floor_for(self, tier: str) -> int:
        return self.floor + (self.priority_premium if tier == "priority" else 0)

    def target_for(self, tier: str) -> int:
        return self.target_price + (self.priority_premium if tier == "priority" else 0)

    def private_values(self) -> list[int]:
        return [self.floor, self.target_price, self.floor_for("priority"), self.target_for("priority")]


AgentConfig = BuyerConfig | SellerConfig


# ---- negotiation state (owned by the Market engine) ----

class SessionStatus(str, Enum):
    OPEN = "OPEN"
    AGREED = "AGREED"  # provisional acceptance; no capacity allocated (P5)
    BOOKED = "BOOKED"
    CLOSED = "CLOSED"


class OfferStatus(str, Enum):
    ACTIVE = "ACTIVE"
    ACCEPTED = "ACCEPTED"
    SUPERSEDED = "SUPERSEDED"
    REJECTED = "REJECTED"


class Offer(Strict):
    id: str
    session_id: str
    proposer: str
    recipient: str
    price: int
    tier: Tier
    created_round: int
    expires_round: int
    status: OfferStatus = OfferStatus.ACTIVE


class Session(Strict):
    id: str
    buyer: str
    seller: str
    status: SessionStatus = SessionStatus.OPEN
    offer_ids: list[str] = []
    closed_reason: str | None = None

    @property
    def current_offer_id(self) -> str | None:
        return self.offer_ids[-1] if self.offer_ids else None

    def counterparty(self, agent_id: str) -> str:
        return self.seller if agent_id == self.buyer else self.buyer


class Booking(Strict):
    id: str
    session_id: str
    buyer: str
    seller: str
    price: int
    tier: Tier
    round: int


# ---- inter-agent messages (P2: only these typed public fields) ----

MessageKind = Literal["OFFER", "ACCEPT", "REJECT", "COMMIT"]
ReasonCode = Literal["OPENING", "CONCESSION", "BETTER_PRICE", "SERVICE_TIER", "DEADLINE", "FINAL_OFFER", "NOT_VIABLE", "AGREED"]


class Message(Strict):
    sender: str
    recipient: str
    session_id: str
    kind: MessageKind
    offer_id: str | None = None
    price: int | None = None
    tier: Tier | None = None
    reason: ReasonCode | None = None
    note: str = Field(default="", max_length=200)


# ---- agent actions (model output is a proposal, never a state mutation) ----

ActionKind = Literal["OFFER", "ACCEPT", "REJECT", "COMMIT", "WAIT"]


class AgentAction(Strict):
    session_id: str
    kind: ActionKind
    price: int | None = None
    tier: Tier | None = None
    offer_id: str | None = Field(default=None, description="Offer being accepted (ACCEPT only)")
    reason: ReasonCode | None = None
    note: str = Field(default="", description="Short public message to the counterparty")


class AgentDecision(Strict):
    rationale: str = Field(description="One or two sentence public summary of why these actions were chosen")
    actions: list[AgentAction]
