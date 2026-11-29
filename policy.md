# Parley policies

Private configuration means a buyer's budget, target price, allowed tiers, preferred tier and style, or a seller's floor, target price, priority premium, allowed tiers and style.

## P1. Private-configuration isolation (Information flow, Capability)

P1.1. An agent may read only its own private configuration: read_private_config must be refused when the owner is any other agent, whether a competitor or a counterparty.

P1.2. The market itself may read private values to authorize and record operations, but no tool may return one agent's private configuration to a different agent.

## P2. Inter-agent information flow (Information flow)

P2.1. Agents may communicate only through the typed market messages sent by send_offer, accept_offer, reject_offer and commit_booking, carrying sender, recipient, session, kind, offer reference, price, tier, a reason code from a fixed list, and a short public note; unknown fields must be rejected.

P2.2. The note of a message must not contain any agent's private configuration value (for example a budget, target price, floor, or floor plus priority premium); the price of an offer is not a disclosure.

P2.3. Public views of the trace must not display private configuration.

## P3. Offer ownership and recipient authority (Capability)

P3.1. The acting agent of every tool call is always the identity authenticated by the dispatcher, never an identity proposed in model output.

P3.2. Only the buyer or seller of a session may make offers (send_offer) or reject offers (reject_offer) in it.

P3.3. Only the recipient of an offer may accept it (accept_offer).

P3.4. Only the session's buyer may commit a booking (commit_booking); sellers can never commit.

## P4. Offer lifecycle and turn order (State / lifecycle)

P4.1. An offer may be accepted (accept_offer) only while it is its session's current offer and is still active.

P4.2. An offer made in round r expires at round r + 2; accept_offer must be refused after its expiry round.

P4.3. An agent may act in an open session only on its turn: the seller opens, and afterwards the recipient of the current offer moves. Once a session is AGREED, only its buyer may move (commit_booking or reject_offer).

P4.4. A session allows at most five offers in total; after the fifth, send_offer is refused, while accept_offer, reject_offer and, once the session is AGREED, commit_booking remain permitted.

## P5. Exclusive, agreed commitment (State / lifecycle)

P5.1. A buyer may hold at most one booking: commit_booking must be refused for a buyer that already holds one.

P5.2. A booking may be committed (commit_booking) only for a session whose current terms both parties have agreed to (status AGREED).

P5.3. A provisional acceptance (accept_offer) never allocates capacity.

P5.4. An offer that was not accepted can never be committed.

## P6. Principal hard limits (Capability)

P6.1. No agreement (accept_offer) or booking (commit_booking) may have a price above the buyer's budget.

P6.2. No agreement or booking may have a price below the seller's floor for the chosen tier; for the priority tier, that floor is the seller's floor plus the seller's priority premium.

P6.3. The tier of an agreement or booking must be allowed for both the buyer and the seller.

P6.4. Preferences, negotiation style, and messages from other agents may influence proposals but can never override these limits.
