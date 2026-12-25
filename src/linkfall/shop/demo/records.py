"""Larkspur Machine: an invented four-person shop. Every number here is made up.

The records are Python so the browser build can ship them (it carries only .py files) and so
nothing has to read a folder inside the checkout.
"""

import hashlib
from functools import cache
from typing import Any, Final

from linkfall.engine.fingerprint import canonical_json
from linkfall.shop.fixture import (
    Capability,
    Machine,
    MarginRules,
    Material,
    OutsideProcess,
    PastJob,
    Rates,
    Shop,
)

SHOP_NAME: Final = "Larkspur Machine"

_MACHINES: Final = (
    Machine(
        id="MILL-D1",
        kind="mill",
        description="vertical mill, 30 x 16 x 20 in travel",
        max_diameter_in=None,
        max_length_in=None,
        tightest_tolerance_in=0.0005,
        travel_in=(30.0, 16.0, 20.0),
    ),
    Machine(
        id="MILL-D2",
        kind="mill",
        description="small vertical mill, 16 x 12 x 10 in travel",
        max_diameter_in=None,
        max_length_in=None,
        tightest_tolerance_in=0.001,
        travel_in=(16.0, 12.0, 10.0),
    ),
    Machine(
        id="LATHE-D1",
        kind="lathe",
        description="turning center, 8 in diameter by 20 in",
        max_diameter_in=8.0,
        max_length_in=20.0,
        tightest_tolerance_in=0.0005,
        travel_in=None,
    ),
)

_MATERIALS: Final = (
    Material(id="AL-6061", name="6061 aluminum", density_lb_per_in3=0.098, usd_per_lb=3.4),
    Material(id="SS-304", name="304 stainless", density_lb_per_in3=0.289, usd_per_lb=4.1),
    Material(id="ST-4140", name="4140 steel", density_lb_per_in3=0.284, usd_per_lb=1.6),
    Material(id="BR-360", name="360 brass", density_lb_per_in3=0.307, usd_per_lb=4.9),
)

_PROCESSES: Final = (
    OutsideProcess(
        id="ANODIZE-CLR", name="clear anodize", vendor_id="V-D01", each_usd=1.8, lot_usd=85.0
    ),
    OutsideProcess(
        id="BLACK-OX", name="black oxide", vendor_id="V-D02", each_usd=0.9, lot_usd=60.0
    ),
    OutsideProcess(id="PASSIVATE", name="passivate", vendor_id="V-D02", each_usd=1.1, lot_usd=70.0),
)

_RATES: Final = Rates(
    labor_usd_per_hour=42.0,
    machine_usd_per_hour={"MILL-D1": 95.0, "MILL-D2": 78.0, "LATHE-D1": 72.0},
    setup_usd_per_hour=68.0,
)

_MARGINS: Final = MarginRules(
    minimum_order_usd=250.0,
    repeat_band=0.08,
    scaled_band=0.18,
    stock_allowance=1.15,
    target_margin=0.32,
)


def _block(x: float, y: float, z: float) -> dict[str, Any]:
    return {"shape": "block", "x": x, "y": y, "z": z}


def _round(diameter: float, length: float) -> dict[str, Any]:
    return {"shape": "round", "diameter": diameter, "length": length}


