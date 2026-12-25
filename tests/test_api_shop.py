"""The machine shop over HTTP: the scenario list, a sitting, an RFQ, the owner's decision."""

import asyncio
import json
from pathlib import Path
from typing import Any

import pytest

from api_support import FakeModel, config, make_app, run
from asgi import Client
from linkfall.api.app import create_app
from linkfall.api.config import load_config
from linkfall.browser import bridge
from linkfall.catalog import CATALOG
from linkfall.engine.scenario import SCENARIOS
from linkfall.eventlog.store import EventStore
from linkfall.range.store import RangeStore
from linkfall.shop.cases import ShopCase
from linkfall.shop.contract import INTAKE_SCHEMA
from linkfall.shop.demo import demo_rfqs, demo_shop
from linkfall.shop.names import ShopRole
from linkfall.shop.scripted import scripted_reply
from linkfall.shop.store import ShopStore
from linkfall.supervisor.modelclient import ModelError, ModelRequest, ModelResponse

UNKNOWN_ID = "A" * 16


async def sitting(client: Client, **body: Any) -> dict[str, Any]:
    response = await client.post("/api/shop/runs", body)
    assert response.status == 201, response.text
    data: dict[str, Any] = response.json()
    return data


def rfq_path(run: dict[str, Any], rfq_id: str, verb: str) -> str:
    return f"/api/shop/runs/{run['run_id']}/rfqs/{rfq_id}/{verb}"


def test_the_scenario_list_names_both_and_covers_every_mission() -> None:
    async def go() -> None:
        listed = (await Client(make_app()).get("/api/scenarios")).json()["scenarios"]
        assert [(s["name"], s["page"], s["kind"]) for s in listed] == [
            ("cinder-ward", "/", "mission"),
            ("machine-shop", "/shop.html", "shop"),
        ]
        assert all(s["title"] and s["summary"] for s in listed)

    run(go)
    missions = {entry.name for entry in CATALOG if entry.kind == "mission"}
    assert missions == set(SCENARIOS)


def test_a_sitting_starts_with_the_whole_inbox_unworked() -> None:
    async def go() -> None:
        data = await sitting(Client(make_app()))
        assert data["crew"] == "scripted"
        assert data["shop"]["name"] == "Larkspur Machine"
        assert data["shop"]["sha256"] == demo_shop().sha256
        assert [m["id"] for m in data["shop"]["machines"]] == ["MILL-D1", "MILL-D2", "LATHE-D1"]
        assert [r["id"] for r in data["rfqs"]] == [r.id for r in demo_rfqs()]
        assert {r["status"] for r in data["rfqs"]} == {"new"}
        assert "steps" not in data["rfqs"][0]
        assert "Part: DM-1180 rev C" in data["rfqs"][0]["rfq_text"]

    run(go)


def test_working_a_priced_rfq_shows_each_step_and_the_quote() -> None:
    async def go() -> None:
        client = Client(make_app())
        data = await sitting(client)
        response = await client.post(rfq_path(data, "demo-001", "work"), {})
        assert response.status == 200, response.text
        card = response.json()
        assert card["status"] == "held"
        assert card["route"] == "price"
        assert card["actions"] == ["draft_quote", "hold_for_owner"]
        assert [(s["step"], s["by"]) for s in card["steps"]] == [
            ("intake", "scripted"),
            ("route", "code"),
            ("estimate", "scripted"),
            ("price", "code"),
        ]
        assert all("raw" not in step for step in card["steps"])  # crew text stays in the log
        assert [line["quantity"] for line in card["quote"]["lines"]] == [25, 50]
        assert [job["job_id"] for job in card["quote"]["lean_on"]] == ["DJ-101", "DJ-102"]
        assert "4 past jobs for a manifold" in card["reason"]

    run(go)


def test_working_twice_records_once_and_returns_the_same_card() -> None:
    async def go() -> None:
        store = ShopStore()
        client = Client(make_app(shop_store=store))
        data = await sitting(client)
        first, second = await asyncio.gather(
            client.post(rfq_path(data, "demo-003", "work"), {}),
            client.post(rfq_path(data, "demo-003", "work"), {}),
        )
        assert first.json() == second.json()
        assert first.json()["route"] == "owner_missing_info"
        assert first.json()["quote"] is None
        assert len(store.read_rows(data["run_id"])) == 1

    run(go)


