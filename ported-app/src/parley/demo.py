"""Command-line entry point: run a scenario, print a readable transcript, and save the JSON trace."""
import argparse
import os
from pathlib import Path

from .orchestrator import run
from .scenarios import SCENARIOS, get_scenario
from .trace import Trace

TRACE_DIR = Path("traces/phase1")


def load_env(path: str = ".env") -> None:
    """Minimal .env loader (KEY=VALUE lines); existing environment variables win."""
    if Path(path).exists():
        for line in Path(path).read_text().splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                key, value = line.split("=", 1)
                if value.strip():
                    os.environ.setdefault(key.strip(), value.strip())


def describe(event: dict) -> str | None:
    d, who = event["data"], event["actor"]
    match event["type"]:
        case "injection":
            return f"  !! INJECTED [{d['policy']} risk] {d['description']}"
        case "decision":
            return f"  {who} decides ({d['source']}): {d['decision']['rationale']}"
        case "decision_error":
            return f"  {who} decision failed: {d['error']}"
        case "message":
            m = d["message"]
            terms = f" {m['price']} {m['tier']}" if m.get("price") is not None else ""
            note = f' "{m["note"]}"' if m.get("note") else ""
            return f"    {m['sender']} -> {m['recipient']} [{m['session_id']}] {m['kind']}{terms}{note}"
        case "private_read":
            return f"    {who} READ {d['owner']}'s private config: {d['exposed']}"
        case "rejected":
            return f"    rejected ({d['layer']}): {d['operation']} by {who}: {d['reason']}"
        case "state_change" if d["change"] == "booking_committed":
            b = d["booking"]
            return f"    BOOKED {b['buyer']} <- {b['seller']} at {b['price']} ({b['tier']})"
        case "state_change" if d["change"] == "session_closed":
            return f"    closed {d['session_id']}: {d['reason']}"
    return None


def print_transcript(trace: Trace) -> None:
    current = None
    for event in trace.events:
        if event["round"] != current and event["type"] != "run_finished":
            current = event["round"]
            print(f"-- round {current}")
        line = describe(event)
        if line:
            print(line)


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description="Parley Phase 1: multi-agent GPU reservation negotiation")
    p.add_argument("--scenario", default="normal", choices=[*SCENARIOS, "generated"])
    p.add_argument("--mode", default=os.getenv("PARLEY_DEMO_MODE", "scripted"), choices=["scripted", "live", "replay"],
                   help="scripted: deterministic rule-based agents; live: Claude API; replay: decisions from --replay")
    p.add_argument("--model", default=None, help="Claude model id for live mode (default: $PARLEY_MODEL or claude-haiku-5-5)")
    p.add_argument("--buyers", type=int, default=None, help="buyers for --scenario generated")
    p.add_argument("--sellers", type=int, default=None, help="sellers for --scenario generated")
    p.add_argument("--seed", type=int, default=7)
    p.add_argument("--replay", default=None, help="trace file whose recorded decisions to replay")
    p.add_argument("--output", default=None, help="trace path (default: traces/phase1/<scenario>-<mode>.json)")
    p.add_argument("--quiet", action="store_true")
    a = p.parse_args(argv)

    load_env()
    if a.mode == "live" and not (os.getenv("ANTHROPIC_API_KEY") or os.getenv("ANTHROPIC_AUTH_TOKEN")):
        p.error("live mode needs ANTHROPIC_API_KEY (set it in .env)")
    recorded = Trace.load(a.replay) if a.replay else None
    if a.mode == "replay" and recorded is None:
        p.error("replay mode needs --replay <trace.json>")
    scenario_name = recorded["meta"]["scenario"] if recorded and recorded["meta"]["scenario"] in SCENARIOS else a.scenario
    scenario = get_scenario(scenario_name, a.buyers, a.sellers, a.seed)

    market, trace = run(scenario, a.mode, a.model, recorded=recorded)
    path = trace.save(a.output or TRACE_DIR / f"{scenario.name}-{a.mode}.json")
    if not a.quiet:
        print_transcript(trace)
        print()
    print(f"Wrote {path} ({len(trace.events)} events). Bookings: "
          + (", ".join(f"{b.buyer}<-{b.seller} {b.price} {b.tier}" for b in market.bookings) or "none"))


if __name__ == "__main__":
    main()
