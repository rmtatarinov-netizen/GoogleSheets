import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from google_integration.google_drive import GoogleDriveCRUD

FOLDER_ID = "folder-123"
DOC_MIME = "application/vnd.google-apps.document"
SHEET_MIME = "application/vnd.google-apps.spreadsheet"
FOLDER_MIME = "application/vnd.google-apps.folder"


class GoogleDriveCRUDTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.credentials_path = Path(self.temp_dir.name) / "service-account.json"
        self.credentials_path.write_text("{}", encoding="utf-8")

        self.build_patch = patch("google_integration.google_drive.build")
        self.build_mock = self.build_patch.start()
        self.addCleanup(self.build_patch.stop)

        self.credentials_patch = patch(
            "google_integration.google_drive.service_account.Credentials.from_service_account_file",
            return_value=MagicMock(),
        )
        self.credentials_patch.start()
        self.addCleanup(self.credentials_patch.stop)

        self.service = MagicMock()
        self.files = self.service.files.return_value
        self.build_mock.return_value = self.service
        self.drive = GoogleDriveCRUD(
            folder_id=FOLDER_ID, credentials_path=self.credentials_path
        )

    def test_requires_folder_id(self) -> None:
        with self.assertRaises(ValueError):
            GoogleDriveCRUD(
                folder_id="", credentials_path=self.credentials_path
            )

    def test_missing_credentials_file(self) -> None:
        with self.assertRaises(FileNotFoundError):
            GoogleDriveCRUD(
                folder_id=FOLDER_ID,
                credentials_path=Path(self.temp_dir.name) / "missing.json",
            )

    def test_list_files_pagination_and_query(self) -> None:
        self.files.list.return_value.execute.side_effect = [
            {"files": [{"id": "1"}], "nextPageToken": "next"},
            {"files": [{"id": "2"}]},
        ]

        result = self.drive.list_files(name_contains="O'Brien")

        self.assertEqual([file["id"] for file in result], ["1", "2"])
        self.assertEqual(self.files.list.call_count, 2)
        first_query = self.files.list.call_args_list[0].kwargs["q"]
        self.assertIn(f"'{FOLDER_ID}' in parents", first_query)
        self.assertIn("trashed = false", first_query)
        self.assertIn("name contains 'O\\'Brien'", first_query)
        self.assertEqual(
            self.files.list.call_args_list[1].kwargs["pageToken"], "next"
        )

    def test_create_file_uses_folder_and_mime_type(self) -> None:
        self.files.create.return_value.execute.return_value = {"id": "new"}

        result = self.drive.create_file("Мой документ")

        self.assertEqual(result, {"id": "new"})
        kwargs = self.files.create.call_args.kwargs
        self.assertEqual(
            kwargs["body"],
            {
                "name": "Мой документ",
                "mimeType": DOC_MIME,
                "parents": [FOLDER_ID],
            },
        )
        self.assertTrue(kwargs["supportsAllDrives"])

    def test_create_folder(self) -> None:
        self.files.create.return_value.execute.return_value = {"id": "dir"}

        self.drive.create_folder("Новая папка")

        body = self.files.create.call_args.kwargs["body"]
        self.assertEqual(body["mimeType"], FOLDER_MIME)
        self.assertEqual(body["parents"], [FOLDER_ID])

    def test_create_file_with_custom_parent_and_mime(self) -> None:
        self.files.create.return_value.execute.return_value = {"id": "x"}

        self.drive.create_file("Таблица", kind=SHEET_MIME, parent_id="other")

        body = self.files.create.call_args.kwargs["body"]
        self.assertEqual(body["mimeType"], SHEET_MIME)
        self.assertEqual(body["parents"], ["other"])

    def test_get_file(self) -> None:
        self.files.get.return_value.execute.return_value = {"id": "1"}

        result = self.drive.get_file("1")

        self.assertEqual(result, {"id": "1"})
        self.assertEqual(self.files.get.call_args.kwargs["fileId"], "1")
        self.assertTrue(self.files.get.call_args.kwargs["supportsAllDrives"])

    def test_trash_file(self) -> None:
        self.files.update.return_value.execute.return_value = {"trashed": True}

        self.drive.trash_file("1")

        kwargs = self.files.update.call_args.kwargs
        self.assertEqual(kwargs["fileId"], "1")
        self.assertEqual(kwargs["body"], {"trashed": True})
        self.assertTrue(kwargs["supportsAllDrives"])


if __name__ == "__main__":
    unittest.main()