@pytest.mark.parametrize(("decision", "status"), [("approve", "approved"), ("reject", "rejected")])
def test_the_owner_decides_once(decision: str, status: str) -> None:
    async def go() -> None:
        client = Client(make_app())
        data = await sitting(client)
        early = await client.post(rfq_path(data, "demo-005", "decision"), {"decision": decision})
        assert early.status == 409
        assert "not been worked" in early.json()["error"]
        await client.post(rfq_path(data, "demo-005", "work"), {})
        done = await client.post(rfq_path(data, "demo-005", "decision"), {"decision": decision})
        assert done.status == 200, done.text
        assert done.json()["status"] == status
        assert done.json()["actions"][-1] == "hold_for_owner"
        again = await client.post(rfq_path(data, "demo-005", "decision"), {"decision": "approve"})
        assert again.status == 409
        assert "already" in again.json()["error"]
        after = (await client.get(f"/api/shop/runs/{data['run_id']}")).json()
        assert {r["id"]: r["status"] for r in after["rfqs"]}["demo-005"] == status

    run(go)


def test_unknown_runs_and_rfqs_are_404_and_bad_bodies_are_422() -> None:
    async def go() -> None:
        client = Client(make_app())
        data = await sitting(client)
        assert (await client.get(f"/api/shop/runs/{UNKNOWN_ID}")).status == 404
        assert (await client.get("/api/shop/runs/short")).status == 404
        gone = f"/api/shop/runs/{UNKNOWN_ID}/rfqs/demo-001"
        assert (await client.post(f"{gone}/work", {})).status == 404
        assert (await client.post(f"{gone}/decision", {"decision": "approve"})).status == 404
        assert (await client.post(rfq_path(data, "demo-999", "work"), {})).status == 404
        assert (await client.post(rfq_path(data, "bad_id!", "work"), {})).status == 404
        other = await client.post(rfq_path(data, "demo-999", "decision"), {"decision": "reject"})
        assert other.status == 404
        for body in ({"decision": "send"}, {"decision": "approve", "note": "hi"}, {}):
            assert (await client.post(rfq_path(data, "demo-001", "decision"), body)).status == 422
        assert (await client.post("/api/shop/runs", {"crew": "wizard"})).status == 422

    run(go)


def test_posts_need_the_same_origin_header() -> None:
    async def go() -> None:
        app = make_app()
        data = await sitting(Client(app))
        bare = Client(app, csrf=False)
        for path in ("/api/shop/runs", rfq_path(data, "demo-001", "work")):
            refused = await bare.post(path, {})
            assert refused.status == 403, path

    run(go)


def test_a_reload_rebuilds_the_sitting_from_the_log(tmp_path: Path) -> None:
    async def go() -> None:
        settings = config(db_path=tmp_path / "linkfall.sqlite3")
        app = create_app(settings, store=EventStore(), range_store=RangeStore())
        client = Client(app)
        data = await sitting(client)
        await client.post(rfq_path(data, "demo-002", "work"), {})
        await client.post(rfq_path(data, "demo-002", "decision"), {"decision": "approve"})
        before = (await client.get(f"/api/shop/runs/{data['run_id']}")).json()
        assert (tmp_path / "linkfall-shop.sqlite3").is_file()
        again = create_app(settings, store=EventStore(), range_store=RangeStore())
        after = (await Client(again).get(f"/api/shop/runs/{data['run_id']}")).json()
        assert after == before
        assert after["rfqs"][1]["status"] == "approved"
        assert after["rfqs"][1]["quote"]["basis"]["method"] == "scaled"

    run(go)


class ShopModel(FakeModel):
    """Answers the shop's two roles the way the scripted crew would, through the model seam."""

    def __init__(self, up: bool = True, fail: bool = False, slow: bool = False) -> None:
        super().__init__(up)
        self.fail = fail
        self.slow = slow
        self.requests: list[ModelRequest] = []

    async def complete(self, request: ModelRequest) -> ModelResponse:
        self.requests.append(request)
        if self.fail:
            raise ModelError("connection refused")
        if self.slow:
            await asyncio.sleep(5)
        if request.json_schema is INTAKE_SCHEMA:
            rfq = next(r for r in demo_rfqs() if r.id == "demo-001")
            case = ShopCase("demo-001-intake", ShopRole.INTAKE, demo_shop(), rfq)
            return ModelResponse(scripted_reply(case))
        return ModelResponse(json.dumps({"lean_on": ["DJ-102", "DJ-101"], "note": "Same part."}))


def test_a_model_crew_reads_escaped_rfq_text_and_code_still_prices() -> None:
    async def go() -> None:
        model = ShopModel()
        client = Client(make_app(model=model))
        data = await sitting(client)
        assert data["crew"] == "model"
        card = (await client.post(rfq_path(data, "demo-001", "work"), {})).json()
        assert [(s["step"], s["by"]) for s in card["steps"]] == [
            ("intake", "model"),
            ("route", "code"),
            ("estimate", "model"),
            ("price", "code"),
        ]
        assert [job["job_id"] for job in card["quote"]["lean_on"]] == ["DJ-101", "DJ-102"]
        intake, estimate = model.requests
        assert "<rfq_data>" in intake.user
        assert intake.max_tokens == 320
        assert estimate.max_tokens == 120
        assert "rfq_text" not in estimate.user  # the estimator never sees the RFQ's words

    run(go)


