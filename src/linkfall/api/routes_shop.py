"""Machine shop routes: the scenario list, a sitting at the owner's desk, and its RFQs.

Everything a sitting shows comes from its log rows (`shop/cards.py`). Nothing here sends
anything anywhere: the only thing a visitor can add is the owner's approve or reject.
"""

import re
from dataclasses import asdict

from fastapi import APIRouter, Depends, HTTPException, Request

from linkfall.api.routes_run import run_id_of
from linkfall.api.schemas import CreateShopRun, ShopDecision
from linkfall.api.security import require_same_origin
from linkfall.catalog import CATALOG
from linkfall.shop.demo.records import SHOP_NAME
from linkfall.shop.service import (
    ShopModelUnavailableError,
    ShopService,
    ShopStateError,
    UnknownRfqError,
)
from linkfall.shop.store import ShopHeader, ShopRunNotFoundError

router = APIRouter(prefix="/api")
_RFQ_ID = re.compile(r"[A-Za-z0-9-]{1,40}")
_GUARDED = [Depends(require_same_origin)]


def service_of(request: Request) -> ShopService:
    service: ShopService = request.app.state.shop
    return service


def rfq_id_of(rfq_id: str) -> str:
    if not _RFQ_ID.fullmatch(rfq_id):
        raise HTTPException(status_code=404, detail="no such RFQ")
    return rfq_id


def _run_json(
    service: ShopService, header: ShopHeader, rfqs: list[dict[str, object]]
) -> dict[str, object]:
    return {
        "run_id": header.run_id,
        "crew": header.crew,
        "created_at": header.created_at,
        "shop": {"name": SHOP_NAME, **service.describe()},
        "rfqs": rfqs,
    }


@router.get("/scenarios")
async def scenarios() -> dict[str, object]:
    return {"scenarios": [asdict(entry) for entry in CATALOG]}


@router.post("/shop/runs", status_code=201, dependencies=_GUARDED)
async def create_run(body: CreateShopRun, request: Request) -> dict[str, object]:
    service = service_of(request)
    try:
        header = await service.create(body.crew)
    except ShopModelUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    _header, rfqs = await service.read(header.run_id)
    return _run_json(service, header, rfqs)


@router.get("/shop/runs/{run_id}")
async def get_run(request: Request, run_id: str = Depends(run_id_of)) -> dict[str, object]:
    service = service_of(request)
    try:
        header, rfqs = await service.read(run_id)
    except ShopRunNotFoundError as exc:
        raise HTTPException(status_code=404, detail="no such run") from exc
    return _run_json(service, header, rfqs)


@router.post("/shop/runs/{run_id}/rfqs/{rfq_id}/work", dependencies=_GUARDED)
async def work_rfq(
    request: Request, run_id: str = Depends(run_id_of), rfq_id: str = Depends(rfq_id_of)
) -> dict[str, object]:
    try:
        return await service_of(request).work(run_id, rfq_id)
    except ShopRunNotFoundError as exc:
        raise HTTPException(status_code=404, detail="no such run") from exc
    except UnknownRfqError as exc:
        raise HTTPException(status_code=404, detail="no such RFQ") from exc
    except ShopModelUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post("/shop/runs/{run_id}/rfqs/{rfq_id}/decision", dependencies=_GUARDED)
async def decide_rfq(
    body: ShopDecision,
    request: Request,
    run_id: str = Depends(run_id_of),
    rfq_id: str = Depends(rfq_id_of),
) -> dict[str, object]:
    try:
        return await service_of(request).decide(run_id, rfq_id, body.decision)
    except ShopRunNotFoundError as exc:
        raise HTTPException(status_code=404, detail="no such run") from exc
    except UnknownRfqError as exc:
        raise HTTPException(status_code=404, detail="no such RFQ") from exc
    except ShopStateError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
