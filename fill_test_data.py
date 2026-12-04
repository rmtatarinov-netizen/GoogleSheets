from __future__ import annotations

import argparse
import os
import random
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, timedelta
from typing import Any

import requests
from faker import Faker

DEAL_TITLES = [
    "Внедрение CRM",
    "Разработка сайта",
    "Консультация по автоматизации",
    "Настройка Google Таблиц",
    "Интеграция с 1С",
    "Обучение сотрудников",
    "Аудит бизнес-процессов",
    "Разработка мобильного приложения",
    "Настройка рекламной кампании",
    "Техническая поддержка",
    "Автоматизация отчётности",
    "Перенос данных в облако",
]

TASK_TITLES = [
    "Позвонить клиенту",
    "Подготовить коммерческое предложение",
    "Отправить договор",
    "Согласовать встречу",
    "Проверить оплату",
    "Обновить статус сделки",
    "Собрать обратную связь",
    "Подготовить отчёт",
    "Напомнить о встрече",
    "Уточнить требования",
    "Проверить документы",
    "Запланировать демонстрацию",
]

DEAL_STATUSES = (
    ["new"] * 30 + ["in_progress"] * 30 + ["won"] * 30 + ["lost"] * 10
)


def build_client(fake: Faker, index: int) -> dict[str, Any]:
    name = fake.name()
    company = fake.company() if random.random() < 0.72 else ""
    email = (
        fake.company_email()
        if company and random.random() < 0.8
        else fake.free_email()
    )
    return {
        "name": name,
        "company": company,
        "email": email,
        "phone": fake.phone_number(),
        "status": "archived" if random.random() < 0.1 else "active",
    }


def build_deal(
    fake: Faker, client_ids: list[int], index: int
) -> dict[str, Any]:
    status = random.choice(DEAL_STATUSES)
    closed_at = None
    if status in ("won", "lost"):
        closed_at = fake.date_between(
            start_date=date.today() - timedelta(days=180),
            end_date=date.today(),
        ).isoformat()
    return {
        "client_id": random.choice(client_ids) if random.random() < 0.85 else None,
        "title": f"{random.choice(DEAL_TITLES)} #{index + 1}",
        "amount": round(random.uniform(15_000, 2_500_000), 2),
        "status": status,
        "description": fake.sentence(nb_words=10),
        "closed_at": closed_at,
    }


def build_task(
    fake: Faker,
    client_ids: list[int],
    deal_ids: list[int],
    index: int,
) -> dict[str, Any]:
    due_date = fake.date_between(
        start_date=date.today() - timedelta(days=30),
        end_date=date.today() + timedelta(days=90),
    ).isoformat()
    return {
        "client_id": random.choice(client_ids) if random.random() < 0.8 else None,
        "deal_id": random.choice(deal_ids) if random.random() < 0.6 else None,
        "title": f"{random.choice(TASK_TITLES)} #{index + 1}",
        "description": fake.sentence(nb_words=12),
        "due_date": due_date,
        "is_done": random.random() < 0.42,
    }


def post_json(
    base_url: str, path: str, payload: dict[str, Any]
) -> dict[str, Any]:
    response = requests.post(
        f"{base_url}{path}", json=payload, timeout=30
    )
    if response.status_code >= 400:
        raise RuntimeError(
            f"{path}: HTTP {response.status_code}: {response.text[:300]}"
        )
    return response.json()


def create_many(
    base_url: str,
    path: str,
    payloads: list[dict[str, Any]],
    workers: int,
    label: str,
) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=workers) as executor:
        futures = {
            executor.submit(post_json, base_url, path, payload): index
            for index, payload in enumerate(payloads)
        }
        for completed, future in enumerate(as_completed(futures), 1):
            results.append(future.result())
            if completed % 100 == 0 or completed == len(futures):
                print(f"{label}: {completed}/{len(futures)}")
    return results


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Заполняет мини-CRM реалистичными тестовыми данными."
    )
    parser.add_argument(
        "--base-url",
        default=os.getenv("CRM_API_URL", "http://localhost:8000"),
    )
    parser.add_argument("--count", type=int, default=1000)
    parser.add_argument("--workers", type=int, default=10)
    args = parser.parse_args()
    if args.count <= 0:
        print("--count должен быть больше нуля", file=sys.stderr)
        return 2

    base_url = args.base_url.rstrip("/")
    try:
        health = requests.get(f"{base_url}/health", timeout=10)
        health.raise_for_status()
    except requests.RequestException as error:
        print(
            f"API недоступен по адресу {base_url}: {error}\n"
            "Сначала запустите: docker compose up -d --build",
            file=sys.stderr,
        )
        return 1

    fake = Faker("ru_RU")
    Faker.seed(42)
    random.seed(42)

    print(f"Генерация {args.count} клиентов...")
    clients = create_many(
        base_url,
        "/api/clients",
        [build_client(fake, index) for index in range(args.count)],
        args.workers,
        "Клиенты",
    )
    client_ids = [item["id"] for item in clients]

    print(f"Генерация {args.count} сделок...")
    deals = create_many(
        base_url,
        "/api/deals",
        [build_deal(fake, client_ids, index) for index in range(args.count)],
        args.workers,
        "Сделки",
    )
    deal_ids = [item["id"] for item in deals]

    print(f"Генерация {args.count} задач...")
    tasks = create_many(
        base_url,
        "/api/tasks",
        [
            build_task(fake, client_ids, deal_ids, index)
            for index in range(args.count)
        ],
        args.workers,
        "Задачи",
    )

    print(
        "Готово: "
        f"клиентов {len(clients)}, сделок {len(deals)}, задач {len(tasks)}"
    )
    print(f"Откройте Swagger: {base_url}/docs")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