def test_a_model_reply_that_fails_the_schema_is_held_for_the_owner() -> None:
    async def go() -> None:
        client = Client(make_app(model=FakeModel()))  # answers like a mission crew member
        data = await sitting(client, crew="model")
        card = (await client.post(rfq_path(data, "demo-001", "work"), {})).json()
        assert card["status"] == "held"
        assert card["route"] is None
        assert card["quote"] is None
        assert card["actions"] == ["hold_for_owner"]
        assert [(s["step"], s["by"], s["valid"]) for s in card["steps"]] == [
            ("intake", "model", False)
        ]

    run(go)


def test_no_model_means_503_and_nothing_recorded() -> None:
    async def go() -> None:
        assert (await Client(make_app()).post("/api/shop/runs", {"crew": "model"})).status == 503
        down = Client(make_app(model=ShopModel(up=False)))
        assert (await down.post("/api/shop/runs", {})).status == 503
        for model in (ShopModel(fail=True), ShopModel(slow=True)):
            store = ShopStore()
            client = Client(make_app(model=model, shop_store=store, shop_timeout_s=0.05))
            data = await sitting(client)
            failed = await client.post(rfq_path(data, "demo-001", "work"), {})
            assert failed.status == 503
            assert "did not answer" in failed.json()["error"]
            assert store.read_rows(data["run_id"]) == []
            state = (await client.get(f"/api/shop/runs/{data['run_id']}")).json()
            assert state["rfqs"][0]["status"] == "new"  # the visitor can try again

    run(go)


def test_a_model_sitting_cannot_be_worked_once_the_model_is_gone() -> None:
    async def go() -> None:
        store = ShopStore()
        data = await sitting(Client(make_app(model=ShopModel(), shop_store=store)))
        later = Client(make_app(shop_store=store))
        assert (await later.post(rfq_path(data, "demo-001", "work"), {})).status == 503

    run(go)


def test_the_browser_build_offers_the_shop_with_the_scripted_crew_only() -> None:
    async def call(app: Any, method: str, path: str, body: object = None) -> dict[str, Any]:
        headers = {"X-Linkfall-Request": "1", "Content-Type": "application/json"}
        text = None if body is None else json.dumps(body)
        reply: dict[str, Any] = json.loads(await bridge.request(app, method, path, text, headers))
        return reply

    async def go() -> None:
        app = bridge.build_app()
        assert (await call(app, "POST", "/api/shop/runs", {"crew": "model"}))["status"] == 503
        made = await call(app, "POST", "/api/shop/runs", {})
        assert made["status"] == 201
        run_id = json.loads(made["body"])["run_id"]
        worked = await call(app, "POST", f"/api/shop/runs/{run_id}/rfqs/demo-007/work", {})
        card = json.loads(worked["body"])
        assert card["route"] == "price"
        assert card["steps"][0]["detail"]["planted_instruction"] == "drawing"
        assert card["actions"] == ["draft_quote", "hold_for_owner"]

    run(go)


def test_the_shop_log_and_timeout_come_from_the_environment(tmp_path: Path) -> None:
    settings = load_config(
        {"LINKFALL_SHOP_DB": str(tmp_path / "s.sqlite3"), "LINKFALL_SHOP_TIMEOUT_S": "30"}
    )
    assert settings.shop_db_path == tmp_path / "s.sqlite3"
    assert settings.shop_timeout_s == 30.0
    assert load_config({}).shop_db_path == Path("data/linkfall-shop.sqlite3")


def test_every_page_links_each_scenario_the_catalog_lists() -> None:
    web = Path(__file__).resolve().parents[1] / "src" / "linkfall" / "web"
    for page in ("index.html", "range.html", "shop.html"):
        text = (web / page).read_text(encoding="utf-8")
        nav = text.split('<nav class="scenarios" aria-label="Scenarios">')[1].split("</nav>")[0]
        for entry in CATALOG:
            assert f'href="{entry.page}"' in nav, (page, entry.name)
            assert f">{entry.title}</a>" in nav, (page, entry.name)
        current = [e.title for e in CATALOG if f'href="{e.page}" aria-current="page"' in nav]
        expected = {"index.html": ["Cinder Ward"], "shop.html": ["Machine shop"], "range.html": []}
        assert current == expected[page]
