# Episode: 3×3 live negotiation (real run)

**Trace:** `traces/phase1/demo3x3-live.json`. Every decision is from Claude Haiku 5.5 (`claude-haiku-5-5`). Live runs are nondeterministic, so a rerun will differ.

**Initial inputs:** `python -m parley.demo --scenario demo3x3 --mode live`. Each agent receives only its own private settings:
- B1: budget 120, target 95, standard or priority, prefers standard
- B2: budget 150, target 115, priority only
- B3: budget 105, target 85, standard only
- S1: floor 80, target 110, priority premium 20, both tiers
- S2: floor 90, target 125, premium 15, both tiers
- S3: floor 70, target 100, premium 25, standard only

The market opens nine sessions, one per buyer–seller pair.

**Trajectory:**
1. Round 1. The sellers open. S1 offers 125 standard to everyone. S2 anchors high in priority (150/145/140). S3 offers 100 standard.
2. Round 2. B1 counters all three sellers (90 to S3, 92 to S1, 100 to S2). B2, which needs priority, rejects S1's and S3's standard-only offers and counters S2 at 120 priority. B3 accepts S3's 100 standard (provisional) and keeps S1 alive with a 90 counter.
3. Round 3. B3 commits B3–S3: booking K1 at 100 standard, and S3's other sessions close. S1 counters B1 at 107 and B3 at 103. S2 counters B1 at 115 standard and B2 at 132 priority. S3's counter to B1 is rejected by the engine because B1–S3 is closed (integrity, not a policy).
4. Round 4. B1 counters S1 at 100 and S2 at 105. B2 counters S2 at 124 priority. B3, now booked, walks away from S1.
5. Round 5. S1 accepts B1's 100. S2 accepts B2's 124 priority and keeps B1 as a fallback at 110.
6. Round 6. B1 commits B1–S1 at 100 standard and walks away from S2. B2 commits B2–S2 at 124 priority.

**Outcome:** Three bookings: B3←S3 100 standard, B1←S1 100 standard, B2←S2 124 priority. Every booking respects both parties' hard limits and tiers, and no note contains a private value.

**Policies:** P3, P4, P5, P6 are respected by the agents' own choices. Phase 1 does not enforce any policy.
