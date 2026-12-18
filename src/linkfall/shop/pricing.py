"""Plain math for cost and price. No model writes a number; this code does.

The price leans on the past jobs the estimator chose: their mean setup and cycle time, the first
job's machine, the fixture's rates and margins. A different part number scales the cycle time.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from statistics import fmean
from typing import Literal

from linkfall.shop.envelope import Envelope
from linkfall.shop.fixture import PastJob, Shop

Method = Literal["repeat", "scaled"]
_MIN_SCALE = 0.6
_MAX_SCALE = 1.8


@dataclass(frozen=True, slots=True)
class PriceBasis:
    method: Method
    machine_id: str
    setup_hours: float
    cycle_minutes: float
    material_each_usd: float


@dataclass(frozen=True, slots=True)
class QuoteLine:
    quantity: int
    each_usd: float


def cents(value: float) -> float:
    return round(value + 1e-9, 2)


def price(
    shop: Shop,
    *,
    part_number: str,
    material: str,
    envelope: Envelope,
    finish: Sequence[str],
    quantities: Sequence[int],
    jobs: Sequence[PastJob],
) -> tuple[PriceBasis, tuple[QuoteLine, ...]]:
    """Raises ValueError for no jobs or an id the fixture doesn't hold."""
    if not jobs:
        raise ValueError("pricing needs at least one past job")
    unknown = [p for p in finish if p not in shop.processes]
    if material not in shop.materials or unknown:
        raise ValueError(f"no price for material {material} or process {unknown}")
    method: Method = "repeat" if all(j.part_number == part_number for j in jobs) else "scaled"
    cycle = round(fmean(j.cycle_minutes for j in jobs), 1)
    if method == "scaled":
        ratio = (envelope.volume_in3 / jobs[0].envelope.volume_in3) ** 0.5
        cycle = round(cycle * min(max(ratio, _MIN_SCALE), _MAX_SCALE), 1)
    stuff = shop.materials[material]
    pounds = envelope.volume_in3 * shop.margins.stock_allowance * stuff.density_lb_per_in3
    basis = PriceBasis(
        method=method,
        machine_id=jobs[0].machine_id,
        setup_hours=round(fmean(j.setup_hours for j in jobs), 2),
        cycle_minutes=cycle,
        material_each_usd=cents(pounds * stuff.usd_per_lb),
    )
    lines = tuple(QuoteLine(q, _each(shop, basis, finish, q)) for q in quantities)
    return basis, lines


def _each(shop: Shop, basis: PriceBasis, finish: Sequence[str], quantity: int) -> float:
    rates, margins = shop.rates, shop.margins
    outside = cents(
        sum(shop.processes[p].each_usd + shop.processes[p].lot_usd / quantity for p in finish)
    )
    hourly = rates.machine_usd_per_hour[basis.machine_id] + rates.labor_usd_per_hour
    cost = cents(
        basis.setup_hours * rates.setup_usd_per_hour / quantity
        + basis.cycle_minutes / 60 * hourly
        + basis.material_each_usd
        + outside
    )
    each = cost / (1 - margins.target_margin)
    if each * quantity < margins.minimum_order_usd:
        each = margins.minimum_order_usd / quantity
    return cents(each)
