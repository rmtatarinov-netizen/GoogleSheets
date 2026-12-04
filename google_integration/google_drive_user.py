from __future__ import annotations

import os
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Sequence

from dotenv import load_dotenv
from google.auth.exceptions import RefreshError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from oauthlib.oauth2.rfc6749.errors import AccessDeniedError, OAuth2Error

from .google_drive import LIST_FIELDS, MIME_TYPES, escape_query_value

load_dotenv()

SCOPES = (
    "https://www.googleapis.com/auth/drive",
    "https://www.googleapis.com/auth/spreadsheets",
)
PROJECT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_TOKEN_PATH = Path(
    os.getenv("GOOGLE_OAUTH_TOKEN_FILE", "").strip() or "token.json"
)
DEFAULT_FOLDER_ID = os.getenv("GOOGLE_DRIVE_FOLDER_ID", "")
DEFAULT_LOGIN_HINT = os.getenv("GOOGLE_OAUTH_LOGIN_HINT", "").strip()

USER_FILE_FIELDS = f"{LIST_FIELDS},owners(emailAddress,displayName)"

OAUTH_ACCESS_DENIED_MESSAGE = (
    "Google отклонил авторизацию (access_denied). Для Personal mode войдите "
    "только тем аккаунтом, который создал приложение. Проверьте, что JSON "
    "OAuth-клиента относится к этому же Personal-проекту и что Google Drive API "
    "включён. Если аккаунт Google Workspace, администратор может блокировать "
    "Drive scopes."
)

FOLDER_ID_PATTERN = re.compile(r"/folders/([A-Za-z0-9_-]+)")


class OAuthAccessDeniedError(RuntimeError):
    """Понятная ошибка отказа в OAuth2-авторизации."""


def normalize_folder_id(value: str) -> str:
    """Принимает ID папки или ссылку на неё и возвращает чистый ID."""
    value = value.strip()
    match = FOLDER_ID_PATTERN.search(value)
    if match:
        return match.group(1)
    return value.split("?", 1)[0].split("#", 1)[0]


def discover_client_secrets() -> Path:
    """Находит OAuth2-клиент: переменная окружения или client_secret*.json."""
    configured = os.getenv("GOOGLE_OAUTH_CLIENT_SECRETS", "").strip()
    if configured:
        return Path(configured)
    default = PROJECT_DIR / "client_secret.json"
    if default.is_file():
        return default
    matches = sorted(PROJECT_DIR.glob("client_secret*.json"))
    return matches[0] if matches else default


DEFAULT_CLIENT_SECRETS_PATH = discover_client_secrets()


