import unittest
from unittest.mock import MagicMock, patch

from google_integration.report_writer import (
    GoogleReportWriter,
    column_letter,
    export_report,
)


def sample_report() -> dict:
    return {
        "entity": "deals",
        "title": "Отчёт по сделкам",
        "generated_at": "2026-12-04T12:00:00+00:00",
        "columns": [
            "ID",
            "Сделка",
            "Клиент",
            "Сумма, ₽",
            "Статус",
            "Создана",
            "Закрыта",
        ],
        "rows": [
            [1, "Внедрение CRM", "Иван", 100000, "Успешная", "2026-01-01", "2026-02-01"],
            [2, "Сайт", "Анна", 50000, "В работе", "2026-03-01", "—"],
        ],
        "summary": {
            "Всего сделок": 2,
            "Общая сумма, ₽": 150000,
        },
    }


class ReportWriterTests(unittest.TestCase):
    def test_column_letter(self) -> None:
        self.assertEqual(column_letter(1), "A")
        self.assertEqual(column_letter(7), "G")
        self.assertEqual(column_letter(26), "Z")
        self.assertEqual(column_letter(27), "AA")

    def test_build_matrix_layout(self) -> None:
        writer = GoogleReportWriter(MagicMock())

        matrix, header_row, column_count = writer.build_matrix(sample_report())

        self.assertEqual(column_count, 7)
        self.assertEqual(matrix[0][0], "Отчёт по сделкам")
        self.assertIn("Записей: 2", matrix[1][0])
        self.assertEqual(matrix[3][0], "Сводка")
        self.assertEqual(matrix[4][0], "Всего сделок")
        self.assertEqual(matrix[4][1], 2)
        self.assertEqual(header_row, 8)
        self.assertEqual(matrix[7], sample_report()["columns"])
        self.assertEqual(matrix[8][1], "Внедрение CRM")

    def test_write_builds_formatting_requests(self) -> None:
        sheets = MagicMock()
        sheets.get_first_sheet_name.return_value = "Sheet1"
        sheets.get_sheet_id.return_value = 1
        writer = GoogleReportWriter(sheets)

        result = writer.write(sample_report())

        self.assertEqual(result["header_row"], 8)
        self.assertEqual(result["rows"], 2)
        sheets.write_range.assert_called_once()
        sheets.batch_update.assert_called_once()
        requests = sheets.batch_update.call_args.args[0]
        self.assertTrue(any("mergeCells" in request for request in requests))
        self.assertTrue(any("repeatCell" in request for request in requests))
        self.assertTrue(
            any("updateDimensionProperties" in request for request in requests)
        )

    @patch("google_integration.report_writer.GoogleSheetsCRUD")
    @patch("google_integration.report_writer.GoogleDriveUserCRUD")
    def test_export_report_returns_link(
        self, drive_class: MagicMock, sheets_class: MagicMock
    ) -> None:
        drive = drive_class.return_value
        drive.credentials = MagicMock()
        drive.create_spreadsheet.return_value = {
            "id": "sheet-1",
            "name": "Отчёт по сделкам",
            "webViewLink": "https://docs.google.com/spreadsheets/d/sheet-1/edit",
        }
        sheets = sheets_class.return_value
        sheets.get_first_sheet_name.return_value = "Sheet1"
        sheets.get_sheet_id.return_value = 1

        result = export_report(
            sample_report(),
            client_secrets_path="client_secret.json",
            token_path="token.json",
            folder_id="folder-1",
        )

        self.assertEqual(result["id"], "sheet-1")
        self.assertEqual(result["url"], drive.create_spreadsheet.return_value["webViewLink"])
        drive_class.assert_called_once()
        sheets_class.assert_called_once_with(
            spreadsheet_id="sheet-1",
            sheet_name="",
            credentials=drive.credentials,
        )
        sheets.batch_update.assert_called_once()


if __name__ == "__main__":
    unittest.main()
