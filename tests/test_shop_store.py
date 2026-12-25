import sqlite3
from pathlib import Path

import pytest

from linkfall.shop.store import (
    SCHEMA_VERSION,
    RowKind,
    ShopHeader,
    ShopLogError,
    ShopRunNotFoundError,
    ShopStore,
)

HEADER = ShopHeader("run-shop-0001", "scripted", "a" * 64, "2027-01-11T08:00:00+00:00")


def test_a_run_header_round_trips() -> None:
    store = ShopStore()
    store.create_run(HEADER)
    assert store.get_run(HEADER.run_id) == HEADER
    assert HEADER.schema_version == SCHEMA_VERSION


def test_an_unknown_run_raises() -> None:
    with pytest.raises(ShopRunNotFoundError):
        ShopStore().get_run("nope")


def test_rows_come_back_in_order() -> None:
    store = ShopStore()
    store.create_run(HEADER)
    store.append(HEADER.run_id, "demo-001", RowKind.WORKED, {"route": "price"})
    store.append(HEADER.run_id, "demo-001", RowKind.DECIDED, {"decision": "approve"})
    rows = store.read_rows(HEADER.run_id)
    assert [(r.rfq_id, r.kind, r.payload) for r in rows] == [
        ("demo-001", RowKind.WORKED, {"route": "price"}),
        ("demo-001", RowKind.DECIDED, {"decision": "approve"}),
    ]
    assert rows[0].id < rows[1].id


def test_a_row_needs_its_run_and_a_run_id_is_used_once() -> None:
    store = ShopStore()
    with pytest.raises(ShopLogError):
        store.append("missing", "demo-001", RowKind.WORKED, {})
    store.create_run(HEADER)
    with pytest.raises(ShopLogError):
        store.create_run(HEADER)


def test_the_log_is_append_only_and_survives_a_reopen(tmp_path: Path) -> None:
    path = tmp_path / "shop.sqlite3"
    store = ShopStore(path)
    store.create_run(HEADER)
    store.append(HEADER.run_id, "demo-002", RowKind.WORKED, {"route": "price"})
    store.close()
    conn = sqlite3.connect(path)
    for statement in ("UPDATE shop_rows SET kind = 'x'", "DELETE FROM shop_runs"):
        with pytest.raises(sqlite3.DatabaseError, match="append-only"):
            conn.execute(statement)
    conn.close()
    assert len(ShopStore(path).read_rows(HEADER.run_id)) == 1


def test_a_log_from_another_version_or_a_bad_path_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "old.sqlite3"
    conn = sqlite3.connect(path)
    conn.execute("PRAGMA user_version = 99")
    conn.close()
    with pytest.raises(ShopLogError, match="version 99"):
        ShopStore(path)
    with pytest.raises(ShopLogError, match="cannot open"):
        ShopStore(tmp_path / "no-such-folder" / "shop.sqlite3")


def test_a_damaged_payload_is_an_error(tmp_path: Path) -> None:
    path = tmp_path / "shop.sqlite3"
    store = ShopStore(path)
    store.create_run(HEADER)
    store.close()
    conn = sqlite3.connect(path)
    conn.execute(
        "INSERT INTO shop_rows (run_id, rfq_id, kind, payload) VALUES (?, 'r', 'worked', '[1]')",
        (HEADER.run_id,),
    )
    conn.commit()
    conn.close()
    with pytest.raises(ShopLogError, match="not an object"):
        ShopStore(path).read_rows(HEADER.run_id)
