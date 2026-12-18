from pathlib import Path

import pytest

from linkfall.shop.capability import cant_make_reason, fits
from linkfall.shop.envelope import Block, Round
from linkfall.shop.pricing import price
from linkfall.shop.retriever import retrieve
from shop_support import make_shop

BLOCK = Block(shape="block", x=4.0, y=2.0, z=1.0)


def test_retriever_ranks_part_family_material_then_size(tmp_path: Path) -> None:
    shop = make_shop(tmp_path)
    found = retrieve(
        shop.past_jobs, part_number="T-100", family="bracket", material="AL-T", envelope=BLOCK
    )
    assert [j.job_id for j in found] == ["J-1", "J-2", "J-3", "J-5", "J-4"]
    new = retrieve(
        shop.past_jobs, part_number="T-999", family="pin", material="ST-T", envelope=None, k=2
    )
    assert [j.job_id for j in new] == ["J-6", "J-5"]


def test_repeat_price_by_hand(tmp_path: Path) -> None:
    shop = make_shop(tmp_path)
    jobs = [j for j in shop.past_jobs if j.part_number == "T-100"]
    basis, lines = price(
        shop,
        part_number="T-100",
        material="AL-T",
        envelope=BLOCK,
        finish=["COAT-T"],
        quantities=[10, 20],
        jobs=jobs,
    )
    assert (basis.method, basis.machine_id, basis.setup_hours, basis.cycle_minutes) == (
        "repeat",
        "MILL-T",
        1.5,
        15.0,
    )
    # Material: 8 in3 x 0.1 lb/in3 x $5/lb = $4. At 20: setup 1.5 h x $60 / 20 = 4.50, run
    # 15 min at $120/h = 30, coat 1 + 20/20 = 2, so cost 40.50 and price 81.00 at a 50 percent
    # margin. At 10: 9 + 30 + 4 + 3 = 46, so 92.00.
    assert basis.material_each_usd == 4.0
    assert [(line.quantity, line.each_usd) for line in lines] == [(10, 92.0), (20, 81.0)]


def test_scaled_price_and_minimum_order(tmp_path: Path) -> None:
    shop = make_shop(tmp_path)
    bigger = Block(shape="block", x=8.0, y=4.0, z=1.0)
    basis, lines = price(
        shop,
        part_number="T-999",
        material="AL-T",
        envelope=bigger,
        finish=[],
        quantities=[1],
        jobs=[shop.past_jobs[0]],
    )
    assert basis.method == "scaled"
    assert basis.cycle_minutes == 21.6  # 12 min x sqrt(4) is 24, held to 1.8 times
    # One part: setup 60 + run 43.20 + material 16 = 119.20, so 238.40, above the $100 minimum.
    assert lines[0].each_usd == 238.4


def test_minimum_order(tmp_path: Path) -> None:
    shop = make_shop(tmp_path)
    small = Block(shape="block", x=1.0, y=1.0, z=1.0)
    job = shop.past_jobs[0].model_copy(update={"setup_hours": 0.0, "cycle_minutes": 0.5})
    _, lines = price(
        shop,
        part_number="T-100",
        material="AL-T",
        envelope=small,
        finish=[],
        quantities=[2],
        jobs=[job],
    )
    assert lines[0].each_usd == 50.0  # $100 minimum over 2 parts


def test_price_refuses_what_it_cant_look_up(tmp_path: Path) -> None:
    shop = make_shop(tmp_path)
    common = {"part_number": "T-1", "envelope": BLOCK, "quantities": [1]}
    with pytest.raises(ValueError, match="at least one"):
        price(shop, material="AL-T", finish=[], jobs=[], **common)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="no price"):
        price(shop, material="XX", finish=[], jobs=list(shop.past_jobs), **common)  # type: ignore[arg-type]


def test_capability_rules(tmp_path: Path) -> None:
    shop = make_shop(tmp_path)
    mill, lathe = shop.capability.machines
    rod = Round(shape="round", diameter=1.0, length=2.0)
    assert fits(mill, Block(shape="block", x=10.0, y=20.0, z=5.0))
    assert not fits(mill, rod)
    assert fits(lathe, rod)
    assert not fits(lathe, BLOCK)
    assert cant_make_reason(shop.capability, "XX", BLOCK, 0.01) == "material_not_capable"
    huge = Block(shape="block", x=30.0, y=1.0, z=1.0)
    assert cant_make_reason(shop.capability, "AL-T", huge, 0.01) == "envelope_exceeds_travel"
    assert cant_make_reason(shop.capability, "AL-T", BLOCK, 0.0001) == "tolerance_tighter_than_held"
    assert cant_make_reason(shop.capability, "AL-T", BLOCK, 0.001) is None
