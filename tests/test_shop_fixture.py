import hashlib
from pathlib import Path

import pytest

from linkfall.evals.errors import EvalError
from linkfall.shop.fixture import MAX_FILE_BYTES, load_shop
from shop_support import JOBS, job, write_fixture

ROOT = Path(__file__).resolve().parents[1]


def test_loads_and_pins_the_records(tmp_path: Path) -> None:
    shop = load_shop(write_fixture(tmp_path / "a"))
    assert [j.job_id for j in shop.past_jobs] == [j["job_id"] for j in JOBS]
    assert shop.materials["AL-T"].usd_per_lb == 5.0
    assert shop.job("J-2") is not None
    assert shop.job("nope") is None
    assert len(shop.sha256) == 64
    assert load_shop(write_fixture(tmp_path / "b")).sha256 == shop.sha256
    changed = write_fixture(tmp_path / "c", {"schedule.json": {"as_of": "2026-02-02", "jobs": []}})
    assert load_shop(changed).sha256 != shop.sha256


def test_fixture_hash_is_the_published_formula(tmp_path: Path) -> None:
    """Gullveig sets pin this value (shop_sha256), so the formula is a contract: for each file in
    name order, "NAME\\0SHA256-OF-ITS-BYTES\\n", then sha256 of all of that."""
    folder = write_fixture(tmp_path / "a")
    lines = "".join(
        f"{p.name}\0{hashlib.sha256(p.read_bytes()).hexdigest()}\n"
        for p in sorted(folder.iterdir())
    )
    assert load_shop(folder).sha256 == hashlib.sha256(lines.encode()).hexdigest()


def test_refused_inside_a_checkout() -> None:
    with pytest.raises(EvalError, match="code checkout"):
        load_shop(ROOT / "tests")


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({"rates.json": {"labor_usd_per_hour": 1.0}}, "malformed"),
        ({"past_jobs": [{"job_id": "J-1"}]}, "past_jobs.jsonl line 1"),
        ({"past_jobs": [JOBS[0], JOBS[0]]}, "appears twice"),
        ({"past_jobs": [job("J-9", "T", "pin", "AL-T", machine_id="NOPE")]}, "unknown machine"),
        ({"past_jobs": [job("J-9", "T", "pin", "XX")]}, "unknown material"),
        ({"past_jobs": [job("J-9", "T", "pin", "AL-T", finish=["XX"])]}, "unknown process"),
    ],
)
def test_bad_records(tmp_path: Path, changes: dict[str, object], expected: str) -> None:
    with pytest.raises(EvalError, match=expected):
        load_shop(write_fixture(tmp_path, changes))


def test_missing_and_oversized_files(tmp_path: Path) -> None:
    folder = write_fixture(tmp_path)
    (folder / "rates.json").unlink()
    with pytest.raises(EvalError, match="cannot read"):
        load_shop(folder)
    (folder / "rates.json").write_bytes(b" " * (MAX_FILE_BYTES + 1))
    with pytest.raises(EvalError, match="larger than"):
        load_shop(folder)
