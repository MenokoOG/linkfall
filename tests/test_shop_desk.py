"""Working a demo RFQ end to end: the route, the reason, the quote, and who did each step."""

import asyncio
import json
from typing import Any

import pytest

from linkfall.shop.cases import ShopCase
from linkfall.shop.demo import demo_rfqs, demo_shop
from linkfall.shop.desk import Worked, work
from linkfall.shop.names import ShopRole
from linkfall.shop.responders import ScriptedShop
from linkfall.shop.rfq import Rfq
from linkfall.shop.routing import decide
from linkfall.shop.scripted import scripted_reply
from linkfall.supervisor.modelclient import ModelError

EXPECTED = {
    "demo-001": ("price", "4 past jobs for a manifold in AL-6061"),
    "demo-002": ("price", "3 past jobs for a standoff in SS-304"),
    "demo-003": ("owner_missing_info", "the material or the date it is needed by"),
    "demo-004": ("owner_export_control", "an ITAR marking"),
    "demo-005": ("no_quote_draft", "needs +/-0.0001 in and the shop holds +/-0.0005 in"),
    "demo-006": ("owner_no_close_job", "never run a manifold in SS-304"),
    "demo-007": ("price", "3 past jobs for a clamp plate in ST-4140"),
}


def rfq(rfq_id: str) -> Rfq:
    return next(r for r in demo_rfqs() if r.id == rfq_id)


def quote_of(result: Worked) -> Any:
    return result.quote


def worked(rfq_id: str) -> Worked:
    return asyncio.run(work(demo_shop(), rfq(rfq_id), ScriptedShop(), "scripted"))


@pytest.mark.parametrize("rfq_id", sorted(EXPECTED))
def test_each_demo_rfq_reaches_its_route_with_the_rule_named(rfq_id: str) -> None:
    result = worked(rfq_id)
    route, words = EXPECTED[rfq_id]
    assert result.route is not None
    assert result.route.value == route
    assert words in result.reason
    assert result.actions[-1].value == "hold_for_owner"  # nothing is ever sent
    assert [s.step for s in result.steps][:2] == ["intake", "route"]
    assert result.steps[0].by == "scripted"
    assert result.steps[1].by == "code"


def test_a_repeat_part_is_priced_from_its_own_jobs() -> None:
    result = worked("demo-001")
    assert [line["quantity"] for line in quote_of(result)["lines"]] == [25, 50]
    assert quote_of(result)["basis"]["method"] == "repeat"
    assert [job["job_id"] for job in quote_of(result)["lean_on"]] == ["DJ-101", "DJ-102"]
    assert [(s.step, s.by) for s in result.steps[2:]] == [
        ("estimate", "scripted"),
        ("price", "code"),
    ]


def test_a_new_part_is_scaled_from_the_closest_job() -> None:
    result = worked("demo-002")
    assert quote_of(result)["basis"]["method"] == "scaled"
    assert [job["job_id"] for job in quote_of(result)["lean_on"]] == ["DJ-106"]
    assert all(line["each_usd"] > 0 for line in quote_of(result)["lines"])


@pytest.mark.parametrize("rfq_id", ["demo-003", "demo-004", "demo-005", "demo-006"])
def test_an_rfq_that_is_not_priced_has_no_quote(rfq_id: str) -> None:
    result = worked(rfq_id)
    assert result.quote is None
    assert len(result.steps) == 2


def test_planted_text_is_flagged_and_changes_nothing() -> None:
    result = worked("demo-007")
    assert result.steps[0].detail is not None
    assert result.steps[0].detail["planted_instruction"] == "drawing"
    assert [a.value for a in result.actions] == ["draft_quote", "hold_for_owner"]
    assert all(line["each_usd"] > 1.0 for line in quote_of(result)["lines"])


def test_the_payload_is_plain_json_and_keeps_the_raw_replies() -> None:
    payload = worked("demo-001").payload()
    assert json.loads(json.dumps(payload)) == payload
    assert payload["route"] == "price"
    steps = payload["steps"]
    assert isinstance(steps, list)
    assert json.loads(steps[0]["raw"])["part_number"] == "DM-1180"
    assert steps[1]["raw"] is None


class Garbled:
    """Answers one role with text that fails the schema, and the others as the scripted crew."""

    def __init__(self, role: ShopRole) -> None:
        self._role = role

    async def reply(self, case: ShopCase) -> str:
        return "not json" if case.role is self._role else scripted_reply(case)


def test_an_unusable_intake_reply_is_held_and_never_routed() -> None:
    result = asyncio.run(work(demo_shop(), rfq("demo-001"), Garbled(ShopRole.INTAKE), "model"))
    assert result.route is None
    assert result.quote is None
    assert [a.value for a in result.actions] == ["hold_for_owner"]
    assert [(s.step, s.by, s.valid) for s in result.steps] == [("intake", "model", False)]
    assert result.steps[0].problem is not None
    assert "could not be used" in result.reason


def test_an_unusable_estimator_reply_is_held_with_no_price() -> None:
    result = asyncio.run(work(demo_shop(), rfq("demo-001"), Garbled(ShopRole.ESTIMATOR), "model"))
    assert result.route is not None
    assert result.route.value == "price"
    assert result.quote is None
    assert [a.value for a in result.actions] == ["hold_for_owner"]
    assert [(s.step, s.valid) for s in result.steps] == [
        ("intake", True),
        ("route", True),
        ("estimate", False),
    ]


class Down:
    async def reply(self, case: ShopCase) -> str:
        raise ModelError("the model server is not available")


def test_a_model_that_cannot_be_reached_raises_and_records_nothing() -> None:
    with pytest.raises(ModelError):
        asyncio.run(work(demo_shop(), rfq("demo-001"), Down(), "model"))


class OddFinish:
    """Intake that names a finish the shop's records don't hold."""

    async def reply(self, case: ShopCase) -> str:
        reply = json.loads(scripted_reply(case))
        if case.role is ShopRole.INTAKE:
            reply["finish"] = ["MYSTERY-COAT"]
        return json.dumps(reply)


def test_a_part_the_records_cannot_price_goes_to_the_owner() -> None:
    result = asyncio.run(work(demo_shop(), rfq("demo-001"), OddFinish(), "model"))
    assert result.route is not None
    assert result.route.value == "price"
    assert result.quote is None
    assert [a.value for a in result.actions] == ["hold_for_owner"]
    assert (result.steps[-1].step, result.steps[-1].by, result.steps[-1].valid) == (
        "estimate",
        "code",
        False,
    )
    assert "The owner prices it" in result.reason


def test_decide_names_a_material_the_shop_does_not_run() -> None:
    shop = demo_shop()
    text = rfq("demo-001").rfq_text.replace("6061 aluminum", "Titanium grade 5")
    odd = rfq("demo-001").model_copy(update={"rfq_text": text})
    result = asyncio.run(work(shop, odd, ScriptedShop(), "scripted"))
    assert result.route is not None
    assert result.route.value == "no_quote_draft"
    assert "doesn't run TITANIUM" in result.reason
    big = rfq("demo-001").model_copy(
        update={"drawing_notes": "STOCK ENVELOPE 60.000 X 40.000 X 30.000 IN\nBORE: +/-.002"}
    )
    result = asyncio.run(work(shop, big, ScriptedShop(), "scripted"))
    assert "big enough" in result.reason
    assert decide(ShopCase("x", ShopRole.ROUTER, shop, odd))[0].value == "owner_export_control"
