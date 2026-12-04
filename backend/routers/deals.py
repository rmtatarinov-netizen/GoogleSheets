from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status

from ..database import get_db
from ..repository import deals
from ..schemas import DealCreate, DealRead, DealStatus, DealUpdate

router = APIRouter(prefix="/api/deals", tags=["Сделки"])


@router.get("", response_model=list[DealRead])
def list_deals(
    client_id: int | None = Query(default=None, ge=1),
    status_filter: DealStatus | None = Query(default=None, alias="status"),
    search: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    connection: sqlite3.Connection = Depends(get_db),
) -> list[dict]:
    return deals.list(
        connection,
        client_id=client_id,
        status=status_filter,
        search=search,
        limit=limit,
        offset=offset,
    )


@router.post("", response_model=DealRead, status_code=status.HTTP_201_CREATED)
def create_deal(
    payload: DealCreate,
    connection: sqlite3.Connection = Depends(get_db),
) -> dict:
    return deals.create(connection, payload)


@router.get("/{deal_id}", response_model=DealRead)
def get_deal(
    deal_id: int,
    connection: sqlite3.Connection = Depends(get_db),
) -> dict:
    deal = deals.get(connection, deal_id)
    if deal is None:
        raise HTTPException(status_code=404, detail="Сделка не найдена")
    return deal


@router.put("/{deal_id}", response_model=DealRead)
def update_deal(
    deal_id: int,
    payload: DealUpdate,
    connection: sqlite3.Connection = Depends(get_db),
) -> dict:
    deal = deals.update(connection, deal_id, payload)
    if deal is None:
        raise HTTPException(status_code=404, detail="Сделка не найдена")
    return deal


@router.delete("/{deal_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_deal(
    deal_id: int,
    connection: sqlite3.Connection = Depends(get_db),
) -> Response:
    if not deals.delete(connection, deal_id):
        raise HTTPException(status_code=404, detail="Сделка не найдена")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
