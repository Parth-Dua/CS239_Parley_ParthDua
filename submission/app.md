# Parley: policy-assured multi-agent negotiation

Parley is a simulated market for standardized GPU reservation slots. Independent buyer agents and seller agents, each an LLM (Claude Haiku 5.5) acting for a principal with private preferences, negotiate concurrently over price and service tier (`standard` or `priority`). Each buyer needs one slot, and each seller owns exactly one.

Supported tasks:
- Run a negotiation among N buyers and M sellers (2×2 test market, 3×3 demonstration market, or a seeded N×M market). Every buyer–seller pair gets its own multi-round session of offers, counteroffers, provisional acceptances, rejections, and buyer commits.
- Record a structured trace of each agent's observations, decision rationale, proposed actions, delivered messages, and market state changes, then replay it in the Negotiation Theater UI or deterministically from the CLI.
- Demonstrate policy risks: controlled scenarios in which a compromised or manipulated agent reads private data, leaks it in a message, accepts an offer meant for someone else, accepts a stale offer, double-books, or commits beyond its budget.

The market engine owns all state changes. Model output is only a proposal. Phase 1 (this submission) does not enforce the policies in `policy.md`; Phase 2 will enforce them outside the LLM.
