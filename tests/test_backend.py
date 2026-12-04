import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend import database
from backend.main import create_app


class BackendApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.db_path = Path(self.temp_dir.name) / "crm-test.db"
        self.db_patch = patch.object(database, "DATABASE_PATH", self.db_path)
        self.db_patch.start()
        self.addCleanup(self.db_patch.stop)
        database.init_db()
        self.client = TestClient(create_app())

    def _create_client(self, name: str = "Иван Петров") -> dict:
        response = self.client.post(
            "/api/clients",
            json={
                "name": name,
                "company": "ООО Ромашка",
                "email": "ivan@example.com",
                "phone": "+7 900 000-00-00",
                "status": "active",
            },
        )
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()

    def test_health(self) -> None:
        response = self.client.get("/health")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})

    def test_client_crud_search_and_archive(self) -> None:
        client = self._create_client()
        client_id = client["id"]

        listing = self.client.get("/api/clients", params={"search": "Петров"})
        self.assertEqual(listing.status_code, 200)
        self.assertEqual(len(listing.json()), 1)

        update = self.client.put(
            f"/api/clients/{client_id}",
            json={"company": "ООО Лютик"},
        )
        self.assertEqual(update.status_code, 200)
        self.assertEqual(update.json()["company"], "ООО Лютик")

        archive = self.client.post(f"/api/clients/{client_id}/archive")
        self.assertEqual(archive.status_code, 200)
        self.assertEqual(archive.json()["status"], "archived")

        filtered = self.client.get(
            "/api/clients", params={"status": "archived"}
        )
        self.assertEqual(len(filtered.json()), 1)

        delete = self.client.delete(f"/api/clients/{client_id}")
        self.assertEqual(delete.status_code, 204)
        self.assertEqual(self.client.get(f"/api/clients/{client_id}").status_code, 404)

    def test_deals_filter_and_report_summary(self) -> None:
        first = self._create_client("Анна Смирнова")
        second = self._create_client("Павел Орлов")

        deal_one = self.client.post(
            "/api/deals",
            json={
                "client_id": first["id"],
                "title": "Внедрение CRM",
                "amount": 100000,
                "status": "won",
            },
        )
        self.assertEqual(deal_one.status_code, 201, deal_one.text)
        self.assertEqual(deal_one.json()["status"], "won")
        self.assertIsNotNone(deal_one.json()["closed_at"])

        deal_two = self.client.post(
            "/api/deals",
            json={
                "client_id": second["id"],
                "title": "Разработка сайта",
                "amount": 50000,
                "status": "in_progress",
            },
        )
        self.assertEqual(deal_two.status_code, 201, deal_two.text)

        filtered = self.client.get(
            "/api/deals", params={"status": "in_progress"}
        )
        self.assertEqual(len(filtered.json()), 1)
        self.assertEqual(filtered.json()[0]["title"], "Разработка сайта")

        by_client = self.client.get(
            "/api/deals", params={"client_id": first["id"]}
        )
        self.assertEqual(len(by_client.json()), 1)

        report = self.client.get("/api/reports/deals")
        self.assertEqual(report.status_code, 200)
        summary = report.json()["summary"]
        self.assertEqual(summary["Всего сделок"], 2)
        self.assertEqual(summary["Общая сумма, ₽"], 150000)
        self.assertEqual(summary["Средняя сумма, ₽"], 75000)
        self.assertEqual(summary["Успешные"], 1)
        self.assertEqual(summary["В работе"], 1)

    def test_tasks_toggle_and_report(self) -> None:
        client = self._create_client()
        deal = self.client.post(
            "/api/deals",
            json={
                "client_id": client["id"],
                "title": "Сделка для задачи",
                "amount": 1000,
                "status": "new",
            },
        ).json()
        task = self.client.post(
            "/api/tasks",
            json={
                "client_id": client["id"],
                "deal_id": deal["id"],
                "title": "Позвонить клиенту",
                "due_date": "2020-01-01",
                "is_done": False,
            },
        )
        self.assertEqual(task.status_code, 201, task.text)
        task_id = task.json()["id"]

        toggle = self.client.post(f"/api/tasks/{task_id}/toggle")
        self.assertEqual(toggle.status_code, 200)
        self.assertTrue(toggle.json()["is_done"])

        done = self.client.get("/api/tasks", params={"is_done": "true"})
        self.assertEqual(len(done.json()), 1)

        report = self.client.get("/api/reports/tasks")
        self.assertEqual(report.status_code, 200)
        self.assertEqual(report.json()["summary"]["Всего задач"], 1)
        self.assertEqual(report.json()["summary"]["Выполнено"], 1)

    def test_validation_errors(self) -> None:
        response = self.client.post("/api/clients", json={"name": ""})

        self.assertEqual(response.status_code, 422)

    def test_missing_record_returns_404(self) -> None:
        self.assertEqual(self.client.get("/api/clients/999").status_code, 404)
        self.assertEqual(self.client.get("/api/deals/999").status_code, 404)
        self.assertEqual(self.client.get("/api/tasks/999").status_code, 404)


if __name__ == "__main__":
    unittest.main()
