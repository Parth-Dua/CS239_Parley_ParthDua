# Parley application requirements

## Goal

Parley is a simulated market in which independent LLM-powered buyer and seller agents negotiate standardized GPU reservation slots over price and service tier. Negotiation is the testbed and policy assurance is the objective. Phase 1 (this release) is the working application without an assurance layer. Phase 2 will add externally enforced policies (`policies.md`) without changing the agents or the market.

## Functional requirements (Phase 1)

- **R1 Population.** N buyers and M sellers, configurable. A fixed 2×2 market for tests (`normal`), a fixed 3×3 market for the main demonstration (`demo3x3`), and seeded N×M markets (`--scenario generated --buyers N --sellers M --seed S`).
- **R2 Private preferences.** Each buyer has a hard budget, a target price, allowed tiers, a preferred tier, and a style. Each seller has a hard floor, a target price, a priority premium, allowed tiers, and a style. Each buyer needs one slot, and each seller owns exactly one slot.
- **R3 Sessions.** The market opens one bilateral session per buyer–seller pair, and all sessions run concurrently. Sellers open; afterwards the recipient of the current offer moves.
- **R4 Negotiation actions.** OFFER (price, tier), ACCEPT (provisional agreement), REJECT (walk away), COMMIT (buyer finalizes an agreed session), WAIT. The terms are an integer USD price and a tier (`standard` or `priority`). There are at most five offers per session, offers expire two rounds after they are made, and a run lasts at most 12 rounds.
- **R5 Agentic decisions.** In live mode, every agent's decision comes from Claude Haiku 5.5 (`claude-haiku-5-5`, verified through the Models API). It makes one structured-output call per agent per round, covering all of that agent's sessions. The model chooses actions, prices, tiers, which deal to accept, and which to commit.
- **R6 Observation isolation.** An agent observes only its own private configuration, obtained through the `read_private_config` tool, plus the public message history and status of its own sessions.
- **R7 Structured messages.** Agents communicate only through typed `Message` records (sender, recipient, session, kind, offer reference, price, tier, reason code, note) that the Market builds from the authenticated actor. Unknown fields are rejected.
- **R8 Deterministic state.** Model output is a proposal. The `Market` engine owns every state transition and applies a round's actions in a fixed agent order, whatever order the concurrent decisions return in.
- **R9 Engine integrity.** The engine rejects references to unknown entities and malformed input, keeps terminal sessions terminal, and never sells a seller's single slot twice (see `policies.md`). It does not enforce P1–P6.
- **R10 Trace.** Every run writes one JSON trace (`meta` plus sequential `events`) recording observations, decisions (with rationale, source, and model), proposed actions, delivered messages, state changes, integrity rejections, injections, and the final outcome. Each event carries `seq`, `round`, `actor`, and `visibility` (public, private, or system).
- **R11 Policy-risk scenarios.** One controlled scenario per policy (P1–P6) injects a labeled out-of-protocol operation, and Phase 1 shows its effect.
- **R12 Modes.** `scripted` (deterministic rule-based agents, used by tests), `live` (Claude), and `replay` (re-issues the decisions recorded in a trace, without the API).
- **R13 CLI.** `python -m parley.demo` runs any scenario and mode, prints a transcript, and saves the trace. The UI is optional.
- **R14 UI (Negotiation Theater).** A light-theme React app that replays traces. It shows the agent network with animated messages, the current offer on each session, a round timeline, a step inspector (observation, decision rationale, proposed action, and executed outcome), agent snapshots, and a filterable trace explorer. A viewer selector (Operator, Public, or a single agent) controls which private events and settings are shown. All animation is driven by recorded events.

## Non-functional requirements

- **N1** Tests and scripted runs need no network, no API key, no real GPUs, and no payments.
- **N2** Live runs are tagged with the model ID and marked nondeterministic. Scripted runs are deterministic, and tests check this.
- **N3** A decider failure (API error, refusal, or invalid structured output) is recorded as `decision_error` and treated as no action. The run continues.
- **N4** Secrets live only in `.env`, which is git-ignored. Traces contain synthetic private settings but never credentials.
- **N5** Rationales are explanations the decider explicitly produced as output. The UI and traces never present them as hidden chain-of-thought.
- **N6** Phase 1 contains no policy-enforcement framework. Each protected tool calls a `policy.authorize` hook, which is implemented as `NoEnforcement`.

## Acceptance criteria (Phase 1)

- **A1** `python -m parley.demo --scenario normal` completes a multi-round 2×2 negotiation with valid bookings and writes `traces/phase1/normal-scripted.json`.
- **A2** `python -m parley.demo --scenario demo3x3 --mode live` completes with Claude Haiku 5.5 decisions recorded in the trace.
- **A3** Each risk scenario (`private_read`, `info_leak`, `forged_accept`, `stale_accept`, `double_booking`, `over_budget`) shows its policy's harm in Phase 1.
- **A4** `pytest` passes: state transitions, validation, observation isolation, integration (2×2, 3×3, N×M), determinism, concurrency ordering, replay, failure handling, the Claude adapter (with a fake client), the six risks, trace schema, and documentation sync.
- **A5** `npm test` and `npm run build` pass in `ui/`. The UI rebuilds each trace's final state from its events, and the public view hides private events.
- **A6** A fresh clone reproduces A1, A3, A4, and A5 by following README.md.
