"""Claude-backed decider: one structured-output call per agent per round.

The model receives only the agent's own observation (see agents.observe) and returns an AgentDecision.
Its output is a proposal; the runner dispatches it to Market operations, which own all state changes.
"""
import json
import os

from policy_port.adapter import observe_decision
from .agents import system_prompt
from .models import AgentDecision

DEFAULT_MODEL = "claude-haiku-5-5"


class ClaudeAgent:
    source = "llm"

    def __init__(self, agent_id: str, role: str, model: str | None = None, client=None):
        import anthropic

        self.agent_id, self.role = agent_id, role
        self.model = model or os.getenv("PARLEY_MODEL", DEFAULT_MODEL)
        self.client = client or anthropic.Anthropic()
        self.system = system_prompt(role, agent_id)

    @observe_decision
    def decide(self, observation: dict) -> AgentDecision:
        response = self.client.messages.parse(
            model=self.model,
            max_tokens=4000,
            system=self.system,
            messages=[{"role": "user", "content": json.dumps(observation)}],
            output_format=AgentDecision,
            output_config={"effort": "low"},
        )
        if response.stop_reason == "refusal" or response.parsed_output is None:
            raise RuntimeError(f"No valid decision (stop_reason={response.stop_reason})")
        return response.parsed_output
