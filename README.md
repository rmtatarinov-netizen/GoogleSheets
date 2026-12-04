# Mini CRM + Google Sheets/Drive

Учебный проект: мини-CRM для клиентов, сделок и задач с REST API на FastAPI,
SQLite, Docker Compose, Tkinter-интерфейсом и выгрузкой отчётов в Google
Drive/Google Sheets от имени пользователя через OAuth2.

Проект закрывает домашнее задание: настроен Google Cloud (Drive API + Sheets API),
реализованы модули Google Drive/Sheets, CRUD-API, база данных, тестовые данные,
графический интерфейс, Docker-запуск и отчёты в Google Таблицах.

## Возможности

- REST API для клиентов, сделок и задач: создание, чтение, изменение, удаление,
  поиск и фильтрация.
- SQLite-база с индексами, WAL-режимом и внешними ключами.
- FastAPI Swagger UI: `http://localhost:8000/docs`.
- Tkinter GUI: вкладки клиентов, сделок и задач, поиск, фильтры, формы,
  архивирование клиентов, переключение статуса задач.
- Экспорт отчётов по клиентам, сделкам и задачам в новую Google Таблицу.
- Оформление отчёта: заголовок, сводка, таблица, границы, цвета, ширины
  столбцов, закреплённые строки, ссылка на созданный файл.
- Генератор реалистичных тестовых данных (`Faker`, `ru_RU`).
- Docker Compose для запуска backend одной командой.
- Тесты `unittest` без реальных обращений к Google API.

## Быстрый старт

### 1. Запуск backend в Docker

```bash
cp .env.example .env
# заполните значения в .env
docker compose up -d --build
curl http://localhost:8000/health
```

- API: `http://localhost:8000`
- Swagger: `http://localhost:8000/docs`
- SQLite: `data/crm.db` (создаётся автоматически)
- Логи: `docker compose logs -f backend`
- Остановка: `docker compose down`

### 2. Тестовые данные

```bash
source .venv/bin/activate
pip install -r requirements.txt
python fill_test_data.py --count 1000 --workers 12
```

Скрипт создаёт по 1000 клиентов, сделок и задач через API. Параметр
`--base-url` позволяет указать другой адрес, например
`http://localhost:8000`.

### 3. Графический интерфейс

GUI запускается локально и обращается к API:

```bash
source .venv/bin/activate
python -m gui.app
```

На Ubuntu при отсутствии Tkinter установите системный пакет:

```bash
sudo apt install python3-tk
```

В GUI можно изменить адрес API в верхней панели. Настройки Google
(пути к JSON, токен, ID папки) сохраняются в
`config/google_settings.json` и в `.env`-переменные не попадают.

### 4. Отчёт в Google Sheets

1. Заполните `.env` и настройте OAuth2, как описано ниже.
2. Запустите GUI и нажмите «Экспорт в Google» на нужной вкладке.
3. При первом экспорте откроется браузер для входа в Google.
4. После авторизации токен сохранится в `token.json`, а в Google Drive
   появится новая таблица с отчётом.

Если `token.json` был создан старой версией проекта только со scope Drive,
удалите его и авторизуйтесь заново: для записи в Sheets нужен scope
`https://www.googleapis.com/auth/spreadsheets`.

## Настройка Google Cloud

