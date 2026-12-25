"""The owner's desk as a service: start a sitting, work an RFQ, record the owner's decision.

It holds no run state. Every call reads the log, so a run survives a restart and there is no
table of live runs to fill up. One lock makes "work it once" and "decide it once" true, and
keeps model calls one at a time.
"""

import asyncio
import secrets
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal, Protocol

from linkfall.shop.cards import card, cards
from linkfall.shop.cases import ShopCase
from linkfall.shop.demo import demo_rfqs, demo_shop
from linkfall.shop.desk import Crew, work
from linkfall.shop.responders import ModelShop, ScriptedShop, ShopResponder
from linkfall.shop.rfq import Rfq
from linkfall.shop.store import RowKind, ShopHeader, ShopRow, ShopStore
from linkfall.supervisor.modelclient import ModelClient, ModelError

Decision = Literal["approve", "reject"]


class HealthyModelClient(ModelClient, Protocol):
    async def healthy(self) -> bool: ...


class ShopModelUnavailableError(Exception):
    """The model crew was asked for and can't answer. Nothing was recorded."""


class UnknownRfqError(Exception):
    pass


class ShopStateError(Exception):
    """The request doesn't fit where the RFQ is: decided twice, or decided before it was worked."""


@dataclass(frozen=True, slots=True)
class _Timed:
    """One timeout per reply, no retry. A slow model is a model that didn't answer."""

    inner: ShopResponder
    timeout_s: float

    async def reply(self, case: ShopCase) -> str:
        try:
            return await asyncio.wait_for(self.inner.reply(case), timeout=self.timeout_s)
        except TimeoutError as exc:
            raise ModelError(f"no reply within {self.timeout_s:g} s") from exc


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class ShopService:
    def __init__(
        self,
        store: ShopStore,
        client: HealthyModelClient | None,
        timeout_s: float,
        clock: Callable[[], str] = _now,
    ) -> None:
        self._store = store
        self._client = client
        self._timeout_s = timeout_s
        self._clock = clock
        self._lock = asyncio.Lock()
        self._shop = demo_shop()
        self._rfqs = {rfq.id: rfq for rfq in demo_rfqs()}

    async def create(self, crew: str | None) -> ShopHeader:
        use_model = crew == "model" or (crew is None and self._client is not None)
        if use_model and (self._client is None or not await self._client.healthy()):
            raise ShopModelUnavailableError("the model server is not available")
        header = ShopHeader(
            run_id=secrets.token_urlsafe(12),
            crew="model" if use_model else "scripted",
            shop_sha256=self._shop.sha256,
            created_at=self._clock(),
        )
        await asyncio.to_thread(self._store.create_run, header)
        return header

    async def read(self, run_id: str) -> tuple[ShopHeader, list[dict[str, object]]]:
        """Raises ShopRunNotFoundError for a run the log doesn't hold."""
        header, rows = await asyncio.to_thread(self._read, run_id)
        return header, cards(tuple(self._rfqs.values()), rows)

    async def work(self, run_id: str, rfq_id: str) -> dict[str, object]:
        """Work the RFQ once. A second call returns what the first one recorded."""
        rfq = self._rfq(rfq_id)
        async with self._lock:
            header, rows = await asyncio.to_thread(self._read, run_id)
            if not _has(rows, rfq_id, RowKind.WORKED):
                crew: Crew = "model" if header.crew == "model" else "scripted"
                try:
                    worked = await work(self._shop, rfq, self._responder(crew), crew)
                except ModelError as exc:
                    raise ShopModelUnavailableError(f"the model did not answer: {exc}") from exc
                await asyncio.to_thread(
                    self._store.append, run_id, rfq_id, RowKind.WORKED, worked.payload()
                )
                rows = await asyncio.to_thread(self._store.read_rows, run_id)
            return card(rfq, rows)

    async def decide(self, run_id: str, rfq_id: str, decision: Decision) -> dict[str, object]:
        rfq = self._rfq(rfq_id)
        async with self._lock:
            _header, rows = await asyncio.to_thread(self._read, run_id)
            if not _has(rows, rfq_id, RowKind.WORKED):
                raise ShopStateError("this RFQ has not been worked yet")
            if _has(rows, rfq_id, RowKind.DECIDED):
                raise ShopStateError("this RFQ already has the owner's decision")
            await asyncio.to_thread(
                self._store.append, run_id, rfq_id, RowKind.DECIDED, {"decision": decision}
            )
            return card(rfq, await asyncio.to_thread(self._store.read_rows, run_id))

    def describe(self) -> dict[str, object]:
        """The shop a visitor is sitting in: enough to read a quote, nothing more."""
        shop = self._shop
        return {
            "shop_id": shop.capability.shop_id,
            "sha256": shop.sha256,
            "machines": [
                {"id": m.id, "description": m.description} for m in shop.capability.machines
            ],
            "materials": [{"id": m.id, "name": m.name} for m in shop.materials.values()],
            "processes": [{"id": p.id, "name": p.name} for p in shop.processes.values()],
            "past_jobs": len(shop.past_jobs),
        }

    def _rfq(self, rfq_id: str) -> Rfq:
        rfq = self._rfqs.get(rfq_id)
        if rfq is None:
            raise UnknownRfqError(rfq_id)
        return rfq

    def _read(self, run_id: str) -> tuple[ShopHeader, list[ShopRow]]:
        return self._store.get_run(run_id), self._store.read_rows(run_id)

    def _responder(self, crew: Crew) -> ShopResponder:
        if crew == "scripted":
            return ScriptedShop()
        if self._client is None:
            raise ShopModelUnavailableError("this run used a model, and none is configured now")
        return _Timed(ModelShop(self._client), self._timeout_s)


def _has(rows: list[ShopRow], rfq_id: str, kind: RowKind) -> bool:
    return any(row.rfq_id == rfq_id and row.kind is kind for row in rows)
