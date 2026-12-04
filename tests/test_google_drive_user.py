import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from google.auth.exceptions import RefreshError
from oauthlib.oauth2.rfc6749.errors import AccessDeniedError

from google_integration.google_drive_user import (
    GoogleDriveUserCRUD,
    OAuthAccessDeniedError,
    discover_client_secrets,
    normalize_folder_id,
)

FOLDER_ID = "folder-123"
DOC_MIME = "application/vnd.google-apps.document"
SHEET_MIME = "application/vnd.google-apps.spreadsheet"


class GoogleDriveUserCRUDTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.client_secrets_path = Path(self.temp_dir.name) / "client_secret.json"
        self.client_secrets_path.write_text("{}", encoding="utf-8")
        self.token_path = Path(self.temp_dir.name) / "token.json"

        self.build_patch = patch("google_integration.google_drive_user.build")
        self.build_mock = self.build_patch.start()
        self.addCleanup(self.build_patch.stop)
        self.service = MagicMock()
        self.files = self.service.files.return_value
        self.build_mock.return_value = self.service

        self.flow_patch = patch(
            "google_integration.google_drive_user.InstalledAppFlow.from_client_secrets_file"
        )
        self.flow_factory = self.flow_patch.start()
        self.addCleanup(self.flow_patch.stop)
        self.flow = MagicMock()
        self.flow_factory.return_value = self.flow

        self.credentials_patch = patch(
            "google_integration.google_drive_user.Credentials.from_authorized_user_file"
        )
        self.from_token = self.credentials_patch.start()
        self.addCleanup(self.credentials_patch.stop)

    def _make_drive(self) -> GoogleDriveUserCRUD:
        return GoogleDriveUserCRUD(
            client_secrets_path=self.client_secrets_path,
            token_path=self.token_path,
            folder_id=FOLDER_ID,
        )

    def _valid_credentials(self) -> MagicMock:
        credentials = MagicMock()
        credentials.valid = True
        credentials.expired = False
        credentials.refresh_token = "refresh"
        credentials.to_json.return_value = "{}"
        return credentials

    def _use_saved_credentials(self, credentials: MagicMock) -> None:
        self.token_path.write_text("{}", encoding="utf-8")
        self.from_token.return_value = credentials

    def test_requires_folder_id(self) -> None:
        with self.assertRaises(ValueError):
            GoogleDriveUserCRUD(
                client_secrets_path=self.client_secrets_path,
                token_path=self.token_path,
                folder_id="",
            )

    def test_missing_client_secrets(self) -> None:
        with self.assertRaises(FileNotFoundError):
            GoogleDriveUserCRUD(
                client_secrets_path=Path(self.temp_dir.name) / "missing.json",
                token_path=self.token_path,
                folder_id=FOLDER_ID,
            )

    def test_discovers_client_secret_file(self) -> None:
        oauth_dir = Path(self.temp_dir.name) / "oauth"
        oauth_dir.mkdir()
        secrets = oauth_dir / "client_secret_123.json"
        secrets.write_text("{}", encoding="utf-8")

        with patch.dict("os.environ", {"GOOGLE_OAUTH_CLIENT_SECRETS": ""}):
            with patch("google_integration.google_drive_user.PROJECT_DIR", oauth_dir):
                discovered = discover_client_secrets()

        self.assertEqual(discovered, secrets)

    def test_explicit_client_secret_env_wins(self) -> None:
        with patch.dict(
            "os.environ",
            {"GOOGLE_OAUTH_CLIENT_SECRETS": str(self.client_secrets_path)},
        ):
            discovered = discover_client_secrets()

        self.assertEqual(discovered, self.client_secrets_path)

    def test_normalize_folder_id(self) -> None:
        self.assertEqual(
            normalize_folder_id(
                "https://drive.google.com/drive/folders/folder-123?hl=ru"
            ),
            "folder-123",
        )
        self.assertEqual(normalize_folder_id("folder-123?hl=ru"), "folder-123")
        self.assertEqual(normalize_folder_id("  folder-123  "), "folder-123")

    def test_folder_id_is_normalized(self) -> None:
        self._use_saved_credentials(self._valid_credentials())

        drive = GoogleDriveUserCRUD(
            client_secrets_path=self.client_secrets_path,
            token_path=self.token_path,
            folder_id=f"{FOLDER_ID}?hl=ru",
        )

        self.assertEqual(drive.folder_id, FOLDER_ID)

    def test_uses_saved_valid_token(self) -> None:
        credentials = self._valid_credentials()
        self._use_saved_credentials(credentials)

        self._make_drive()

        self.from_token.assert_called_once()
        self.flow_factory.assert_not_called()
        self.assertEqual(self.token_path.read_text(encoding="utf-8"), "{}")

    def test_refreshes_expired_token(self) -> None:
        credentials = self._valid_credentials()
        credentials.expired = True
        self._use_saved_credentials(credentials)

        self._make_drive()

        credentials.refresh.assert_called_once()
        self.flow_factory.assert_not_called()

    def test_falls_back_to_oauth_flow_on_refresh_error(self) -> None:
        credentials = self._valid_credentials()
        credentials.expired = True
        credentials.refresh.side_effect = RefreshError("expired")
        self._use_saved_credentials(credentials)

        flow_credentials = self._valid_credentials()
        self.flow.run_local_server.return_value = flow_credentials

        self._make_drive()

        self.flow_factory.assert_called_once()
        self.assertEqual(
            self.flow_factory.call_args.args[0], str(self.client_secrets_path)
        )
        self.assertTrue(self.token_path.is_file())

    def test_starts_oauth_flow_without_token(self) -> None:
        flow_credentials = self._valid_credentials()
        self.flow.run_local_server.return_value = flow_credentials

        self._make_drive()

        self.from_token.assert_not_called()
        self.flow_factory.assert_called_once()
        self.assertTrue(self.flow.run_local_server.called)
        self.assertTrue(self.token_path.is_file())

    def test_access_denied_has_helpful_error(self) -> None:
        self.flow.run_local_server.side_effect = AccessDeniedError("denied")

        with self.assertRaises(OAuthAccessDeniedError) as context:
            self._make_drive()

        self.assertIn("Personal mode", str(context.exception))

    def test_login_hint_is_passed_to_oauth_flow(self) -> None:
        self.flow.run_local_server.return_value = self._valid_credentials()

        GoogleDriveUserCRUD(
            client_secrets_path=self.client_secrets_path,
            token_path=self.token_path,
            folder_id=FOLDER_ID,
            login_hint="user@example.com",
        )

        self.assertEqual(
            self.flow.run_local_server.call_args.kwargs["login_hint"],
            "user@example.com",
        )

    def test_create_document(self) -> None:
        self._use_saved_credentials(self._valid_credentials())
        self.files.create.return_value.execute.return_value = {"id": "doc"}
        drive = self._make_drive()

        result = drive.create_document("Документ")

        self.assertEqual(result, {"id": "doc"})
        body = self.files.create.call_args.kwargs["body"]
        self.assertEqual(body["mimeType"], DOC_MIME)
        self.assertEqual(body["parents"], [FOLDER_ID])
        self.assertIn("owners", self.files.create.call_args.kwargs["fields"])

    def test_create_spreadsheet(self) -> None:
        self._use_saved_credentials(self._valid_credentials())
        self.files.create.return_value.execute.return_value = {"id": "sheet"}
        drive = self._make_drive()

        drive.create_spreadsheet("Таблица", folder_id="other")

        body = self.files.create.call_args.kwargs["body"]
        self.assertEqual(body["mimeType"], SHEET_MIME)
        self.assertEqual(body["parents"], ["other"])

    def test_list_files_query(self) -> None:
        self._use_saved_credentials(self._valid_credentials())
        self.files.list.return_value.execute.return_value = {"files": [{"id": "1"}]}
        drive = self._make_drive()

        result = drive.list_files()

        self.assertEqual(result, [{"id": "1"}])
        query = self.files.list.call_args.kwargs["q"]
        self.assertIn(f"'{FOLDER_ID}' in parents", query)
        self.assertIn("trashed = false", query)


if __name__ == "__main__":
    unittest.main()
