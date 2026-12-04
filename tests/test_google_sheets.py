import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from google_integration.google_sheets import GoogleSheetsCRUD

SPREADSHEET_ID = "spreadsheet-123"
SHEET_NAME = "Лист1"


class GoogleSheetsCRUDTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.credentials_path = Path(self.temp_dir.name) / "service-account.json"
        self.credentials_path.write_text("{}", encoding="utf-8")

        self.build_patch = patch("google_integration.google_sheets.build")
        self.build_mock = self.build_patch.start()
        self.addCleanup(self.build_patch.stop)

        self.credentials_patch = patch(
            "google_integration.google_sheets.service_account.Credentials.from_service_account_file",
            return_value=MagicMock(),
        )
        self.credentials_patch.start()
        self.addCleanup(self.credentials_patch.stop)

        self.service = MagicMock()
        self.spreadsheets = self.service.spreadsheets.return_value
        self.values = self.spreadsheets.values.return_value
        self.build_mock.return_value = self.service
        self.sheets = GoogleSheetsCRUD(
            spreadsheet_id=SPREADSHEET_ID,
            sheet_name=SHEET_NAME,
            credentials_path=self.credentials_path,
        )

    def test_requires_spreadsheet_id(self) -> None:
        with self.assertRaises(ValueError):
            GoogleSheetsCRUD(
                spreadsheet_id="", credentials_path=self.credentials_path
            )

    def test_missing_credentials_file(self) -> None:
        with self.assertRaises(FileNotFoundError):
            GoogleSheetsCRUD(
                spreadsheet_id=SPREADSHEET_ID,
                credentials_path=Path(self.temp_dir.name) / "missing.json",
            )

    def test_range_escapes_single_quotes(self) -> None:
        self.assertEqual(self.sheets._range("A1:B2"), f"'{SHEET_NAME}'!A1:B2")
        self.assertEqual(
            self.sheets._range("A1", sheet_name="Мой 'лист'"),
            "'Мой ''лист'''!A1",
        )

    def test_get_range(self) -> None:
        self.values.get.return_value.execute.return_value = {
            "values": [["a", "b"]]
        }

        result = self.sheets.get_range("A1:B1")

        self.assertEqual(result, [["a", "b"]])
        kwargs = self.values.get.call_args.kwargs
        self.assertEqual(kwargs["spreadsheetId"], SPREADSHEET_ID)
        self.assertEqual(kwargs["range"], f"'{SHEET_NAME}'!A1:B1")

    def test_get_cell(self) -> None:
        self.values.get.return_value.execute.return_value = {"values": [["42"]]}

        self.assertEqual(self.sheets.get_cell("A1"), "42")

    def test_write_range(self) -> None:
        self.values.update.return_value.execute.return_value = {"updated": 2}

        result = self.sheets.write_range("A1:B2", [["a", "b"]])

        self.assertEqual(result, {"updated": 2})
        kwargs = self.values.update.call_args.kwargs
        self.assertEqual(kwargs["spreadsheetId"], SPREADSHEET_ID)
        self.assertEqual(kwargs["range"], f"'{SHEET_NAME}'!A1:B2")
        self.assertEqual(kwargs["body"], {"values": [["a", "b"]]})

    def test_append_rows(self) -> None:
        self.values.append.return_value.execute.return_value = {"appended": 1}

        self.sheets.append_rows([["a"], ["b"]])

        kwargs = self.values.append.call_args.kwargs
        self.assertEqual(kwargs["body"], {"values": [["a"], ["b"]]})
        self.assertEqual(kwargs["insertDataOption"], "INSERT_ROWS")

    def test_clear_range(self) -> None:
        self.values.clear.return_value.execute.return_value = {}

        self.sheets.clear_range("A1:B2")

        kwargs = self.values.clear.call_args.kwargs
        self.assertEqual(kwargs["range"], f"'{SHEET_NAME}'!A1:B2")

    def test_get_sheet_id_is_cached(self) -> None:
        self.spreadsheets.get.return_value.execute.return_value = {
            "sheets": [
                {"properties": {"title": SHEET_NAME, "sheetId": 7}},
            ]
        }

        self.assertEqual(self.sheets.get_sheet_id(), 7)
        self.assertEqual(self.sheets.get_sheet_id(), 7)
        self.assertEqual(self.spreadsheets.get.call_count, 1)

    def test_get_sheet_id_missing_sheet(self) -> None:
        self.spreadsheets.get.return_value.execute.return_value = {
            "sheets": [{"properties": {"title": "Другой", "sheetId": 7}}]
        }

        with self.assertRaises(ValueError):
            self.sheets.get_sheet_id()

    def test_create_sheet(self) -> None:
        self.spreadsheets.get.return_value.execute.return_value = {
            "sheets": []
        }
        self.spreadsheets.batchUpdate.return_value.execute.return_value = {
            "replies": [{"addSheet": {"properties": {"sheetId": 99}}}]
        }

        sheet_id = self.sheets.create_sheet("Отчёт", row_count=10, column_count=6)

        self.assertEqual(sheet_id, 99)
        self.assertEqual(self.sheets._sheet_ids["Отчёт"], 99)
        request = self.spreadsheets.batchUpdate.call_args.kwargs["body"][
            "requests"
        ][0]["addSheet"]["properties"]
        self.assertEqual(request["title"], "Отчёт")
        self.assertEqual(
            request["gridProperties"],
            {"rowCount": 10, "columnCount": 6},
        )

    def test_create_sheet_returns_existing(self) -> None:
        self.spreadsheets.get.return_value.execute.return_value = {
            "sheets": [{"properties": {"title": "Есть", "sheetId": 5}}]
        }

        self.assertEqual(self.sheets.create_sheet("Есть"), 5)
        self.spreadsheets.batchUpdate.assert_not_called()


if __name__ == "__main__":
    unittest.main()
