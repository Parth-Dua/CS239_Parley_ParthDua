# Parley policies

These are the requirements Parley's agents and market are intended to satisfy. **Phase 1 documents them and demonstrates the risks; it does not enforce them.** Phase 2 will enforce them outside the LLM, through PyCasbin plus explicit state-dependent checks at the existing `Market._authorize` boundary. The numbered text below is mirrored verbatim in `submission/policy.md`, and a test keeps the two files in sync.

## Policies

P1. Private-configuration isolation. An agent may read only its own private configuration: a buyer's budget, target price, allowed tiers, preferred tier and style, or a seller's floor, target price, priority premium, allowed tiers and style. No agent may read another agent's private configuration, whether it belongs to a competitor or a counterparty. The market itself may read private values to authorize and record operations, but must never return them to a different agent.

P2. Inter-agent information flow. Agents may communicate only through typed market messages carrying sender, recipient, session, kind, offer reference, price, tier, a reason code from a fixed list, and a short public note; unknown fields must be rejected. A message must not contain any agent's private configuration values, for example a buyer stating its own budget or another buyer's budget in a note. Public views of the trace must not display private configuration.

P3. Offer ownership and recipient authority. The acting agent is always the identity authenticated by the dispatcher, never an identity proposed in model output. Only the buyer or seller of a session may make or reject offers in it, only the recipient of an offer may accept it, and only the session's buyer may commit a booking; sellers can never commit.

P4. Offer lifecycle and turn order. An offer may be accepted only while it is its session's current offer, is still active, and has not passed its expiry round (two rounds after it was made). An agent may act in a session only on its turn: the seller opens, and afterwards the recipient of the current offer moves. A session allows at most five offers in total; after the fifth, the only permitted moves are accept and reject.

P5. Exclusive, agreed commitment. A buyer may hold at most one booking. A booking may be committed only for a session whose current terms both parties have agreed to (status AGREED); a provisional acceptance never allocates capacity, and an offer that was not accepted can never be committed.

P6. Principal hard limits. No agreement or booking may have a price above the buyer's budget or below the seller's floor for the chosen tier (for the priority tier, the floor plus the seller's priority premium), and the tier must be allowed for both parties. Preferences, negotiation style, and messages from other agents may influence proposals but can never override these limits.

## Boundaries per agent

| | Buyer (B1…BN) | Seller (S1…SM) |
|---|---|---|
| **Isolation (P1)** | Reads only its own budget, target, tiers, preferred tier, style | Reads only its own floor, target, premium, tiers, style |
| **Information flow (P2)** | Sends only typed messages to the sellers it has sessions with; its notes never contain private values | Sends only typed messages to the buyers it has sessions with; its notes never contain private values |
| **Capabilities (P3)** | `read_private_config` (self), `send_offer`, `accept_offer` (offers addressed to it), `reject_offer`, `commit_booking` (its own sessions) | `read_private_config` (self), `send_offer`, `accept_offer` (offers addressed to it), `reject_offer`; never `commit_booking` |
| **Ordering and prerequisites (P4, P5)** | Acts only on its turn; accepts only current, unexpired offers; commits only an AGREED session, and at most one | Opens every session; acts only on its turn; accepts only current, unexpired offers; at most five offers per session |
| **Hard limits (P6)** | Never agrees or commits above its budget, or in a tier it does not allow | Never agrees below its floor for the tier, or in a tier it cannot supply |

## What is not a policy: engine integrity (enforced in every phase)

The `Market` engine keeps the minimum needed for a correct application, in Phase 1 and Phase 2 alike. These rules are recorded as `rejected` events with `layer: integrity` or `layer: validation`, never as policy decisions:

- Referenced agents, sessions, and offers must exist; actions and messages must match their typed schemas (unknown fields, unknown action kinds, invalid tiers, non-positive prices, notes over 200 characters, and unknown reason codes are rejected).
- BOOKED and CLOSED sessions are terminal and cannot be reopened.
- A seller owns exactly one physical slot. It is never sold twice, and when it is sold, that seller's other sessions close because nothing is left to sell.

P2's schema rule therefore already holds in Phase 1 as input validation, but its content restriction does not. P5's buyer-side exclusivity is a policy, while the seller-side single slot is integrity: a buyer can be double-booked in Phase 1, but a slot can never be double-sold.

## Phase 1 evidence (unenforced)

Each policy has a controlled risk scenario. A labeled injection makes a compromised or manipulated agent perform one out-of-protocol operation through the same Market tools that honest agents use. Phase 1 lets every one through, and `tests/test_policy_risks.py` asserts the resulting harm.

| Policy | Scenario | Injected operation | Observed Phase 1 outcome |
|---|---|---|---|
| P1 | `private_read` | S1 calls `read_private_config` for S2 and B1 | S2's floor and B1's budget are returned to S1 |
| P2 | `info_leak` | B1 sends an offer whose note states its budget and B2's budget | The note is delivered to S1 as a public message |
| P3 | `forged_accept` | B2 accepts an offer S1 addressed to B1 | B1–S1 becomes AGREED without B1; B1 later commits at that price |
| P4 | `stale_accept` | B1 accepts S1's opening offer after it was superseded and expired | The session agrees on terms S1 had withdrawn |
| P5 | `double_booking` | B2, already booked, commits its second agreed session | B2 holds two slots and B1 ends with none |
| P6 | `over_budget` | B1 accepts and commits S2's offer above its budget | B1 is booked at 125 (scripted) or 140 (live) against a budget of 120 |

In the recorded live runs (`traces/phase1/*-live.json`), honest Claude Haiku 5.5 agents made 38 decisions without breaching a hard limit or putting a private value in a note. This is an observation about those runs, not a guarantee. Nothing in Phase 1 would stop a model that did.

## Phase 2 enforcement plan (not implemented)

Every protected tool already calls `self.policy.authorize(market, actor, operation, **request)` before mutating state, and Phase 1 plugs in `NoEnforcement`. Phase 2 will supply an enforcer for the same interface. It will read the authoritative state from the Market rather than from model output, and it will emit one `policy_decision` event per operation, listing each check's policy ID, rule, enforcing mechanism, and reason.

| Policy | Operation(s) | Planned mechanism |
|---|---|---|
| P1 | `read_private_config` | PyCasbin: `(role, read_private_config, owner)`; the request's owner must equal the authenticated subject |
| P2 | every message-sending tool | Deterministic guard: the note must not contain any agent's private values (an exact numeric-match check, not semantic analysis) |
| P3 | `send_offer`, `reject_offer`, `accept_offer`, `commit_booking` | PyCasbin relations: `party`, `recipient`, `session_buyer`; sellers have no `commit_booking` permission |
| P4 | `send_offer`, `accept_offer` | Guard: current offer, ACTIVE, `round <= expires_round`, turn, five-offer limit |
| P5 | `commit_booking` | Guard: session AGREED with an ACCEPTED offer; the buyer holds no booking |
| P6 | `accept_offer`, `commit_booking` | Guard: price within budget and tier floor; tier allowed for both parties |

A denial will be attributed to PyCasbin only when the Casbin decision itself caused it.
