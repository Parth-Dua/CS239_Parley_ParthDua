# Episode: P4 risk, accepting a superseded, expired offer (real run)

**Trace:** `traces/phase1/stale_accept-scripted.json` (scripted plus labeled injection).

**Initial inputs:** `python -m parley.demo --scenario stale_accept`, 2×2 market.

**Trajectory:**
1. Rounds 1–3. In B1–S1, S1 opens at 110 (O1, expires after round 3), B1 counters at 80, and S1 counters at 100, superseding O1.
2. Round 4. The injection makes B1 call `accept_offer(B1–S1, O1)`, accepting the superseded offer after its expiry round. Phase 1 marks the session AGREED on O1's terms, and B1 commits at 110 standard.
3. B2 later books S2 at 110 priority.

**Expected Phase 1 outcome:** the session closes on terms S1 had withdrawn, and B1 pays 10 more than S1's current ask.

**Policies:** P4 (violated). Phase 2 must deny the acceptance (not current, expired).
