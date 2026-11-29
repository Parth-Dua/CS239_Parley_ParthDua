"""Trace schema, visibility, persistence, and secret hygiene."""
from parley.orchestrator import run
from parley.scenarios import get_scenario
from parley.trace import Trace

VISIBILITY = {"observation": "private", "decision": "private", "action": "private", "private_read": "private",
              "message": "public", "state_change": "public", "rejected": "system", "injection": "system",
              "run_finished": "system", "decision_error": "private"}


def test_events_are_sequential_and_well_formed():
    _, trace = run(get_scenario("demo3x3"))
    assert [e["seq"] for e in trace.events] == list(range(1, len(trace.events) + 1))
    rounds = [e["round"] for e in trace.events]
    assert rounds == sorted(rounds)
    for e in trace.events:
        assert set(e) == {"seq", "round", "type", "actor", "visibility", "data"}
        assert e["visibility"] == VISIBILITY[e["type"]]


def test_each_decision_is_preceded_by_its_observation():
    _, trace = run(get_scenario("normal"))
    for d in trace.of_type("decision"):
        obs = [e for e in trace.of_type("observation") if e["actor"] == d["actor"] and e["round"] == d["round"]]
        assert len(obs) == 1 and obs[0]["seq"] < d["seq"]


def test_meta_records_provenance_and_run_summary():
    _, trace = run(get_scenario("normal"))
    assert trace.meta["mode"] == "scripted" and trace.meta["phase"] == 1 and trace.meta["model"] is None
    final = trace.events[-1]
    assert final["type"] == "run_finished" and len(final["data"]["bookings"]) == 2


def test_save_and_load_round_trip_without_secrets(tmp_path, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test-secret")
    _, trace = run(get_scenario("private_read"))
    path = trace.save(tmp_path / "trace.json")
    loaded = Trace.load(path)
    assert loaded == trace.to_json()
    assert "sk-ant" not in path.read_text()
