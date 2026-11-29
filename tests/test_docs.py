"""Submission documents must describe the code that actually runs."""
import re
from pathlib import Path

from parley.agents import BUYER_PROMPT, SELLER_PROMPT
from parley.market import Market

ROOT = Path(__file__).resolve().parents[1]
SUB = ROOT / "submission"


def test_agent_files_contain_the_actual_system_prompts():
    assert BUYER_PROMPT in (SUB / "agents/buyer.md").read_text()
    assert SELLER_PROMPT in (SUB / "agents/seller.md").read_text()


def test_tools_md_lists_exactly_the_implemented_tools():
    names = [line.split(":", 1)[0] for line in (SUB / "tools.md").read_text().splitlines() if line.strip()]
    assert names == ["read_private_config", "send_offer", "accept_offer", "reject_offer", "commit_booking"]
    assert all(callable(getattr(Market, n)) for n in names)


def test_agent_files_reference_only_real_tools():
    tools = set(re.findall(r"^(\w+):", (SUB / "tools.md").read_text(), re.MULTILINE))
    for f in (SUB / "agents").glob("*.md"):
        line = next(l for l in f.read_text().splitlines() if l.startswith("**Tools:**"))
        assert set(re.findall(r"`(\w+)`", line)) <= tools


def test_phase1_submission_policy_md_in_required_format():
    submitted = (SUB / "policy.md").read_text().strip().split("\n\n")
    assert [p[:3] for p in submitted] == ["P1.", "P2.", "P3.", "P4.", "P5.", "P6."]


def test_phase2_policy_md_has_sentence_ids_for_every_policy():
    source = (ROOT / "policy.md").read_text()
    sections = re.findall(r"^## (P\d)\.", source, re.MULTILINE)
    assert sections == ["P1", "P2", "P3", "P4", "P5", "P6"]
    for p in sections:
        assert re.search(rf"^{p}\.1\. ", source, re.MULTILINE), f"{p} has no numbered sentences"


def test_episodes_reference_existing_traces():
    for f in (SUB / "episodes").glob("*.md"):
        for trace in re.findall(r"traces/phase1/[\w-]+\.json", f.read_text()):
            assert (ROOT / trace).exists(), f"{f.name} cites missing {trace}"