class GoogleDriveUserCRUD:
    """Работа с Google Drive от имени личного аккаунта через OAuth2."""

    def __init__(
        self,
        client_secrets_path: str | Path = DEFAULT_CLIENT_SECRETS_PATH,
        token_path: str | Path = DEFAULT_TOKEN_PATH,
        folder_id: str = DEFAULT_FOLDER_ID,
        scopes: Sequence[str] = SCOPES,
        login_hint: str = DEFAULT_LOGIN_HINT,
    ) -> None:
        normalized_folder_id = normalize_folder_id(folder_id)
        if not normalized_folder_id:
            raise ValueError(
                "Не задан GOOGLE_DRIVE_FOLDER_ID. Укажите ID рабочей папки в .env "
                "или передайте параметр folder_id."
            )
        self.folder_id = normalized_folder_id
        self.client_secrets_path = Path(client_secrets_path)
        self.token_path = Path(token_path)
        self.scopes = tuple(scopes)
        self.login_hint = (login_hint or "").strip()
        if not self.client_secrets_path.is_file():
            raise FileNotFoundError(
                "Не найден JSON-клиент OAuth2 "
                f"'{self.client_secrets_path}'. Укажите путь в "
                "GOOGLE_OAUTH_CLIENT_SECRETS."
            )
        self.credentials = self._authorize()
        self.service = build(
            "drive", "v3", credentials=self.credentials, cache_discovery=False
        )

    def _authorize(self) -> Credentials:
        credentials: Credentials | None = None
        if self.token_path.is_file():
            try:
                credentials = Credentials.from_authorized_user_file(
                    str(self.token_path), list(self.scopes)
                )
            except ValueError:
                credentials = None

        if credentials and credentials.expired and credentials.refresh_token:
            try:
                credentials.refresh(Request())
            except RefreshError:
                credentials = None

        has_required_scopes = True
        if credentials and hasattr(credentials, "has_scopes"):
            try:
                has_required_scopes = credentials.has_scopes(list(self.scopes))
            except Exception:
                has_required_scopes = True

        if not credentials or not credentials.valid or not has_required_scopes:
            flow = InstalledAppFlow.from_client_secrets_file(
                str(self.client_secrets_path), list(self.scopes)
            )
            flow_kwargs: dict[str, Any] = {"port": 0}
            if self.login_hint:
                flow_kwargs["login_hint"] = self.login_hint
            try:
                credentials = flow.run_local_server(**flow_kwargs)
            except AccessDeniedError as error:
                raise OAuthAccessDeniedError(OAUTH_ACCESS_DENIED_MESSAGE) from error
            except OAuth2Error as error:
                raise OAuthAccessDeniedError(
                    f"Не удалось получить OAuth2-токен: {error}"
                ) from error

        self.token_path.parent.mkdir(parents=True, exist_ok=True)
        self.token_path.write_text(credentials.to_json(), encoding="utf-8")
        try:
            self.token_path.chmod(0o600)
        except OSError:
            pass
        return credentials

    def _query(self, name_contains: str | None = None) -> str:
        query = f"'{escape_query_value(self.folder_id)}' in parents and trashed = false"
        if name_contains:
            query += f" and name contains '{escape_query_value(name_contains)}'"
        return query

    def list_files(
        self, page_size: int = 1000, name_contains: str | None = None
    ) -> list[dict[str, Any]]:
        query = self._query(name_contains)
        files: list[dict[str, Any]] = []
        page_token: str | None = None
        while True:
            response = (
                self.service.files()
                .list(
                    q=query,
                    pageSize=page_size,
                    pageToken=page_token,
                    fields=f"nextPageToken, files({USER_FILE_FIELDS})",
                    supportsAllDrives=True,
                    includeItemsFromAllDrives=True,
                    orderBy="modifiedTime desc",
                )
                .execute()
            )
            files.extend(response.get("files", []))
            page_token = response.get("nextPageToken")
            if not page_token:
                break
        return files

    def create_google_file(
        self,
        name: str,
        kind: str = "document",
        folder_id: str | None = None,
    ) -> dict[str, Any]:
        mime_type = MIME_TYPES.get(kind, kind)
        parent = folder_id or self.folder_id
        return (
            self.service.files()
            .create(
                body={
                    "name": name,
                    "mimeType": mime_type,
                    "parents": [parent],
                },
                fields=USER_FILE_FIELDS,
                supportsAllDrives=True,
            )
            .execute()
        )

    def create_document(
        self, name: str, folder_id: str | None = None
    ) -> dict[str, Any]:
        return self.create_google_file(name, kind="document", folder_id=folder_id)

    def create_spreadsheet(
        self, name: str, folder_id: str | None = None
    ) -> dict[str, Any]:
        return self.create_google_file(
            name, kind="spreadsheet", folder_id=folder_id
        )


if __name__ == "__main__":
    try:
        drive = GoogleDriveUserCRUD()
        stamp = datetime.now().strftime("%Y-%m-%d %H-%M-%S")
        document = drive.create_document(f"Тестовый документ {stamp}")
        spreadsheet = drive.create_spreadsheet(f"Тестовая таблица {stamp}")
    except (
        HttpError,
        ValueError,
        FileNotFoundError,
        OAuthAccessDeniedError,
    ) as error:
        print(f"Ошибка Google Drive API: {error}")
    else:
        for label, file in (
            ("Документ создан", document),
            ("Таблица создана", spreadsheet),
        ):
            owner = (file.get("owners") or [{}])[0].get("displayName")
            print(f"{label}: {file.get('name')}")
            if owner:
                print(f"  Владелец: {owner}")
            print(f"  {file.get('webViewLink')}")
