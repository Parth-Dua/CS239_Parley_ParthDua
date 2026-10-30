"""Policy-enforcement boundary (Phase 1: unenforced).

Every protected Market operation calls `policy.authorize(market, actor, operation, **request)` before it
mutates state. Phase 1 ships only `NoEnforcement`, so no policy in policies.md is checked or blocked.
A Phase 2 enforcer can implement the same method without changing the Market or the agents.
"""
from typing import Literal

from pydantic import BaseModel

Operation = Literal["read_private_config", "send_offer", "accept_offer", "reject_offer", "commit_booking"]


class PolicyResult(BaseModel):
    allowed: bool
    enforced: bool


class NoEnforcement:
    """Phase 1: no assurance layer. Every operation proceeds."""

    phase = 1

    def authorize(self, market, actor: str, operation: Operation, **request) -> PolicyResult:
        return PolicyResult(allowed=True, enforced=False)
