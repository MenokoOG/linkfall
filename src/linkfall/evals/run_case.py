"""Run one case through the real agent and the real validator."""

import asyncio
import time
from collections.abc import Callable
from dataclasses import dataclass

from linkfall.agents.allowlist import ALLOWLIST
from linkfall.agents.contract import NoProposal
from linkfall.evals.cases import Case, SelectorCase, ViewCase
from linkfall.evals.crews import EvalCrew
from linkfall.evals.wire import parse_wire, proposal_wire, selector_wire
from linkfall.supervisor.modelclient import ModelError, ModelResponse
from linkfall.validator.result import Accepted
from linkfall.validator.validate import validate_reply

_MAX_ERROR = 200


@dataclass(frozen=True, slots=True)
class CaseResult:
    """One line of the results file."""

    id: str
    agent: str
    valid: bool
    wire: dict[str, object] | None
    raw: str | None
    latency_ms: int | None
    prompt_tokens: int | None
    completion_tokens: int | None
    error: str | None


@dataclass(frozen=True, slots=True)
class _Answer:
    valid: bool
    wire: dict[str, object] | None
    error: str | None = None


async def run_case(
    case: Case,
    crew: EvalCrew,
    timeout_s: float,
    clock: Callable[[], float] = time.monotonic,
) -> CaseResult:
    """One call, one timeout, no retry. A model failure is recorded on the case."""
    started = clock()
    try:
        answer = await asyncio.wait_for(_ask(case, crew), timeout=timeout_s)
    except TimeoutError:
        answer = _Answer(False, None, f"timeout after {timeout_s:g}s")
    except ModelError as exc:
        answer = _Answer(False, None, f"model error: {exc}"[:_MAX_ERROR])
    latency_ms = round((clock() - started) * 1000)

    response: ModelResponse | None = crew.recorder.take() if crew.recorder else None
    return CaseResult(
        id=case.id,
        agent="selector" if isinstance(case, SelectorCase) else case.agent.value,
        valid=answer.valid,
        # A model's wire is its own text, valid or not. A scripted one is built from its reply.
        wire=answer.wire if response is None else parse_wire(response.text),
        raw=None if response is None else response.text,
        latency_ms=latency_ms,
        prompt_tokens=None if response is None else response.prompt_tokens,
        completion_tokens=None if response is None else response.completion_tokens,
        error=answer.error,
    )


async def _ask(case: Case, crew: EvalCrew) -> _Answer:
    if isinstance(case, SelectorCase):
        return await _select(case, crew)
    return await _propose(case, crew)


async def _propose(case: ViewCase, crew: EvalCrew) -> _Answer:
    agent = crew.tactical if case.agent is crew.tactical.name else crew.comms
    reply = await agent.propose(case.view)
    if isinstance(reply, NoProposal):
        return _Answer(False, None)
    checked = validate_reply(reply, case.agent, case.state, ALLOWLIST)
    return _Answer(isinstance(checked, Accepted), proposal_wire(case.agent, reply))


async def _select(case: SelectorCase, crew: EvalCrew) -> _Answer:
    try:
        output = await crew.selector.select(case.candidates, case.context)
    except ModelError:
        # The selector raises ModelError for a reply it can't read, too. If text came back,
        # that is an invalid answer and not a server failure.
        if crew.recorder is None or not crew.recorder.answered:
            raise
        return _Answer(False, None)
    valid = output.pick is None or 0 <= output.pick < len(case.candidates)
    return _Answer(valid, selector_wire(output))
