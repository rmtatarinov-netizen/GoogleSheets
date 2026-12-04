from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, Query

from ..database import get_db
from ..reports import build_clients_report, build_deals_report, build_tasks_report
from ..schemas import ClientStatus, DealStatus, ReportResponse

router = APIRouter(prefix="/api/reports", tags=["Отчёты"])


@router.get("/clients", response_model=ReportResponse)
def clients_report(
    search: str | None = Query(default=None),
    status_filter: ClientStatus | None = Query(default=None, alias="status"),
    connection: sqlite3.Connection = Depends(get_db),
) -> dict:
    return build_clients_report(
        connection, search=search, status=status_filter
    )


@router.get("/deals", response_model=ReportResponse)
def deals_report(
    client_id: int | None = Query(default=None, ge=1),
    status_filter: DealStatus | None = Query(default=None, alias="status"),
    search: str | None = Query(default=None),
    connection: sqlite3.Connection = Depends(get_db),
) -> dict:
    return build_deals_report(
        connection,
        client_id=client_id,
        status=status_filter,
        search=search,
    )


@router.get("/tasks", response_model=ReportResponse)
def tasks_report(
    client_id: int | None = Query(default=None, ge=1),
    deal_id: int | None = Query(default=None, ge=1),
    is_done: bool | None = Query(default=None),
    search: str | None = Query(default=None),
    connection: sqlite3.Connection = Depends(get_db),
) -> dict:
    return build_tasks_report(
        connection,
        client_id=client_id,
        deal_id=deal_id,
        is_done=is_done,
        search=search,
    )
