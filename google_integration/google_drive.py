from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from google.oauth2 import service_account
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

load_dotenv()

SCOPES = ("https://www.googleapis.com/auth/drive",)
DEFAULT_CREDENTIALS_PATH = Path(
    os.getenv("GOOGLE_APPLICATION_CREDENTIALS", "service-account.json")
)
DEFAULT_FOLDER_ID = os.getenv("GOOGLE_DRIVE_FOLDER_ID", "")

LIST_FIELDS = "id,name,mimeType,createdTime,modifiedTime,parents,size,webViewLink"

MIME_TYPES: dict[str, str] = {
    "document": "application/vnd.google-apps.document",
    "spreadsheet": "application/vnd.google-apps.spreadsheet",
    "presentation": "application/vnd.google-apps.presentation",
    "folder": "application/vnd.google-apps.folder",
}


def escape_query_value(value: str) -> str:
    return value.replace("\\", "\\\\").replace("'", "\\'")


class GoogleDriveCRUD:
    def __init__(
        self,
        credentials_path: str | Path = DEFAULT_CREDENTIALS_PATH,
        folder_id: str = DEFAULT_FOLDER_ID,
    ) -> None:
        if not folder_id:
            raise ValueError(
                "Не задан GOOGLE_DRIVE_FOLDER_ID. Укажите ID рабочей папки в .env "
                "или передайте параметр folder_id."
            )
        self.folder_id = folder_id
        self.credentials_path = Path(credentials_path)
        if not self.credentials_path.is_file():
            raise FileNotFoundError(
                "Не найден файл ключа сервисного аккаунта "
                f"'{self.credentials_path}'. Укажите путь в "
                "GOOGLE_APPLICATION_CREDENTIALS."
            )
        credentials = service_account.Credentials.from_service_account_file(
            str(self.credentials_path), scopes=SCOPES
        )
        self.service = build(
            "drive", "v3", credentials=credentials, cache_discovery=False
        )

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
                    fields=f"nextPageToken, files({LIST_FIELDS})",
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

    def get_file(self, file_id: str, fields: str = LIST_FIELDS) -> dict[str, Any]:
        return (
            self.service.files()
            .get(fileId=file_id, fields=fields, supportsAllDrives=True)
            .execute()
        )

    def create_file(
        self,
        name: str,
        kind: str = "document",
        parent_id: str | None = None,
    ) -> dict[str, Any]:
        mime_type = MIME_TYPES.get(kind, kind)
        parent = parent_id or self.folder_id
        return (
            self.service.files()
            .create(
                body={
                    "name": name,
                    "mimeType": mime_type,
                    "parents": [parent],
                },
                fields=LIST_FIELDS,
                supportsAllDrives=True,
            )
            .execute()
        )

    def create_folder(
        self, name: str, parent_id: str | None = None
    ) -> dict[str, Any]:
        return self.create_file(name, kind="folder", parent_id=parent_id)

    def trash_file(self, file_id: str) -> dict[str, Any]:
        return (
            self.service.files()
            .update(
                fileId=file_id,
                body={"trashed": True},
                fields="id,name,trashed",
                supportsAllDrives=True,
            )
            .execute()
        )


if __name__ == "__main__":
    try:
        drive = GoogleDriveCRUD()
        files = drive.list_files()
    except (HttpError, ValueError, FileNotFoundError) as error:
        print(f"Ошибка Google Drive API: {error}")
    else:
        if not files:
            print(f"В папке {drive.folder_id} файлов не найдено.")
        else:
            print(f"Файлов в папке {drive.folder_id}: {len(files)}")
            for file in files:
                print(
                    f"{file.get('id')} | {file.get('name')} | "
                    f"{file.get('mimeType')} | {file.get('modifiedTime')}"
                )
