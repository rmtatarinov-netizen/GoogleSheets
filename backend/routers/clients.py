from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status

from ..database import get_db
from ..repository import clients
from ..schemas import ClientCreate, ClientRead, ClientStatus, ClientUpdate

router = APIRouter(prefix="/api/clients", tags=["Клиенты"])


@router.get("", response_model=list[ClientRead])
def list_clients(
    search: str | None = Query(default=None),
    status_filter: ClientStatus | None = Query(default=None, alias="status"),
    limit: int = Query(default=100, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    connection: sqlite3.Connection = Depends(get_db),
) -> list[dict]:
    return clients.list(
        connection,
        search=search,
        status=status_filter,
        limit=limit,
        offset=offset,
    )


@router.post("", response_model=ClientRead, status_code=status.HTTP_201_CREATED)
def create_client(
    payload: ClientCreate,
    connection: sqlite3.Connection = Depends(get_db),
) -> dict:
    return clients.create(connection, payload)


@router.get("/{client_id}", response_model=ClientRead)
def get_client(
    client_id: int,
    connection: sqlite3.Connection = Depends(get_db),
) -> dict:
    client = clients.get(connection, client_id)
    if client is None:
        raise HTTPException(status_code=404, detail="Клиент не найден")
    return client


@router.put("/{client_id}", response_model=ClientRead)
def update_client(
    client_id: int,
    payload: ClientUpdate,
    connection: sqlite3.Connection = Depends(get_db),
) -> dict:
    client = clients.update(connection, client_id, payload)
    if client is None:
        raise HTTPException(status_code=404, detail="Клиент не найден")
    return client


@router.post("/{client_id}/archive", response_model=ClientRead)
def archive_client(
    client_id: int,
    connection: sqlite3.Connection = Depends(get_db),
) -> dict:
    client = clients.archive(connection, client_id)
    if client is None:
        raise HTTPException(status_code=404, detail="Клиент не найден")
    return client


@router.delete("/{client_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_client(
    client_id: int,
    connection: sqlite3.Connection = Depends(get_db),
) -> Response:
    if not clients.delete(connection, client_id):
        raise HTTPException(status_code=404, detail="Клиент не найден")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
