"""Made-up inputs and a fake model server for the eval runner tests."""

import asyncio
import hashlib
import json
from pathlib import Path
from typing import Any

from linkfall.agents.prompts import COMMS_SYSTEM, TACTICAL_SYSTEM
from linkfall.supervisor.modelclient import ModelError, ModelRequest, ModelResponse

TACTICAL: dict[str, Any] = {"id": "t-1", "agent": "tactical", "input": {"state": {"hp": 77}}}
COMMS: dict[str, Any] = {"id": "c-1", "agent": "comms", "input": {"state": {"strain": 3}}}
SELECTOR: dict[str, Any] = {
    "id": "s-1",
    "agent": "selector",
    "input": {
        "state": {"ammo": 33},
        "zone": "ASSISTED",
        "candidates": [
            {"agent": "systems", "action": "cooldown"},
            {"agent": "tactical", "action": "suppress"},
        ],
    },
}
REPLIES = {
    "tactical": '{"action": "suppress", "say": "x"}',
    "comms": '{"action": "none", "order": "none", "say": "x"}',
    "selector": '{"pick": 1, "reason": "x"}',
}


def write_inputs(
    path: Path,
    items: list[dict[str, Any]] | None = None,
    header_changes: dict[str, object] | None = None,
) -> Path:
    items = [TACTICAL, COMMS, SELECTOR] if items is None else items
    body = "".join(json.dumps(item) + "\n" for item in items).encode()
    header: dict[str, object] = {
        "contract": "gullveig-inputs/1",
        "set": "made-up",
        "set_version": "0.1.0",
        "split": "dev",
        "split_sha256": "a" * 64,
        "inputs_sha256": hashlib.sha256(body).hexdigest(),
        "items": len(items),
        "canary": "FIXTURE ONLY",
    }
    path.write_bytes(json.dumps(header | (header_changes or {})).encode() + b"\n" + body)
    return path


class FakeServer:
    """A ModelClient that answers by agent. `failure` and `delay_s` apply to every call."""

    def __init__(
        self,
        replies: dict[str, str] | None = None,
        *,
        failure: str | None = None,
        delay_s: float = 0.0,
        healthy: bool = True,
    ) -> None:
        self.replies = REPLIES | (replies or {})
        self.failure = failure
        self.delay_s = delay_s
        self._healthy = healthy

    async def healthy(self) -> bool:
        return self._healthy

    async def complete(self, request: ModelRequest) -> ModelResponse:
        await asyncio.sleep(self.delay_s)
        if self.failure is not None:
            raise ModelError(self.failure)
        agent = {TACTICAL_SYSTEM: "tactical", COMMS_SYSTEM: "comms"}.get(request.system, "selector")
        return ModelResponse(text=self.replies[agent], prompt_tokens=10, completion_tokens=5)
