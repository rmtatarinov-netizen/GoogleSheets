from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status

from ..database import get_db
from ..repository import tasks
from ..schemas import TaskCreate, TaskRead, TaskUpdate

router = APIRouter(prefix="/api/tasks", tags=["Задачи"])


@router.get("", response_model=list[TaskRead])
def list_tasks(
    client_id: int | None = Query(default=None, ge=1),
    deal_id: int | None = Query(default=None, ge=1),
    is_done: bool | None = Query(default=None),
    search: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    connection: sqlite3.Connection = Depends(get_db),
) -> list[dict]:
    return tasks.list(
        connection,
        client_id=client_id,
        deal_id=deal_id,
        is_done=is_done,
        search=search,
        limit=limit,
        offset=offset,
    )


@router.post("", response_model=TaskRead, status_code=status.HTTP_201_CREATED)
def create_task(
    payload: TaskCreate,
    connection: sqlite3.Connection = Depends(get_db),
) -> dict:
    return tasks.create(connection, payload)


@router.get("/{task_id}", response_model=TaskRead)
def get_task(
    task_id: int,
    connection: sqlite3.Connection = Depends(get_db),
) -> dict:
    task = tasks.get(connection, task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Задача не найдена")
    return task


@router.put("/{task_id}", response_model=TaskRead)
def update_task(
    task_id: int,
    payload: TaskUpdate,
    connection: sqlite3.Connection = Depends(get_db),
) -> dict:
    task = tasks.update(connection, task_id, payload)
    if task is None:
        raise HTTPException(status_code=404, detail="Задача не найдена")
    return task


@router.post("/{task_id}/toggle", response_model=TaskRead)
def toggle_task(
    task_id: int,
    connection: sqlite3.Connection = Depends(get_db),
) -> dict:
    task = tasks.get(connection, task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Задача не найдена")
    updated = tasks.set_done(connection, task_id, not task["is_done"])
    assert updated is not None
    return updated


@router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_task(
    task_id: int,
    connection: sqlite3.Connection = Depends(get_db),
) -> Response:
    if not tasks.delete(connection, task_id):
        raise HTTPException(status_code=404, detail="Задача не найдена")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