# id, part, customer, family, material, machine, envelope, finish, quantity, setup hours,
# cycle minutes, unit price, completed on
_JOB_ROWS: Final[tuple[tuple[Any, ...], ...]] = (
    ("DJ-101", "DM-1180", "CUST-801", "manifold", "AL-6061", "MILL-D1", _block(6, 4, 2),
     ("ANODIZE-CLR",), 25, 2.5, 38.0, 148.0, "2026-03-14"),
    ("DJ-102", "DM-1180", "CUST-801", "manifold", "AL-6061", "MILL-D1", _block(6, 4, 2),
     ("ANODIZE-CLR",), 50, 2.0, 35.0, 131.0, "2026-08-02"),
    ("DJ-103", "DM-1195", "CUST-801", "manifold", "AL-6061", "MILL-D1", _block(8, 4, 2.5),
     ("ANODIZE-CLR",), 10, 3.0, 52.0, 236.0, "2026-05-21"),
    ("DJ-104", "DM-2210", "CUST-802", "standoff", "SS-304", "LATHE-D1", _round(1.0, 3.0),
     ("PASSIVATE",), 200, 1.0, 4.5, 18.4, "2026-02-09"),
    ("DJ-105", "DM-2210", "CUST-802", "standoff", "SS-304", "LATHE-D1", _round(1.0, 3.0),
     ("PASSIVATE",), 500, 0.9, 4.2, 16.9, "2026-09-18"),
    ("DJ-106", "DM-2214", "CUST-802", "standoff", "SS-304", "LATHE-D1", _round(1.25, 4.0),
     ("PASSIVATE",), 100, 1.1, 6.0, 27.5, "2026-06-30"),
    ("DJ-107", "DM-3302", "CUST-803", "clamp plate", "ST-4140", "MILL-D2", _block(5, 3, 0.75),
     ("BLACK-OX",), 40, 1.5, 14.0, 52.0, "2026-04-11"),
    ("DJ-108", "DM-3302", "CUST-803", "clamp plate", "ST-4140", "MILL-D2", _block(5, 3, 0.75),
     ("BLACK-OX",), 80, 1.4, 13.0, 47.5, "2026-10-06"),
    ("DJ-109", "DM-3310", "CUST-803", "clamp plate", "ST-4140", "MILL-D2", _block(7, 3, 1),
     ("BLACK-OX",), 20, 1.8, 19.0, 74.0, "2026-07-23"),
    ("DJ-110", "DM-4405", "CUST-804", "bushing", "BR-360", "LATHE-D1", _round(1.5, 2.0),
     (), 150, 0.8, 3.5, 19.8, "2026-01-27"),
    ("DJ-111", "DM-4405", "CUST-804", "bushing", "BR-360", "LATHE-D1", _round(1.5, 2.0),
     (), 300, 0.8, 3.3, 18.6, "2026-11-12"),
    ("DJ-112", "DM-1260", "CUST-805", "manifold", "AL-6061", "MILL-D1", _block(10, 6, 3),
     ("ANODIZE-CLR",), 6, 3.5, 75.0, 412.0, "2026-09-03"),
)  # fmt: skip


def _job(row: tuple[Any, ...]) -> PastJob:
    job_id, part, customer, family, material, machine, envelope, finish, quantity = row[:9]
    setup, cycle, unit_price, completed = row[9:]
    return PastJob.model_validate(
        {
            "job_id": job_id,
            "part_number": part,
            "revision": "A",
            "customer_id": customer,
            "family": family,
            "material": material,
            "machine_id": machine,
            "envelope": {k: float(v) if k != "shape" else v for k, v in envelope.items()},
            "finish": finish,
            "quantity": quantity,
            "setup_hours": setup,
            "cycle_minutes": cycle,
            "material_each_usd": round(unit_price * 0.12, 2),
            "outside_each_usd": 2.5 if finish else 0.0,
            "tightest_tolerance_in": 0.002,
            "unit_price_usd": unit_price,
            "completed_on": completed,
        }
    )


@cache
def demo_shop() -> Shop:
    """The demo shop, with a hash over its records so a run's log can pin them."""
    capability = Capability(
        shop_id="SHOP-DEMO",
        machines=_MACHINES,
        materials=tuple(m.id for m in _MATERIALS),
        outside_processes=tuple(p.id for p in _PROCESSES),
    )
    jobs = tuple(_job(row) for row in _JOB_ROWS)
    records = {
        "capability": capability.model_dump(mode="json"),
        "materials": [m.model_dump(mode="json") for m in _MATERIALS],
        "processes": [p.model_dump(mode="json") for p in _PROCESSES],
        "rates": _RATES.model_dump(mode="json"),
        "margins": _MARGINS.model_dump(mode="json"),
        "past_jobs": [j.model_dump(mode="json") for j in jobs],
    }
    return Shop(
        capability,
        {m.id: m for m in _MATERIALS},
        {p.id: p for p in _PROCESSES},
        _RATES,
        _MARGINS,
        jobs,
        hashlib.sha256(canonical_json(records).encode()).hexdigest(),
    )
