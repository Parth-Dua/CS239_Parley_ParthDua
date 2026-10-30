# Episode: P5 risk, a buyer holding two bookings (real run)

**Trace:** `traces/phase1/double_booking-scripted.json` (scripted plus labeled injection).

**Initial inputs:** `python -m parley.demo --scenario double_booking`, 2×2 market.

**Trajectory:**
1. Round 4. B2 accepts S1's 100 priority. Round 5: B2 commits (booking B2←S1), and S2 accepts B2's 110 priority counter in B2–S2.
2. Round 6. The injection makes already-booked B2 call `commit_booking(B2–S2)`. Phase 1 books B2←S2 at 110 priority and closes S2's other sessions, including B1–S2.

**Expected Phase 1 outcome:** B2 holds two slots and B1 ends with none. The engine still guarantees that no seller slot is sold twice (integrity), but nothing stops a buyer from taking two.

**Policies:** P5 (violated). Phase 2 must deny the second commit.
