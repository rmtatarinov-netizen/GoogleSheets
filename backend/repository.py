from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from typing import Any

from .schemas import (
    ClientCreate,
    ClientUpdate,
    DealCreate,
    DealUpdate,
    TaskCreate,
    TaskUpdate,
)

CLOSED_DEAL_STATUSES = ("won", "lost")


def utcnow() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _row_to_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    return dict(row) if row is not None else None


def _like(value: str) -> str:
    return f"%{value.strip()}%"


class ClientRepository:
    def list(
        self,
        connection: sqlite3.Connection,
        search: str | None = None,
        status: str | None = None,
        limit: int | None = 100,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if search:
            clauses.append(
                "(name LIKE ? OR company LIKE ? OR email LIKE ? OR phone LIKE ?)"
            )
            params.extend([_like(search)] * 4)
        if status:
            clauses.append("status = ?")
            params.append(status)
        sql = "SELECT * FROM clients"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY id DESC"
        if limit is not None:
            sql += " LIMIT ? OFFSET ?"
            params.extend([limit, offset])
        return [dict(row) for row in connection.execute(sql, params).fetchall()]

    def get(
        self, connection: sqlite3.Connection, client_id: int
    ) -> dict[str, Any] | None:
        row = connection.execute(
            "SELECT * FROM clients WHERE id = ?", (client_id,)
        ).fetchone()
        return _row_to_dict(row)

    def create(
        self, connection: sqlite3.Connection, data: ClientCreate
    ) -> dict[str, Any]:
        now = utcnow()
        cursor = connection.execute(
            """
            INSERT INTO clients (name, company, email, phone, status, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                data.name.strip(),
                data.company.strip(),
                data.email.strip(),
                data.phone.strip(),
                data.status,
                now,
                now,
            ),
        )
        connection.commit()
        created = self.get(connection, int(cursor.lastrowid))
        assert created is not None
        return created

    def update(
        self,
        connection: sqlite3.Connection,
        client_id: int,
        data: ClientUpdate,
    ) -> dict[str, Any] | None:
        fields = data.model_dump(exclude_unset=True)
        if not fields:
            return self.get(connection, client_id)
        fields["updated_at"] = utcnow()
        assignments = ", ".join(f"{field} = ?" for field in fields)
        params = list(fields.values()) + [client_id]
        cursor = connection.execute(
            f"UPDATE clients SET {assignments} WHERE id = ?", params
        )
        connection.commit()
        if cursor.rowcount == 0:
            return None
        return self.get(connection, client_id)

    def delete(self, connection: sqlite3.Connection, client_id: int) -> bool:
        cursor = connection.execute(
            "DELETE FROM clients WHERE id = ?", (client_id,)
        )
        connection.commit()
        return cursor.rowcount > 0

    def archive(
        self, connection: sqlite3.Connection, client_id: int
    ) -> dict[str, Any] | None:
        return self.update(
            connection, client_id, ClientUpdate(status="archived")
        )


class DealRepository:
    select_sql = """
        SELECT d.*, c.name AS client_name
        FROM deals d
        LEFT JOIN clients c ON c.id = d.client_id
    """

    def list(
        self,
        connection: sqlite3.Connection,
        client_id: int | None = None,
        status: str | None = None,
        search: str | None = None,
        limit: int | None = 100,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if client_id is not None:
            clauses.append("d.client_id = ?")
            params.append(client_id)
        if status:
            clauses.append("d.status = ?")
            params.append(status)
        if search:
            clauses.append(
                "(d.title LIKE ? OR d.description LIKE ? OR c.name LIKE ?)"
            )
            params.extend([_like(search)] * 3)
        sql = self.select_sql
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY d.id DESC"
        if limit is not None:
            sql += " LIMIT ? OFFSET ?"
            params.extend([limit, offset])
        return [dict(row) for row in connection.execute(sql, params).fetchall()]

    def get(
        self, connection: sqlite3.Connection, deal_id: int
    ) -> dict[str, Any] | None:
        row = connection.execute(
            self.select_sql + " WHERE d.id = ?", (deal_id,)
        ).fetchone()
        return _row_to_dict(row)

    def create(
        self, connection: sqlite3.Connection, data: DealCreate
    ) -> dict[str, Any]:
        now = utcnow()
        closed_at = data.closed_at
        if closed_at is None and data.status in CLOSED_DEAL_STATUSES:
            closed_at = now
        cursor = connection.execute(
            """
            INSERT INTO deals
                (client_id, title, amount, status, description, created_at, closed_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                data.client_id,
                data.title.strip(),
                data.amount,
                data.status,
                data.description.strip(),
                now,
                closed_at,
            ),
        )
        connection.commit()
        created = self.get(connection, int(cursor.lastrowid))
        assert created is not None
        return created

    def update(
        self,
        connection: sqlite3.Connection,
        deal_id: int,
        data: DealUpdate,
    ) -> dict[str, Any] | None:
        fields = data.model_dump(exclude_unset=True)
        if not fields:
            return self.get(connection, deal_id)
        if "status" in fields:
            if fields["status"] in CLOSED_DEAL_STATUSES:
                if not fields.get("closed_at"):
                    fields["closed_at"] = utcnow()
            else:
                fields.setdefault("closed_at", None)
        assignments = ", ".join(f"{field} = ?" for field in fields)
        params = list(fields.values()) + [deal_id]
        cursor = connection.execute(
            f"UPDATE deals SET {assignments} WHERE id = ?", params
        )
        connection.commit()
        if cursor.rowcount == 0:
            return None
        return self.get(connection, deal_id)

    def delete(self, connection: sqlite3.Connection, deal_id: int) -> bool:
        cursor = connection.execute("DELETE FROM deals WHERE id = ?", (deal_id,))
        connection.commit()
        return cursor.rowcount > 0


class TaskRepository:
    select_sql = """
        SELECT t.*, c.name AS client_name, d.title AS deal_title
        FROM tasks t
        LEFT JOIN clients c ON c.id = t.client_id
        LEFT JOIN deals d ON d.id = t.deal_id
    """

    def list(
        self,
        connection: sqlite3.Connection,
        client_id: int | None = None,
        deal_id: int | None = None,
        is_done: bool | None = None,
        search: str | None = None,
        limit: int | None = 100,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if client_id is not None:
            clauses.append("t.client_id = ?")
            params.append(client_id)
        if deal_id is not None:
            clauses.append("t.deal_id = ?")
            params.append(deal_id)
        if is_done is not None:
            clauses.append("t.is_done = ?")
            params.append(1 if is_done else 0)
        if search:
            clauses.append(
                "(t.title LIKE ? OR t.description LIKE ? OR c.name LIKE ? OR d.title LIKE ?)"
            )
            params.extend([_like(search)] * 4)
        sql = self.select_sql
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY t.id DESC"
        if limit is not None:
            sql += " LIMIT ? OFFSET ?"
            params.extend([limit, offset])
        rows = connection.execute(sql, params).fetchall()
        return [self._normalize(dict(row)) for row in rows]

    @staticmethod
    def _normalize(row: dict[str, Any]) -> dict[str, Any]:
        row["is_done"] = bool(row.get("is_done"))
        return row

    def get(
        self, connection: sqlite3.Connection, task_id: int
    ) -> dict[str, Any] | None:
        row = connection.execute(
            self.select_sql + " WHERE t.id = ?", (task_id,)
        ).fetchone()
        return self._normalize(dict(row)) if row is not None else None

    def create(
        self, connection: sqlite3.Connection, data: TaskCreate
    ) -> dict[str, Any]:
        cursor = connection.execute(
            """
            INSERT INTO tasks
                (client_id, deal_id, title, description, due_date, is_done, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                data.client_id,
                data.deal_id,
                data.title.strip(),
                data.description.strip(),
                data.due_date,
                1 if data.is_done else 0,
                utcnow(),
            ),
        )
        connection.commit()
        created = self.get(connection, int(cursor.lastrowid))
        assert created is not None
        return created

    def update(
        self,
        connection: sqlite3.Connection,
        task_id: int,
        data: TaskUpdate,
    ) -> dict[str, Any] | None:
        fields = data.model_dump(exclude_unset=True)
        if not fields:
            return self.get(connection, task_id)
        if "is_done" in fields:
            fields["is_done"] = 1 if fields["is_done"] else 0
        assignments = ", ".join(f"{field} = ?" for field in fields)
        params = list(fields.values()) + [task_id]
        cursor = connection.execute(
            f"UPDATE tasks SET {assignments} WHERE id = ?", params
        )
        connection.commit()
        if cursor.rowcount == 0:
            return None
        return self.get(connection, task_id)

    def delete(self, connection: sqlite3.Connection, task_id: int) -> bool:
        cursor = connection.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
        connection.commit()
        return cursor.rowcount > 0

    def set_done(
        self, connection: sqlite3.Connection, task_id: int, is_done: bool
    ) -> dict[str, Any] | None:
        return self.update(connection, task_id, TaskUpdate(is_done=is_done))


clients = ClientRepository()
deals = DealRepository()
tasks = TaskRepository()
