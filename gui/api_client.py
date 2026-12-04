from __future__ import annotations

import os
from typing import Any

import requests

DEFAULT_API_URL = os.getenv("CRM_API_URL", "http://localhost:8000").rstrip("/")


class ApiError(RuntimeError):
    pass


class CrmApiClient:
    def __init__(self, base_url: str = DEFAULT_API_URL) -> None:
        self.base_url = base_url.rstrip("/")
        self.session = requests.Session()
        self.session.headers.update({"Accept": "application/json"})

    def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json: dict[str, Any] | None = None,
    ) -> Any:
        url = f"{self.base_url}{path}"
        try:
            response = self.session.request(
                method,
                url,
                params=params,
                json=json,
                timeout=30,
            )
        except requests.RequestException as error:
            raise ApiError(
                f"Не удалось подключиться к API {self.base_url}: {error}"
            ) from error
        if response.status_code >= 400:
            detail = response.text
            try:
                payload = response.json()
                detail = payload.get("detail", detail)
            except ValueError:
                pass
            raise ApiError(f"Ошибка API ({response.status_code}): {detail}")
        if response.status_code == 204 or not response.content:
            return None
        return response.json()

    def health(self) -> dict[str, Any]:
        return self._request("GET", "/health")

    def list_clients(
        self,
        search: str | None = None,
        status: str | None = None,
        limit: int = 1000,
    ) -> list[dict[str, Any]]:
        params: dict[str, Any] = {"limit": limit}
        if search:
            params["search"] = search
        if status:
            params["status"] = status
        return self._request("GET", "/api/clients", params=params)

    def create_client(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request("POST", "/api/clients", json=payload)

    def update_client(
        self, client_id: int, payload: dict[str, Any]
    ) -> dict[str, Any]:
        return self._request(
            "PUT", f"/api/clients/{client_id}", json=payload
        )

    def delete_client(self, client_id: int) -> None:
        self._request("DELETE", f"/api/clients/{client_id}")

    def archive_client(self, client_id: int) -> dict[str, Any]:
        return self._request("POST", f"/api/clients/{client_id}/archive")

    def list_deals(
        self,
        search: str | None = None,
        status: str | None = None,
        client_id: int | None = None,
        limit: int = 1000,
    ) -> list[dict[str, Any]]:
        params: dict[str, Any] = {"limit": limit}
        if search:
            params["search"] = search
        if status:
            params["status"] = status
        if client_id:
            params["client_id"] = client_id
        return self._request("GET", "/api/deals", params=params)

    def create_deal(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request("POST", "/api/deals", json=payload)

    def update_deal(
        self, deal_id: int, payload: dict[str, Any]
    ) -> dict[str, Any]:
        return self._request("PUT", f"/api/deals/{deal_id}", json=payload)

    def delete_deal(self, deal_id: int) -> None:
        self._request("DELETE", f"/api/deals/{deal_id}")

    def list_tasks(
        self,
        search: str | None = None,
        client_id: int | None = None,
        deal_id: int | None = None,
        is_done: bool | None = None,
        limit: int = 1000,
    ) -> list[dict[str, Any]]:
        params: dict[str, Any] = {"limit": limit}
        if search:
            params["search"] = search
        if client_id:
            params["client_id"] = client_id
        if deal_id:
            params["deal_id"] = deal_id
        if is_done is not None:
            params["is_done"] = str(is_done).lower()
        return self._request("GET", "/api/tasks", params=params)

    def create_task(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request("POST", "/api/tasks", json=payload)

    def update_task(
        self, task_id: int, payload: dict[str, Any]
    ) -> dict[str, Any]:
        return self._request("PUT", f"/api/tasks/{task_id}", json=payload)

    def delete_task(self, task_id: int) -> None:
        self._request("DELETE", f"/api/tasks/{task_id}")

    def toggle_task(self, task_id: int) -> dict[str, Any]:
        return self._request("POST", f"/api/tasks/{task_id}/toggle")

    def report(
        self,
        entity: str,
        *,
        search: str | None = None,
        status: str | None = None,
        client_id: int | None = None,
        deal_id: int | None = None,
        is_done: bool | None = None,
    ) -> dict[str, Any]:
        params: dict[str, Any] = {}
        if search:
            params["search"] = search
        if status:
            params["status"] = status
        if client_id:
            params["client_id"] = client_id
        if deal_id:
            params["deal_id"] = deal_id
        if is_done is not None:
            params["is_done"] = str(is_done).lower()
        return self._request(
            "GET", f"/api/reports/{entity}", params=params
        )
