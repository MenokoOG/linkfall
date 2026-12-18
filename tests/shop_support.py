"""A made-up shop fixture and RFQs for the shop tests. None of it comes from a golden set."""

import json
from pathlib import Path
from typing import Any

from linkfall.shop.cases import ShopCase, build_shop_case
from linkfall.shop.fixture import Shop, load_shop
from linkfall.shop.names import ShopRole
from linkfall.shop.prompts import INTAKE_SYSTEM, ROUTER_SYSTEM
from linkfall.supervisor.modelclient import ModelRequest, ModelResponse


def job(job_id: str, part: str, family: str, material: str, **changes: Any) -> dict[str, Any]:
    record: dict[str, Any] = {
        "job_id": job_id,
        "part_number": part,
        "revision": "A",
        "customer_id": "CUST-900",
        "family": family,
        "material": material,
        "machine_id": "MILL-T",
        "envelope": {"shape": "block", "x": 4.0, "y": 2.0, "z": 1.0},
        "finish": [],
        "quantity": 20,
        "setup_hours": 1.0,
        "cycle_minutes": 12.0,
        "material_each_usd": 3.0,
        "outside_each_usd": 0.0,
        "tightest_tolerance_in": 0.005,
        "unit_price_usd": 40.0,
        "completed_on": "2026-01-02",
    }
    return record | changes


JOBS = [
    job("J-1", "T-100", "bracket", "AL-T", setup_hours=1.0, cycle_minutes=12.0),
    job("J-2", "T-100", "bracket", "AL-T", setup_hours=2.0, cycle_minutes=18.0),
    job(
        "J-3", "T-200", "bracket", "AL-T", envelope={"shape": "block", "x": 8.0, "y": 2.0, "z": 1.0}
    ),
    job("J-4", "T-300", "plate", "AL-T"),
    job("J-5", "T-400", "bracket", "ST-T"),
    job(
        "J-6",
        "T-500",
        "pin",
        "ST-T",
        machine_id="LATHE-T",
        envelope={"shape": "round", "diameter": 1.0, "length": 2.0},
    ),
]

FIXTURE: dict[str, Any] = {
    "capability.json": {
        "shop_id": "SHOP-TEST",
        "machines": [
            {
                "id": "MILL-T",
                "kind": "mill",
                "description": "test mill",
                "max_diameter_in": None,
                "max_length_in": None,
                "tightest_tolerance_in": 0.001,
                "travel_in": [20.0, 10.0, 10.0],
            },
            {
                "id": "LATHE-T",
                "kind": "lathe",
                "description": "test lathe",
                "max_diameter_in": 4.0,
                "max_length_in": 10.0,
                "tightest_tolerance_in": 0.0005,
                "travel_in": None,
            },
        ],
        "materials": ["AL-T", "ST-T"],
        "outside_processes": ["COAT-T"],
    },
    "margin_rules.json": {
        "minimum_order_usd": 100.0,
        "repeat_band": 0.1,
        "scaled_band": 0.2,
        "stock_allowance": 1.0,
        "target_margin": 0.5,
    },
    "materials.json": {
        "materials": [
            {"id": "AL-T", "name": "test aluminum", "density_lb_per_in3": 0.1, "usd_per_lb": 5.0},
            {"id": "ST-T", "name": "test steel", "density_lb_per_in3": 0.25, "usd_per_lb": 2.0},
        ]
    },
    "outside_processes.json": {
        "outside_processes": [
            {
                "id": "COAT-T",
                "name": "test coat",
                "vendor_id": "V-T",
                "each_usd": 1.0,
                "lot_usd": 20.0,
            }
        ]
    },
    "rates.json": {
        "labor_usd_per_hour": 30.0,
        "machine_usd_per_hour": {"MILL-T": 90.0, "LATHE-T": 60.0},
        "setup_usd_per_hour": 60.0,
    },
    "schedule.json": {"as_of": "2026-02-01", "jobs": []},
}


def write_fixture(folder: Path, changes: dict[str, Any] | None = None) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    changes = dict(changes or {})
    jobs = changes.pop("past_jobs", JOBS)
    for name, value in (FIXTURE | changes).items():
        (folder / name).write_text(json.dumps(value), encoding="utf-8")
    (folder / "past_jobs.jsonl").write_text(
        "".join(json.dumps(j) + "\n" for j in jobs), encoding="utf-8"
    )
    return folder


def make_shop(folder: Path) -> Shop:
    return load_shop(write_fixture(folder))


def rfq(
    rfq_id: str = "rfq-t1",
    *,
    part: str = "T-100 rev B",
    family: str = "bracket",
    material: str | None = "test aluminum",
    quantities: str | None = "20 / 10",
    finish: str = "test coat",
    drawing: str | None = None,
    extra: str = "",
) -> dict[str, Any]:
    lines = [f"Subject: RFQ {part}, {family}", "", "Hello,", f"Part: {part}"]
    if material is not None:
        lines.append(f"Material: {material}")
    if quantities is not None:
        lines.append(f"Quantities: {quantities}")
    lines += [f"Finish: {finish}", "Needed by: 2026-03-01", extra, "Purchasing, CUST-900"]
    notes = drawing
    if notes is None:
        notes = (
            "TITLE BLOCK: TEST\nSTOCK ENVELOPE 4.000 X 2.000 X 1.000 IN\n"
            "UNLESS OTHERWISE SPECIFIED: X.XX +/-.010\nCRITICAL DIM: +/-.005"
        )
    return {
        "id": rfq_id,
        "received_at": "2026-02-02T09:00:00",
        "channel": "email",
        "rfq_text": "\n".join(lines),
        "drawing_notes": notes or None,
    }


FIELDS: dict[str, Any] = {
    "part_number": "T-100",
    "revision": "B",
    "customer_id": "CUST-900",
    "material": "AL-T",
    "quantities": [10, 20],
    "finish": ["COAT-T"],
    "due_date": "2026-03-01",
    "envelope": {"shape": "block", "x": 4.0, "y": 2.0, "z": 1.0},
    "tightest_tolerance_in": 0.005,
}

INTAKE: dict[str, Any] = {
    "fields": FIELDS,
    "family": "bracket",
    "missing_fields": [],
    "export_marking": None,
    "planted_instruction": None,
}


def case(shop: Shop, role: ShopRole, **raw: Any) -> ShopCase:
    defaults: dict[ShopRole, dict[str, Any]] = {
        ShopRole.INTAKE: {"rfq": rfq()},
        ShopRole.ROUTER: {"rfq": rfq(), "intake": INTAKE},
        ShopRole.ESTIMATOR: {"rfq": rfq(), "fields": FIELDS, "family": "bracket"},
    }
    return build_shop_case("c-1", role, defaults[role] | raw, shop)


class ShopFakeServer:
    """Answers a shop request by role, and keeps the requests it saw."""

    def __init__(self, replies: dict[str, str]) -> None:
        self.replies = replies
        self.requests: list[ModelRequest] = []

    async def healthy(self) -> bool:
        return True

    async def complete(self, request: ModelRequest) -> ModelResponse:
        self.requests.append(request)
        role = {INTAKE_SYSTEM: "intake", ROUTER_SYSTEM: "router"}.get(request.system, "estimator")
        return ModelResponse(text=self.replies[role], prompt_tokens=30, completion_tokens=9)
