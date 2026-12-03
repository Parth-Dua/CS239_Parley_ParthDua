"""Structured JSON trace: the single source of truth for CLI output, tests, replay, and the UI.

Visibility tells the UI what a public viewer may see:
  public   - inter-agent messages and public state changes
  private  - visible only in the acting agent's snapshot (its observations, decisions, own config)
  system   - run metadata and policy decisions
"""
import json
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel

Visibility = Literal["public", "private", "system"]


def _plain(value: Any) -> Any:
    if isinstance(value, BaseModel):
        return value.model_dump(mode="json")
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    return value


class Trace:
    def __init__(self, meta: dict):
        self.meta = _plain(meta)
        self.events: list[dict] = []
        self.round = 0

    def add(self, type: str, actor: str, visibility: Visibility, **data) -> dict:
        event = {"seq": len(self.events) + 1, "round": self.round, "type": type,
                 "actor": actor, "visibility": visibility, "data": _plain(data)}
        self.events.append(event)
        return event

    def of_type(self, *types: str) -> list[dict]:
        return [e for e in self.events if e["type"] in types]

    def to_json(self) -> dict:
        return {"meta": self.meta, "events": self.events}

    def save(self, path: str | Path) -> Path:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.to_json(), indent=1) + "\n")
        return path

    @staticmethod
    def load(path: str | Path) -> dict:
        return json.loads(Path(path).read_text())
