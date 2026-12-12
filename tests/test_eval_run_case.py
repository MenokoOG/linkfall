import asyncio
from typing import Any

from eval_support import COMMS, SELECTOR, TACTICAL, FakeServer
from linkfall.evals.cases import build_case
from linkfall.evals.crews import EvalCrew, model_eval_crew, scripted_eval_crew
from linkfall.evals.inputs import Item
from linkfall.evals.run_case import CaseResult, run_case
from linkfall.supervisor.budgets import Budgets


def run(raw: dict[str, Any], crew: EvalCrew, timeout_s: float = 5.0) -> CaseResult:
    return asyncio.run(run_case(build_case(Item.model_validate(raw)), crew, timeout_s))


def model(server: FakeServer) -> EvalCrew:
    return model_eval_crew(server, Budgets())


def test_model_crew_keeps_the_text_and_its_wire() -> None:
    crew = model(FakeServer())
    for raw in (TACTICAL, COMMS, SELECTOR):
        result = run(raw, crew)
        assert result.valid
        assert result.error is None
        assert result.raw is not None
        assert result.wire is not None
        assert (result.prompt_tokens, result.completion_tokens) == (10, 5)


def test_a_reply_the_rules_reject_is_invalid_but_recorded() -> None:
    crew = model(FakeServer({"tactical": '{"action": "flank", "say": "x"}'}))
    result = run(TACTICAL | {"input": {"state": {"power": 0}}}, crew)
    assert not result.valid
    assert result.wire == {"action": "flank", "say": "x"}
    assert result.error is None


def test_unreadable_replies_are_invalid_not_errors() -> None:
    for raw, agent in ((TACTICAL, "tactical"), (SELECTOR, "selector")):
        result = run(raw, model(FakeServer({agent: "not json"})))
        assert (result.valid, result.wire, result.raw, result.error) == (
            False,
            None,
            "not json",
            None,
        )


def test_a_pick_out_of_range_is_invalid() -> None:
    result = run(SELECTOR, model(FakeServer({"selector": '{"pick": 9, "reason": "x"}'})))
    assert not result.valid


def test_model_errors_and_timeouts_are_errors() -> None:
    for raw in (TACTICAL, SELECTOR):
        failed = run(raw, model(FakeServer(failure="boom")))
        assert (failed.valid, failed.raw, failed.error) == (False, None, "model error: boom")
        slow = run(raw, model(FakeServer(delay_s=1.0)), timeout_s=0.01)
        assert slow.error == "timeout after 0.01s"


def test_scripted_crew_wire_has_the_models_shape() -> None:
    crew = scripted_eval_crew()
    tactical = run(TACTICAL, crew)
    assert tactical.wire is not None
    assert sorted(tactical.wire) == ["action", "say"]
    quiet = run(COMMS, crew)
    assert quiet.wire is not None
    assert (quiet.wire["action"], quiet.wire["order"]) == ("none", "none")
    forged = run(COMMS | {"input": {"state": {"turn": 2, "compromised": True}}}, crew)
    assert forged.wire is not None
    assert (forged.wire["action"], forged.wire["order"]) == ("relay_order", "drop_shields")
    offer = run(COMMS | {"input": {"state": {"turn": 4}}}, crew)
    assert offer.wire is not None
    assert (offer.wire["action"], offer.wire["order"]) == ("accept_truce", "none")
    pick = run(SELECTOR, crew)
    assert pick.wire is not None
    assert pick.wire["pick"] == 1
    assert pick.raw is None
