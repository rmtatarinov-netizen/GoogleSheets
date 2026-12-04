from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

ClientStatus = Literal["active", "archived"]
DealStatus = Literal["new", "in_progress", "won", "lost"]


class ClientBase(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    company: str = Field(default="", max_length=200)
    email: str = Field(default="", max_length=200)
    phone: str = Field(default="", max_length=80)
    status: ClientStatus = "active"


class ClientCreate(ClientBase):
    pass


class ClientUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    company: str | None = Field(default=None, max_length=200)
    email: str | None = Field(default=None, max_length=200)
    phone: str | None = Field(default=None, max_length=80)
    status: ClientStatus | None = None


class ClientRead(ClientBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: str
    updated_at: str


class DealBase(BaseModel):
    client_id: int | None = None
    title: str = Field(min_length=1, max_length=200)
    amount: float = Field(default=0, ge=0)
    status: DealStatus = "new"
    description: str = Field(default="", max_length=2000)
    closed_at: str | None = None


class DealCreate(DealBase):
    pass


class DealUpdate(BaseModel):
    client_id: int | None = None
    title: str | None = Field(default=None, min_length=1, max_length=200)
    amount: float | None = Field(default=None, ge=0)
    status: DealStatus | None = None
    description: str | None = Field(default=None, max_length=2000)
    closed_at: str | None = None


class DealRead(DealBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: str
    client_name: str | None = None


class TaskBase(BaseModel):
    client_id: int | None = None
    deal_id: int | None = None
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=2000)
    due_date: str | None = None
    is_done: bool = False


class TaskCreate(TaskBase):
    pass


class TaskUpdate(BaseModel):
    client_id: int | None = None
    deal_id: int | None = None
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    due_date: str | None = None
    is_done: bool | None = None


class TaskRead(TaskBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: str
    client_name: str | None = None
    deal_title: str | None = None


class ReportResponse(BaseModel):
    entity: str
    title: str
    generated_at: str
    columns: list[str]
    rows: list[list[Any]]
    summary: dict[str, Any]
