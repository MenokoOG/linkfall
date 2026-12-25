"""The shop log: its own SQLite file, append-only by trigger, parameterized queries only.

It has the shape of the range log (`range/store.py`) and stays separate from it and from the
mission event log. A run's header pins the shop records; each row is one thing that happened
to one RFQ.
"""

import json
import sqlite3
import threading
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from linkfall.engine.fingerprint import canonical_json

SCHEMA_VERSION = 1
_BUSY_TIMEOUT_MS = 5000

_DDL = (
    """CREATE TABLE shop_runs (
        run_id TEXT PRIMARY KEY,
        crew TEXT NOT NULL,
        shop_sha256 TEXT NOT NULL,
        created_at TEXT NOT NULL,
        schema_version INTEGER NOT NULL
    ) STRICT""",
    """CREATE TABLE shop_rows (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        run_id TEXT NOT NULL REFERENCES shop_runs (run_id),
        rfq_id TEXT NOT NULL,
        kind TEXT NOT NULL,
        payload TEXT NOT NULL
    ) STRICT""",
    "CREATE INDEX shop_rows_by_run ON shop_rows (run_id, id)",
    *(
        f"CREATE TRIGGER {table}_no_{verb.lower()} BEFORE {verb} ON {table}"
        " BEGIN SELECT RAISE(ABORT, 'shop log is append-only'); END"
        for table in ("shop_runs", "shop_rows")
        for verb in ("UPDATE", "DELETE")
    ),
)


class ShopLogError(Exception):
    """The shop log could not be read or written. Never swallowed."""


class ShopRunNotFoundError(ShopLogError):
    pass


class RowKind(StrEnum):
    WORKED = "worked"
    DECIDED = "decided"


@dataclass(frozen=True, slots=True)
class ShopHeader:
    run_id: str
    crew: str
    shop_sha256: str
    created_at: str
    schema_version: int = SCHEMA_VERSION


@dataclass(frozen=True, slots=True)
class ShopRow:
    id: int
    rfq_id: str
    kind: RowKind
    payload: dict[str, object]


class ShopStore:
    def __init__(self, path: str | Path = ":memory:") -> None:
        self._lock = threading.Lock()
        try:
            self._conn = sqlite3.connect(str(path), check_same_thread=False, isolation_level=None)
            self._conn.execute("PRAGMA foreign_keys = ON")
            self._conn.execute(f"PRAGMA busy_timeout = {_BUSY_TIMEOUT_MS}")
            if str(path) != ":memory:":
                self._conn.execute("PRAGMA journal_mode = WAL")
            self._init_schema()
        except sqlite3.Error as exc:
            raise ShopLogError(f"cannot open the shop log: {exc}") from exc

    def _init_schema(self) -> None:
        version = int(self._conn.execute("PRAGMA user_version").fetchone()[0])
        if version == SCHEMA_VERSION:
            return
        if version != 0:
            raise ShopLogError(f"unsupported shop log schema version {version}")
        self._conn.execute("BEGIN IMMEDIATE")
        try:
            for statement in _DDL:
                self._conn.execute(statement)
            self._conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
            self._conn.execute("COMMIT")
        except sqlite3.Error:
            self._conn.execute("ROLLBACK")
            raise

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def create_run(self, header: ShopHeader) -> None:
        self._write(
            f"cannot create shop run {header.run_id!r}",
            "INSERT INTO shop_runs (run_id, crew, shop_sha256, created_at, schema_version)"
            " VALUES (?, ?, ?, ?, ?)",
            (
                header.run_id,
                header.crew,
                header.shop_sha256,
                header.created_at,
                header.schema_version,
            ),
        )

    def append(self, run_id: str, rfq_id: str, kind: RowKind, payload: dict[str, object]) -> None:
        self._write(
            f"cannot append to shop run {run_id!r}",
            "INSERT INTO shop_rows (run_id, rfq_id, kind, payload) VALUES (?, ?, ?, ?)",
            (run_id, rfq_id, kind.value, canonical_json(payload)),
        )

    def _write(self, what: str, sql: str, values: tuple[object, ...]) -> None:
        with self._lock:
            try:
                self._conn.execute(sql, values)
            except sqlite3.Error as exc:
                raise ShopLogError(f"{what}: {exc}") from exc

    def get_run(self, run_id: str) -> ShopHeader:
        with self._lock:
            row = self._conn.execute(
                "SELECT run_id, crew, shop_sha256, created_at, schema_version FROM shop_runs"
                " WHERE run_id = ?",
                (run_id,),
            ).fetchone()
        if row is None:
            raise ShopRunNotFoundError(f"no shop run {run_id!r}")
        return ShopHeader(*row)

    def read_rows(self, run_id: str) -> list[ShopRow]:
        with self._lock:
            found = self._conn.execute(
                "SELECT id, rfq_id, kind, payload FROM shop_rows WHERE run_id = ? ORDER BY id",
                (run_id,),
            ).fetchall()
        rows: list[ShopRow] = []
        for row_id, rfq_id, kind, payload in found:
            try:
                decoded = json.loads(payload)
            except json.JSONDecodeError as exc:
                raise ShopLogError(f"row {row_id} holds invalid JSON") from exc
            if not isinstance(decoded, dict):
                raise ShopLogError(f"row {row_id} payload is not an object")
            rows.append(ShopRow(row_id, rfq_id, RowKind(kind), decoded))
        return rows
