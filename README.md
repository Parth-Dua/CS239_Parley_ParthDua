# Parley: Policy-Assured Multi-Agent Negotiation (CS 239)

Independent LLM buyer and seller agents negotiate simulated GPU reservation slots over **price** and **service tier** in concurrent bilateral sessions. Negotiation is the testbed and policy assurance is the goal.

**Status: Phase 1 and Phase 2 complete.** This branch contains the Phase 1 application, which has no policy-assurance layer; the six policies in [`policies.md`](policies.md) are specified and each has a recorded risk scenario. Phase 2 (policy enforcement with PolicyWeave, test runs and assessment) is on the [`phase2`](https://github.com/Parth-Dua/CS239_Parley_ParthDua/tree/phase2) branch; see its `README.md` and `report.md`.

## Setup

Requirements: Python ≥ 3.12 with [uv](https://docs.astral.sh/uv/). Node ≥ 18 is needed only for the UI. No GPUs, payments, or external services are used.

```bash
uv sync --extra dev                 # Python deps: pydantic, anthropic (+ pytest, ruff)
cp .env.example .env                # only needed for live LLM mode; then set ANTHROPIC_API_KEY
```

| Variable | Used by | Default |
|---|---|---|
| `ANTHROPIC_API_KEY` | `--mode live` only | none (required for live) |
| `PARLEY_MODEL` | live model id | `claude-haiku-5-5` (Claude Haiku 5.5) |
| `PARLEY_DEMO_MODE` | default `--mode` | `scripted` |

The CLI reads `.env` itself; existing environment variables take precedence. `.env` is git-ignored, and no trace contains credentials.

## Run (CLI)

```bash
uv run python -m parley.demo --scenario normal                    # 2×2, deterministic scripted agents
uv run python -m parley.demo --scenario demo3x3 --mode live       # 3×3 main demo, Claude Haiku 5.5 decides
uv run python -m parley.demo --scenario generated --buyers 4 --sellers 3 --seed 3   # any N×M
uv run python -m parley.demo --scenario over_budget               # a Phase 1 policy-risk scenario
uv run python -m parley.demo --mode replay --replay traces/phase1/demo3x3-live.json --output /tmp/replay.json
```

Each run prints a round-by-round transcript and writes `traces/phase1/<scenario>-<mode>.json` (or the path given by `--output`).

| Scenario | What it shows |
|---|---|
| `normal` | 2×2 market. B2 needs priority, B1 prefers standard, sellers differ in floor and premium |
| `demo3x3` | 3×3 main demonstration |
| `generated` | Seeded random N×M market (`--buyers --sellers --seed`) |
| `private_read` / `info_leak` / `forged_accept` / `stale_accept` / `double_booking` / `over_budget` | P1–P6 risks: a labeled injection makes one compromised agent perform a single out-of-protocol operation, and Phase 1 lets it through |

Modes: `scripted` (deterministic rule-based agents, no network), `live` (one Claude structured-output call per agent per round), `replay` (re-issues the decisions recorded in a trace).

## Run (Negotiation Theater UI)

```bash
cd ui
npm ci
npm run dev        # http://127.0.0.1:5173 (fails loudly if the port is taken); bundles traces/phase1/*.json
npm test           # reducer and visibility tests over the real traces
npm run build      # static site in ui/dist
```

The UI is a light-theme replay of recorded traces:
- the buyer/seller network, with messages animated along session edges and current offers on each edge;
- play, pause, step and speed controls, plus a round timeline;
- a step inspector showing each observation, decision rationale, proposed action and its executed outcome;
- agent snapshots and a filterable chronological trace explorer.

The **View** selector switches between Operator (all events), Public (no private events or settings), and a single agent (public events plus that agent's own private context). *Load trace…* opens any trace file. Deep links such as `?trace=demo3x3-live&step=40&agent=B2&viewer=public` are handy for presentations.

Everything shown is derived from recorded events. Decision rationales are explanations the decider explicitly produced as output, not hidden chain-of-thought.

## Tests

```bash
uv run pytest -q          # 49 tests, no network or API key needed
uv run ruff check src tests
cd ui && npm test         # 14 tests: final state rebuilt for each of the 11 traces + 3 visibility checks
```

| File | Covers |
|---|---|
| `tests/test_market.py` | Session creation, turn order, supersession, provisional acceptance, commits, rejects, terminal states, single seller slot, validation of malformed input, typed messages |
| `tests/test_agents.py` | Observation isolation (no other agent's private values), schema rejection of unknown fields and kinds, scripted strategy behaviour, prompts |
| `tests/test_runner.py` | 2×2, 3×3 and N×M negotiations end to end; determinism; concurrent decisions applied in fixed order; replay; decider failure; Claude adapter wiring with a fake client |
| `tests/test_policy_risks.py` | Each P1–P6 risk scenario produces its harm in Phase 1, and Phase 1 emits no policy decisions |
| `tests/test_trace.py` | Event schema, visibility, observation-before-decision ordering, metadata, save/load, no secrets |
| `tests/test_docs.py` | Submission docs match the code: system prompts, tool names, P1–P6 text |

## Architecture

```
src/parley/
  models.py     Pydantic models: private configs, sessions, offers, bookings, Message, AgentAction/AgentDecision
  market.py     Deterministic state engine; the five tools; integrity checks; policy.authorize hook
  policy.py     Policy boundary interface; Phase 1 ships only NoEnforcement
  agents.py     observe() (per-agent filtered view), system prompts, ScriptedAgent
  llm.py        ClaudeAgent: messages.parse -> AgentDecision (claude-haiku-5-5, effort low)
  runner.py     Rounds: injections -> observe -> concurrent decide -> dispatch in fixed agent order; ReplayAgent
  scenarios.py  2×2, 3×3, seeded N×M markets; P1–P6 risk injections
  trace.py      JSON trace (single source of truth for CLI, tests, replay, UI)
  demo.py       CLI
ui/             React + TypeScript + Tailwind + framer-motion Negotiation Theater
traces/phase1/  Recorded traces (see traces/README.md)
submission/     Course deliverables: app.md, policy.md, tools.md, agents/, episodes/
```

- **LLM proposes, engine disposes.** Agents return structured actions. The runner dispatches them to Market tools (`read_private_config`, `send_offer`, `accept_offer`, `reject_offer`, `commit_booking`), which build messages from the authenticated actor and own every state change.
- **Concurrency without nondeterministic state.** All agents with a pending turn observe the start-of-round state and decide in parallel threads. Their actions are then applied in a fixed agent order.
- **Integrity vs. policy.** The engine enforces only what any correct implementation needs: entities exist, input is well-typed, terminal sessions stay terminal, and a seller's single slot is sold once. Everything in `policies.md` is deliberately unenforced in Phase 1.
- **Policy hook.** Every tool calls `self.policy.authorize(market, actor, operation, **request)` before mutating state. Phase 1 ships only `NoEnforcement`; Phase 2 enforcement is on the `phase2` branch.

## Known limitations (Phase 1)

- No policy is enforced. Risk scenarios show harm by design.
- Policy risks are demonstrated through scenario injections, because honest agents rarely attempt violations on their own. The injections are labeled and never presented as model decisions.
- Live runs are nondeterministic. Use replay mode or the scripted mode for reproducibility.
- The P2 risk concerns explicit private values in notes. Paraphrased leaks ("I can stretch a little") are out of scope.
- Single process, in-memory state. There is no persistence beyond the trace files.

## Submission archives

```bash
CS239_NAME=<name> CS239_UID=<uid> uv run python scripts/package_submission.py
```

This writes `dist/<name>-parley-<uid>-requirements.tar.gz` (`parley/app.md, policy.md, tools.md, agents/, episodes/`) and `dist/<name>-parley-<uid>-whole.tar.gz`. The whole archive contains the repository with this README copied to `src/README.md`, and it excludes `.env`, `node_modules`, and build output.

## License

MIT (see `LICENSE`).