1. Создайте проект в [Google Cloud Console](https://console.cloud.google.com/).
2. Включите **Google Drive API** и **Google Sheets API**
   («APIs & Services» → «Library»).
3. Настройте «OAuth consent screen». Для личного тестового проекта достаточно
   режима Testing и своего аккаунта в списке тестовых пользователей.
4. Создайте OAuth-клиент типа **Desktop app**
   («APIs & Services» → «Credentials» → «Create Credentials» → «OAuth client ID»).
5. Скачайте JSON и положите его в корень проекта, например
   `client_secret.json`.
6. Создайте папку на Google Drive для отчётов и скопируйте её ID из URL:
   `https://drive.google.com/drive/folders/<FOLDER_ID>`.
7. Заполните `.env`:

| Переменная | Назначение |
| --- | --- |
| `GOOGLE_OAUTH_CLIENT_SECRETS` | путь к JSON OAuth-клиента Desktop app |
| `GOOGLE_OAUTH_TOKEN_FILE` | файл токена, по умолчанию `token.json` |
| `GOOGLE_DRIVE_FOLDER_ID` | ID или ссылка на папку для отчётов |
| `GOOGLE_OAUTH_LOGIN_HINT` | необязательный e-mail для подсказки аккаунта |
| `GOOGLE_APPLICATION_CREDENTIALS` | JSON сервисного аккаунта (для старых модулей) |
| `GOOGLE_SHEETS_SPREADSHEET_ID` | ID таблицы для старого `report_app.py` |
| `GOOGLE_SHEETS_SHEET_NAME` | имя листа-источника для старого `report_app.py` |
| `REPORT_DEFAULT_MANAGER` | ответственный по умолчанию |

OAuth2-токен создаётся автоматически при первом экспорте. Не коммитьте
`token.json`, `client_secret*.json`, JSON сервисного аккаунта и `.env`.

## API

Базовый URL: `http://localhost:8000`.

| Метод | Путь | Назначение |
| --- | --- | --- |
| `GET` | `/health` | проверка доступности |
| `GET` | `/docs` | Swagger UI |
| `GET` | `/api/clients` | список клиентов (`search`, `status`, `limit`, `offset`) |
| `POST` | `/api/clients` | создать клиента |
| `GET` | `/api/clients/{id}` | получить клиента |
| `PUT` | `/api/clients/{id}` | изменить клиента |
| `POST` | `/api/clients/{id}/archive` | перевести в архив |
| `DELETE` | `/api/clients/{id}` | удалить клиента |
| `GET` | `/api/deals` | список сделок (`client_id`, `status`, `search`, `limit`, `offset`) |
| `POST` | `/api/deals` | создать сделку |
| `GET` | `/api/deals/{id}` | получить сделку |
| `PUT` | `/api/deals/{id}` | изменить сделку |
| `DELETE` | `/api/deals/{id}` | удалить сделку |
| `GET` | `/api/tasks` | список задач (`client_id`, `deal_id`, `is_done`, `search`, `limit`, `offset`) |
| `POST` | `/api/tasks` | создать задачу |
| `GET` | `/api/tasks/{id}` | получить задачу |
| `PUT` | `/api/tasks/{id}` | изменить задачу |
| `POST` | `/api/tasks/{id}/toggle` | переключить выполнение |
| `DELETE` | `/api/tasks/{id}` | удалить задачу |
| `GET` | `/api/reports/clients` | отчёт по клиентам |
| `GET` | `/api/reports/deals` | отчёт по сделкам |
| `GET` | `/api/reports/tasks` | отчёт по задачам |

Статусы клиентов: `active`, `archived`. Статусы сделок: `new`, `in_progress`,
`won`, `lost`. Отчёты возвращают `columns`, `rows`, `summary` и используются GUI
для выгрузки в Google Sheets.

Пример:

```bash
curl -X POST http://localhost:8000/api/clients \
  -H 'Content-Type: application/json' \
  -d '{"name":"Иван Петров","company":"ООО Ромашка","email":"ivan@example.com"}'
```

## Разработка без Docker

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export DATABASE_PATH=data/crm.db
uvicorn backend.main:app --reload
```

Для работы старого автономного генератора отчётов:

```bash
python report_app.py
```

## Тесты

```bash
source .venv/bin/activate
python -m unittest discover -s tests -v
```

Покрыты CRUD-API, фильтры, отчёты, OAuth/Drive/Sheets-модули и форматирование
отчётов. Внешние Google-вызовы замоканы, реальные credentials для тестов не нужны.

## Структура проекта

```
.
├── backend/
│   ├── main.py            # FastAPI-приложение, /health, /docs
│   ├── config.py          # пути и настройки
│   ├── database.py        # SQLite, схема, WAL
│   ├── schemas.py         # Pydantic-схемы
│   ├── repository.py      # CRUD-операции
│   ├── reports.py         # агрегаты отчётов
│   └── routers/           # clients, deals, tasks, reports
├── google_integration/
│   ├── google_drive.py    # Drive API через сервисный аккаунт
│   ├── google_drive_user.py # OAuth2 Drive + Sheets
│   ├── google_sheets.py   # GoogleSheetsCRUD
│   └── report_writer.py   # оформление и экспорт отчёта
├── gui/
│   ├── app.py             # Tkinter-интерфейс
│   ├── api_client.py      # HTTP-клиент API
│   └── settings.py        # настройки Google для GUI
├── tests/                 # unittest-тесты
├── data/                  # SQLite (не коммитится)
├── config/                # локальные настройки GUI (не коммитится)
├── docs/screenshots/      # скриншоты для сдачи
├── fill_test_data.py      # генератор тестовых данных
├── report_app.py          # старый автономный генератор отчётов
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
├── .env.example
└── README.md
```

## Скриншоты для сдачи

Рекомендуется приложить:

1. Swagger UI со списком эндпоинтов.
2. Вкладки GUI «Клиенты», «Сделки», «Задачи» с тестовыми данными.
3. Окно экспорта отчёта и ссылку на созданную Google Таблицу.
4. Google Drive с файлами отчётов.
5. Вывод `docker compose ps` и `curl http://localhost:8000/health`.

## Безопасность

- Не коммитьте `.env`, `token.json`, `client_secret*.json`, JSON сервисного
  аккаунта и локальную базу `data/crm.db`.
- Секреты и база уже добавлены в `.gitignore`.
- Если ключ попал в репозиторий, отзовите его в Google Cloud Console и выпустите
  новый.
