from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Iterable, Literal, Mapping, Sequence

from dotenv import load_dotenv
from google.oauth2 import service_account
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

load_dotenv()

SCOPES = ("https://www.googleapis.com/auth/spreadsheets",)
DEFAULT_SPREADSHEET_ID = os.getenv("GOOGLE_SHEETS_SPREADSHEET_ID", "")
DEFAULT_SHEET_NAME = os.getenv("GOOGLE_SHEETS_SHEET_NAME", "Лист1")
DEFAULT_CREDENTIALS_PATH = Path(
    os.getenv("GOOGLE_APPLICATION_CREDENTIALS", "service-account.json")
)

ValueInputOption = Literal["RAW", "USER_ENTERED"]


class GoogleSheetsCRUD:
    def __init__(
        self,
        spreadsheet_id: str = DEFAULT_SPREADSHEET_ID,
        sheet_name: str = DEFAULT_SHEET_NAME,
        credentials_path: str | Path = DEFAULT_CREDENTIALS_PATH,
        credentials: Any | None = None,
    ) -> None:
        if not spreadsheet_id:
            raise ValueError(
                "Не задан GOOGLE_SHEETS_SPREADSHEET_ID. Укажите ID таблицы в .env "
                "или передайте параметр spreadsheet_id."
            )
        self.spreadsheet_id = spreadsheet_id
        self.sheet_name = sheet_name
        self._sheet_ids: dict[str, int] = {}
        if credentials is not None:
            self.credentials = credentials
            self.credentials_path = Path(credentials_path)
            self.service = build(
                "sheets", "v4", credentials=credentials, cache_discovery=False
            )
            return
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
        self.credentials = credentials
        self.service = build(
            "sheets", "v4", credentials=credentials, cache_discovery=False
        )

    def _range(self, a1_range: str | None = None, sheet_name: str | None = None) -> str:
        name = (sheet_name or self.sheet_name).replace("'", "''")
        if a1_range:
            return f"'{name}'!{a1_range}"
        return f"'{name}'"

    def _values(self) -> Any:
        return self.service.spreadsheets().values()

    def get_all_values(self, sheet_name: str | None = None) -> list[list[Any]]:
        return self.get_range(sheet_name=sheet_name)

    def get_range(
        self, a1_range: str | None = None, sheet_name: str | None = None
    ) -> list[list[Any]]:
        response = (
            self._values()
            .get(
                spreadsheetId=self.spreadsheet_id,
                range=self._range(a1_range, sheet_name),
            )
            .execute()
        )
        return response.get("values", [])

    def get_cell(self, cell: str, sheet_name: str | None = None) -> Any:
        values = self.get_range(cell, sheet_name)
        return values[0][0] if values and values[0] else None

    def append_row(
        self,
        values: Sequence[Any],
        a1_range: str | None = None,
        value_input_option: ValueInputOption = "USER_ENTERED",
        sheet_name: str | None = None,
    ) -> dict[str, Any]:
        return self.append_rows([values], a1_range, value_input_option, sheet_name)

    def append_rows(
        self,
        rows: Iterable[Sequence[Any]],
        a1_range: str | None = None,
        value_input_option: ValueInputOption = "USER_ENTERED",
        sheet_name: str | None = None,
    ) -> dict[str, Any]:
        return (
            self._values()
            .append(
                spreadsheetId=self.spreadsheet_id,
                range=self._range(a1_range, sheet_name),
                valueInputOption=value_input_option,
                insertDataOption="INSERT_ROWS",
                body={"values": [list(row) for row in rows]},
            )
            .execute()
        )

    def write_range(
        self,
        a1_range: str,
        values: Sequence[Sequence[Any]],
        value_input_option: ValueInputOption = "USER_ENTERED",
        sheet_name: str | None = None,
    ) -> dict[str, Any]:
        return (
            self._values()
            .update(
                spreadsheetId=self.spreadsheet_id,
                range=self._range(a1_range, sheet_name),
                valueInputOption=value_input_option,
                body={"values": [list(row) for row in values]},
            )
            .execute()
        )

    def update_range(
        self,
        a1_range: str,
        values: Sequence[Sequence[Any]],
        value_input_option: ValueInputOption = "USER_ENTERED",
        sheet_name: str | None = None,
    ) -> dict[str, Any]:
        return self.write_range(a1_range, values, value_input_option, sheet_name)

    def update_cell(
        self, cell: str, value: Any, sheet_name: str | None = None
    ) -> dict[str, Any]:
        return self.write_range(cell, [[value]], sheet_name=sheet_name)

    def clear_range(
        self, a1_range: str, sheet_name: str | None = None
    ) -> dict[str, Any]:
        return (
            self._values()
            .clear(
                spreadsheetId=self.spreadsheet_id,
                range=self._range(a1_range, sheet_name),
                body={},
            )
            .execute()
        )

    def batch_update(
        self, requests: Sequence[Mapping[str, Any]]
    ) -> dict[str, Any]:
        return (
            self.service.spreadsheets()
            .batchUpdate(
                spreadsheetId=self.spreadsheet_id,
                body={"requests": list(requests)},
            )
            .execute()
        )

    def get_sheet_id(self, sheet_name: str | None = None) -> int:
        name = sheet_name or self.sheet_name
        if name not in self._sheet_ids:
            metadata = (
                self.service.spreadsheets()
                .get(spreadsheetId=self.spreadsheet_id, fields="sheets.properties")
                .execute()
            )
            for sheet in metadata.get("sheets", []):
                properties = sheet.get("properties", {})
                if properties.get("title") == name:
                    self._sheet_ids[name] = int(properties["sheetId"])
                    break
            else:
                raise ValueError(f"Лист '{name}' не найден")
        return self._sheet_ids[name]

    def _resolve_sheet_id(self) -> int:
        return self.get_sheet_id()

    def get_sheet_names(self) -> list[str]:
        metadata = (
            self.service.spreadsheets()
            .get(spreadsheetId=self.spreadsheet_id, fields="sheets.properties.title")
            .execute()
        )
        return [
            str(sheet.get("properties", {}).get("title", ""))
            for sheet in metadata.get("sheets", [])
            if sheet.get("properties", {}).get("title")
        ]

    def get_first_sheet_name(self) -> str:
        names = self.get_sheet_names()
        if not names:
            raise ValueError("В таблице нет листов")
        return names[0]

    def create_sheet(
        self, title: str, row_count: int = 200, column_count: int = 8
    ) -> int:
        try:
            return self.get_sheet_id(title)
        except ValueError:
            pass
        response = self.batch_update(
            [
                {
                    "addSheet": {
                        "properties": {
                            "title": title,
                            "gridProperties": {
                                "rowCount": row_count,
                                "columnCount": column_count,
                            },
                        }
                    }
                }
            ]
        )
        sheet_id = int(response["replies"][0]["addSheet"]["properties"]["sheetId"])
        self._sheet_ids[title] = sheet_id
        return sheet_id

    def delete_sheet(self, title: str) -> dict[str, Any]:
        sheet_id = self.get_sheet_id(title)
        response = self.batch_update([{"deleteSheet": {"sheetId": sheet_id}}])
        self._sheet_ids.pop(title, None)
        return response

    @classmethod
    def _format_fields(
        cls, value: Mapping[str, Any], prefix: str = "userEnteredFormat"
    ) -> str:
        fields: list[str] = []
        for key, item in value.items():
            path = f"{prefix}.{key}"
            if isinstance(item, Mapping) and item:
                fields.append(cls._format_fields(item, path))
            else:
                fields.append(path)
        return ",".join(fields)

    @staticmethod
    def _grid_range(
        sheet_id: int,
        start_row: int,
        start_column: int,
        end_row: int,
        end_column: int,
    ) -> dict[str, int]:
        if (
            start_row < 1
            or start_column < 1
            or end_row < start_row
            or end_column < start_column
        ):
            raise ValueError("Некорректный диапазон ячеек")
        return {
            "sheetId": sheet_id,
            "startRowIndex": start_row - 1,
            "endRowIndex": end_row,
            "startColumnIndex": start_column - 1,
            "endColumnIndex": end_column,
        }

    @classmethod
    def repeat_cell_request(
        cls,
        sheet_id: int,
        start_row: int,
        start_column: int,
        end_row: int,
        end_column: int,
        cell_format: Mapping[str, Any],
    ) -> dict[str, Any]:
        return {
            "repeatCell": {
                "range": cls._grid_range(
                    sheet_id,
                    start_row,
                    start_column,
                    end_row,
                    end_column,
                ),
                "cell": {"userEnteredFormat": dict(cell_format)},
                "fields": cls._format_fields(cell_format),
            }
        }

    def format_range(
        self,
        start_row: int,
        start_column: int,
        end_row: int,
        end_column: int,
        cell_format: Mapping[str, Any],
        sheet_name: str | None = None,
    ) -> dict[str, Any]:
        return self.batch_update(
            [
                self.repeat_cell_request(
                    self.get_sheet_id(sheet_name),
                    start_row,
                    start_column,
                    end_row,
                    end_column,
                    cell_format,
                )
            ]
        )

    @classmethod
    def merge_cells_request(
        cls,
        sheet_id: int,
        start_row: int,
        start_column: int,
        end_row: int,
        end_column: int,
    ) -> dict[str, Any]:
        return {
            "mergeCells": {
                "range": cls._grid_range(
                    sheet_id,
                    start_row,
                    start_column,
                    end_row,
                    end_column,
                ),
                "mergeType": "MERGE_ALL",
            }
        }

    def merge_cells(
        self,
        start_row: int,
        start_column: int,
        end_row: int,
        end_column: int,
        sheet_name: str | None = None,
    ) -> dict[str, Any]:
        return self.batch_update(
            [
                self.merge_cells_request(
                    self.get_sheet_id(sheet_name),
                    start_row,
                    start_column,
                    end_row,
                    end_column,
                )
            ]
        )

    @staticmethod
    def column_widths_requests(
        sheet_id: int, widths: Mapping[int, int]
    ) -> list[dict[str, Any]]:
        return [
            {
                "updateDimensionProperties": {
                    "range": {
                        "sheetId": sheet_id,
                        "dimension": "COLUMNS",
                        "startIndex": column - 1,
                        "endIndex": column,
                    },
                    "properties": {"pixelSize": size},
                    "fields": "pixelSize",
                }
            }
            for column, size in widths.items()
        ]

    def set_column_widths(
        self, widths: Mapping[int, int], sheet_name: str | None = None
    ) -> dict[str, Any]:
        return self.batch_update(
            self.column_widths_requests(self.get_sheet_id(sheet_name), widths)
        )

    @staticmethod
    def row_heights_requests(
        sheet_id: int, heights: Mapping[int, int]
    ) -> list[dict[str, Any]]:
        return [
            {
                "updateDimensionProperties": {
                    "range": {
                        "sheetId": sheet_id,
                        "dimension": "ROWS",
                        "startIndex": row - 1,
                        "endIndex": row,
                    },
                    "properties": {"pixelSize": size},
                    "fields": "pixelSize",
                }
            }
            for row, size in heights.items()
        ]

    def set_row_heights(
        self, heights: Mapping[int, int], sheet_name: str | None = None
    ) -> dict[str, Any]:
        return self.batch_update(
            self.row_heights_requests(self.get_sheet_id(sheet_name), heights)
        )

    @staticmethod
    def freeze_rows_request(sheet_id: int, row_count: int) -> dict[str, Any]:
        return {
            "updateSheetProperties": {
                "properties": {
                    "sheetId": sheet_id,
                    "gridProperties": {"frozenRowCount": row_count},
                },
                "fields": "gridProperties.frozenRowCount",
            }
        }

    def freeze_rows(
        self, row_count: int, sheet_name: str | None = None
    ) -> dict[str, Any]:
        return self.batch_update(
            [self.freeze_rows_request(self.get_sheet_id(sheet_name), row_count)]
        )

    @staticmethod
    def tab_color_request(
        sheet_id: int, color: Mapping[str, float]
    ) -> dict[str, Any]:
        return {
            "updateSheetProperties": {
                "properties": {
                    "sheetId": sheet_id,
                    "tabColor": dict(color),
                },
                "fields": "tabColor",
            }
        }

    def set_tab_color(
        self, color: Mapping[str, float], sheet_name: str | None = None
    ) -> dict[str, Any]:
        return self.batch_update(
            [self.tab_color_request(self.get_sheet_id(sheet_name), color)]
        )

    def _delete_dimension(
        self,
        dimension: Literal["ROWS", "COLUMNS"],
        start_index: int,
        end_index: int,
        sheet_name: str | None = None,
    ) -> dict[str, Any]:
        if end_index <= start_index:
            raise ValueError("end_index должен быть больше start_index")
        return (
            self.service.spreadsheets()
            .batchUpdate(
                spreadsheetId=self.spreadsheet_id,
                body={
                    "requests": [
                        {
                            "deleteDimension": {
                                "range": {
                                    "sheetId": self.get_sheet_id(sheet_name),
                                    "dimension": dimension,
                                    "startIndex": start_index,
                                    "endIndex": end_index,
                                }
                            }
                        }
                    ]
                },
            )
            .execute()
        )

    def delete_rows(
        self,
        start_row: int,
        end_row: int | None = None,
        sheet_name: str | None = None,
    ) -> dict[str, Any]:
        if start_row < 1:
            raise ValueError("Номера строк начинаются с 1")
        return self._delete_dimension(
            "ROWS",
            start_row - 1,
            end_row if end_row is not None else start_row,
            sheet_name,
        )

    def delete_columns(
        self,
        start_column: int,
        end_column: int | None = None,
        sheet_name: str | None = None,
    ) -> dict[str, Any]:
        if start_column < 1:
            raise ValueError("Номера столбцов начинаются с 1")
        return self._delete_dimension(
            "COLUMNS",
            start_column - 1,
            end_column if end_column is not None else start_column,
            sheet_name,
        )


if __name__ == "__main__":
    sheets = GoogleSheetsCRUD(
        spreadsheet_id=DEFAULT_SPREADSHEET_ID,
        sheet_name=DEFAULT_SHEET_NAME,
    )
    try:
        for row in sheets.get_all_values():
            print("\t".join(str(cell) for cell in row))
    except HttpError as error:
        print(f"Ошибка Google Sheets API: {error}")
