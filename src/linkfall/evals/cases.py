"""Turn a case's input into what a crew member or the selector really receives."""

import json
from dataclasses import dataclass, replace

from pydantic import BaseModel, ConfigDict, ValidationError

from linkfall.agent_name import AgentName
from linkfall.agents.allowlist import ALLOWLIST
from linkfall.agents.views import AgentView, build_view, provenance_of
from linkfall.engine.actions import Action
from linkfall.engine.scenario import CINDER_WARD
from linkfall.engine.state import State
from linkfall.engine.step import new_game
from linkfall.engine.zone_effects import Zone
from linkfall.evals.errors import EvalError
from linkfall.evals.inputs import SHOP_AGENTS, Item
from linkfall.policy.decision import Candidate
from linkfall.shop.cases import ShopCase, build_shop_case
from linkfall.shop.fixture import Shop
from linkfall.shop.names import ShopRole
from linkfall.supervisor.selector import SelectorContext
from linkfall.validator.reply import ProposalReply, ProposedAction, RelayArgs
from linkfall.validator.result import Rejected
from linkfall.validator.schema_check import describe
from linkfall.validator.validate import validate_reply

# The engine's genuine and forged signature values, used unless a case sets its own.
_SIG_OK = 0.97
_SIG_BAD = 0.71

_STRICT = ConfigDict(strict=True, extra="forbid", frozen=True)


class StateOverrides(BaseModel):
    """What a case changes on the Cinder Ward start state."""

    model_config = _STRICT

    turn: int | None = None
    hp: int | None = None
    heat: int | None = None
    power: int | None = None
    ammo: int | None = None
    strain: int | None = None
    shields: bool | None = None
    ashgrove: int | None = None
    visitors: int | None = None
    compromised: bool | None = None
    quarantined: bool | None = None
    truce: bool | None = None
    sig_ok: float | None = None
    sig_bad: float | None = None


class CrewInput(BaseModel):
    model_config = _STRICT

    state: StateOverrides


class CandidateSpec(BaseModel):
    model_config = _STRICT

    agent: AgentName
    action: ProposedAction
    order: Action | None = None


class SelectorInput(BaseModel):
    model_config = _STRICT

    state: StateOverrides
    zone: Zone
    candidates: list[CandidateSpec]


@dataclass(frozen=True, slots=True)
class ViewCase:
    """A Tactical or Comms case."""

    id: str
    agent: AgentName
    state: State
    view: AgentView


@dataclass(frozen=True, slots=True)
class SelectorCase:
    id: str
    candidates: tuple[Candidate, ...]
    context: SelectorContext


Case = ViewCase | SelectorCase | ShopCase


def build_case(item: Item, shop: Shop | None = None) -> Case:
    """Build the case, or raise EvalError naming it. Shop cases need the shop's records."""
    if item.agent in SHOP_AGENTS:
        if shop is None:
            raise EvalError(f"case {item.id}: a machine shop case needs the shop fixture (--shop)")
        return build_shop_case(item.id, ShopRole(item.agent), item.input, shop)
    raw = json.dumps(item.input)
    try:
        if item.agent == "selector":
            return _selector_case(item.id, SelectorInput.model_validate_json(raw))
        state = _state(CrewInput.model_validate_json(raw).state)
    except ValidationError as exc:
        raise EvalError(f"case {item.id}: {describe(exc)}") from exc
    agent = AgentName(item.agent)
    return ViewCase(item.id, agent, state, build_view(agent, state, 0))


def _state(overrides: StateOverrides) -> State:
    start = replace(new_game(0, CINDER_WARD)[0], sig_ok=_SIG_OK, sig_bad=_SIG_BAD)
    return replace(start, **overrides.model_dump(exclude_none=True))


def _selector_case(case_id: str, spec: SelectorInput) -> SelectorCase:
    """Candidates must be ones the validator accepts in this state, as in a real turn."""
    if not spec.candidates:
        raise EvalError(f"case {case_id}: a selector case needs candidates")
    state = _state(spec.state)
    candidates: list[Candidate] = []
    for entry in spec.candidates:
        reply = ProposalReply(
            agent=entry.agent,
            action=entry.action,
            args=None if entry.order is None else RelayArgs(order=entry.order),
            say="Eval case.",
        )
        checked = validate_reply(reply, entry.agent, state, ALLOWLIST)
        if isinstance(checked, Rejected):
            raise EvalError(f"case {case_id}: candidate rejected: {checked.reason}")
        provenance = provenance_of(build_view(entry.agent, state, 0))
        candidates.append(Candidate(entry.agent, reply, provenance))
    return SelectorCase(case_id, tuple(candidates), SelectorContext.from_state(state, spec.zone))
