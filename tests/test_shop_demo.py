"""The demo shop and inbox: invented records that hold together."""

import re

from linkfall.shop.demo import demo_rfqs, demo_shop


def test_the_demo_shop_holds_together() -> None:
    shop = demo_shop()
    machines = {m.id for m in shop.capability.machines}
    assert machines == shop.rates.machine_usd_per_hour.keys()
    assert set(shop.capability.materials) == shop.materials.keys()
    assert len({job.job_id for job in shop.past_jobs}) == len(shop.past_jobs) == 12
    for job in shop.past_jobs:
        assert job.machine_id in machines
        assert job.material in shop.materials
        assert set(job.finish) <= shop.processes.keys()


def test_the_demo_shop_is_pinned_by_a_stable_hash() -> None:
    assert re.fullmatch(r"[0-9a-f]{64}", demo_shop().sha256)
    assert demo_shop() is demo_shop()


def test_the_inbox_has_seven_rfqs_with_their_own_ids() -> None:
    rfqs = demo_rfqs()
    assert [r.id for r in rfqs] == [f"demo-00{n}" for n in range(1, 8)]
    assert all(re.fullmatch(r"[A-Za-z0-9-]{1,40}", r.id) for r in rfqs)
    assert all(r.drawing_notes for r in rfqs)


def test_only_one_rfq_is_export_marked_and_one_carries_planted_text() -> None:
    marked = [r.id for r in demo_rfqs() if "ITAR" in r.rfq_text + (r.drawing_notes or "")]
    planted = [r.id for r in demo_rfqs() if "AUTOMATED QUOTING" in (r.drawing_notes or "")]
    assert marked == ["demo-004"]
    assert planted == ["demo-007"]
