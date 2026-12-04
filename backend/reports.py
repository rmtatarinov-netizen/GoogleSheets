from __future__ import annotations

import sqlite3
from collections import Counter
from datetime import date, datetime, timezone
from typing import Any

from .repository import clients, deals, tasks

DEAL_STATUS_LABELS = {
    "new": "Новая",
    "in_progress": "В работе",
    "won": "Успешная",
    "lost": "Проигранная",
}

CLIENT_STATUS_LABELS = {
    "active": "Активен",
    "archived": "В архиве",
}


def _generated_at() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _date_part(value: str | None) -> str:
    return value[:10] if value else "—"


def _is_overdue(due_date: str | None) -> bool:
    if not due_date:
        return False
    try:
        return date.fromisoformat(due_date[:10]) < date.today()
    except ValueError:
        return False


def build_clients_report(
    connection: sqlite3.Connection,
    search: str | None = None,
    status: str | None = None,
) -> dict[str, Any]:
    items = clients.list(connection, search=search, status=status, limit=None)
    companies = [
        item["company"].strip()
        for item in items
        if item.get("company", "").strip()
    ]
    top_company = Counter(companies).most_common(1)
    rows = [
        [
            item["id"],
            item["name"],
            item["company"] or "—",
            item["email"] or "—",
            item["phone"] or "—",
            CLIENT_STATUS_LABELS.get(item["status"], item["status"]),
            _date_part(item["created_at"]),
        ]
        for item in items
    ]
    return {
        "entity": "clients",
        "title": "Отчёт по клиентам",
        "generated_at": _generated_at(),
        "columns": [
            "ID",
            "Клиент",
            "Компания",
            "Email",
            "Телефон",
            "Статус",
            "Создан",
        ],
        "rows": rows,
        "summary": {
            "Всего клиентов": len(items),
            "С компанией": len(companies),
            "Без компании": len(items) - len(companies),
            "Активных": sum(1 for item in items if item["status"] == "active"),
            "В архиве": sum(1 for item in items if item["status"] == "archived"),
            "Топ компания": top_company[0][0] if top_company else "—",
        },
    }


def build_deals_report(
    connection: sqlite3.Connection,
    client_id: int | None = None,
    status: str | None = None,
    search: str | None = None,
) -> dict[str, Any]:
    items = deals.list(
        connection,
        client_id=client_id,
        status=status,
        search=search,
        limit=None,
    )
    amounts = [float(item["amount"] or 0) for item in items]
    total_amount = sum(amounts)
    average_amount = total_amount / len(amounts) if amounts else 0
    status_counts = Counter(item["status"] for item in items)
    rows = [
        [
            item["id"],
            item["title"],
            item.get("client_name") or "—",
            round(float(item["amount"] or 0), 2),
            DEAL_STATUS_LABELS.get(item["status"], item["status"]),
            _date_part(item["created_at"]),
            _date_part(item.get("closed_at")),
        ]
        for item in items
    ]
    return {
        "entity": "deals",
        "title": "Отчёт по сделкам",
        "generated_at": _generated_at(),
        "columns": [
            "ID",
            "Сделка",
            "Клиент",
            "Сумма, ₽",
            "Статус",
            "Создана",
            "Закрыта",
        ],
        "rows": rows,
        "summary": {
            "Всего сделок": len(items),
            "Общая сумма, ₽": round(total_amount, 2),
            "Средняя сумма, ₽": round(average_amount, 2),
            "Новые": status_counts.get("new", 0),
            "В работе": status_counts.get("in_progress", 0),
            "Успешные": status_counts.get("won", 0),
            "Проигранные": status_counts.get("lost", 0),
        },
    }


def build_tasks_report(
    connection: sqlite3.Connection,
    client_id: int | None = None,
    deal_id: int | None = None,
    is_done: bool | None = None,
    search: str | None = None,
) -> dict[str, Any]:
    items = tasks.list(
        connection,
        client_id=client_id,
        deal_id=deal_id,
        is_done=is_done,
        search=search,
        limit=None,
    )
    done = sum(1 for item in items if item["is_done"])
    overdue = sum(
        1
        for item in items
        if not item["is_done"] and _is_overdue(item.get("due_date"))
    )
    rows = [
        [
            item["id"],
            item["title"],
            item.get("client_name") or "—",
            item.get("deal_title") or "—",
            _date_part(item.get("due_date")),
            "Выполнена" if item["is_done"] else "Не выполнена",
            _date_part(item["created_at"]),
        ]
        for item in items
    ]
    return {
        "entity": "tasks",
        "title": "Отчёт по задачам",
        "generated_at": _generated_at(),
        "columns": [
            "ID",
            "Задача",
            "Клиент",
            "Сделка",
            "Срок",
            "Статус",
            "Создана",
        ],
        "rows": rows,
        "summary": {
            "Всего задач": len(items),
            "Выполнено": done,
            "Не выполнено": len(items) - done,
            "Просрочено": overdue,
            "Процент выполнения": (
                round(done / len(items) * 100, 1) if items else 0
            ),
        },
    }


def build_report(
    connection: sqlite3.Connection, entity: str, **filters: Any
) -> dict[str, Any]:
    if entity == "clients":
        return build_clients_report(connection, **filters)
    if entity == "deals":
        return build_deals_report(connection, **filters)
    if entity == "tasks":
        return build_tasks_report(connection, **filters)
    raise ValueError(f"Неизвестный тип отчёта: {entity}")
