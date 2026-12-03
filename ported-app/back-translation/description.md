# Added enforcement

## Private configuration read limited to owner

Records: read_private_config call. Reads the caller and the owner argument at call time, before the original body runs; no application state is read. No success facts are recorded after the call.

Rules: The owner argument must equal the caller. Otherwise there is no Allow and the call is refused before the effect, returning None with a policy rejection traced. An unknown agent id passes this check and is refused by the original tool, not by policy. Gap: any in-process caller can pass another actor string.

## Caller must hold the session turn

Records: send_offer, reject_offer, accept_offer and commit_booking calls. Reads the caller and session ID from the call, and the session's turn holder from Market state, refreshed just before the gate. No success facts are recorded after the call.

Rules: The turn holder is the buyer when AGREED, the seller when OPEN with no offers, and the current offer's recipient when OPEN with offers. It must equal the caller. If there is no turn holder (booked, closed or unknown session) or it is another agent, no Allow fires and the call is refused. Before the gate runs, the adapter refreshes session facts from Market state; the facts are not written in one transaction with the gate and effect.

## Open-session requirement for send, open-state reject and accept

Records: send_offer, reject_offer and accept_offer calls. Reads the session status from Market state, refreshed before the gate. No success facts are recorded after the call.

Rules: For send_offer, accept_offer and open-state reject_offer, the session status must be OPEN. Otherwise only the AGREED reject and commit paths can still allow; any other call is refused. Before the gate runs, the adapter refreshes session facts from Market state; the facts are not written in one transaction with the gate and effect.

## Offer count limit per session

Records: send_offer call. Reads the session's number of offers from Market state before the gate; the limit of 5 is a rule constant. No success facts are recorded after the call.

Rules: The offer count must be below 5. With 5 or more offers the call is refused. Price and tier are not limited by policy here; only the original tool's own validation applies after the gate.

## AGREED-session reject and commit restricted to the session buyer

Records: reject_offer and commit_booking calls. Reads the caller from the call, and the session status and session buyer from Market state before the gate. No success facts are recorded after the call.

Rules: For reject_offer in an AGREED session and for commit_booking, the status must be AGREED and the session's buyer must equal the caller. If the caller is not the buyer, the call is refused. The turn check is separate. Before the gate runs, the adapter refreshes session facts from Market state; the facts are not written in one transaction with the gate and effect.

## Only the offer's recipient may accept

Records: accept_offer call. Reads the caller and offer ID from the call, and the offer's recipient from Market state before the gate. No success facts are recorded after the call.

Rules: The offer's recipient must equal the caller. If the caller is not the recipient or the offer was not observed, the call is refused. Gap: the offer is not matched to the session argument, so an offer from another session passes here and is stopped only by the original tool's later membership check.

## Accepted offer must be the session's current offer

Records: accept_offer call. Reads the offer ID from the call and derives, before the gate, whether it is the last offer of the offer's own session. No success facts are recorded after the call.

Rules: The offer must be the current offer of its session. A superseded offer is refused. Gap: currency is judged in the offer's own session, not necessarily the session argument.

## Accepted offer must be ACTIVE

Records: accept_offer call. Reads the offer ID from the call and the offer status from Market state before the gate. No success facts are recorded after the call.

Rules: The offer status must be ACTIVE. Superseded, rejected or accepted offers are refused.

## Offer expiry round

Records: accept_offer call. Reads the current market round and the offer's expiry round (creation round plus 2) from Market state at call time. No success facts are recorded after the call.

Rules: The current round must be no later than the expiry round, so the expiry round itself is still allowed. A later round is refused. No separate expiry job runs. Before the gate runs, the adapter refreshes session facts from Market state; the facts are not written in one transaction with the gate and effect.

## Price must meet the seller's floor

Records: accept_offer and commit_booking calls. Reads the offer price in USD and the floor in USD for the offer's tier, taken from the seller of the offer's own session, before the gate. No success facts are recorded after the call.

Rules: The floor must be at most the offer price. A price below the floor is refused. Gap: the floor comes from the offer's session seller while the tier check uses the session argument's seller; a mismatch is stopped only by the original checks.

## Price must not exceed the buyer's budget

Records: accept_offer and commit_booking calls. Reads the offer price in USD and the session buyer's budget in USD before the gate. For commit_booking the budget is the caller's own, who is the session buyer. No success facts are recorded after the call.

Rules: The offer price must be at most the buyer's budget. This applies whether the buyer or the seller accepts. A higher price is refused.

## Offer tier must be in the buyer's allowed tiers

Records: accept_offer and commit_booking calls. Reads the offer tier and the buyer's list of allowed tiers from Market state before the gate. No success facts are recorded after the call.

Rules: The offer tier must be one of the buyer's allowed tiers. If the tier is not listed or buyer facts are missing, the call is refused.

## Offer tier must be in the seller's allowed tiers

Records: accept_offer and commit_booking calls. Reads the offer tier and the session seller's list of allowed tiers from Market state before the gate. No success facts are recorded after the call.

Rules: The offer tier must be one of the session seller's allowed tiers. If the tier is not listed or seller facts are missing, the call is refused.

## Buyer may hold no existing booking

Records: commit_booking call. Reads the number of bookings the caller holds, counting the caller as buyer or seller, from Market state before the gate. No success facts are recorded after the call.

Rules: The caller's booking count must be 0. Any existing booking is refused. Before the gate runs, the adapter refreshes session facts from Market state; the facts are not written in one transaction with the gate and effect.

## Committed offer must be the ACCEPTED offer

Records: commit_booking call. Before the gate, selects the session's last ACCEPTED offer, else its current offer, as the original tool does, and reads that offer's status. No success facts are recorded after the call.

Rules: The selected offer's status must be ACCEPTED. If there is no selected offer or it is not ACCEPTED, the call is refused. A seller slot already booked is not a policy check; the original tool refuses it after the gate, and the call is recorded as allowed but not applied.
