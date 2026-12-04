from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
CONFIG_PATH = BASE_DIR / "config" / "google_settings.json"


@dataclass
class GoogleSettings:
    service_account_path: str = ""
    oauth_client_secrets: str = ""
    oauth_token_file: str = "token.json"
    folder_id: str = ""
    login_hint: str = ""

    @classmethod
    def from_environment(cls) -> "GoogleSettings":
        return cls(
            service_account_path=os.getenv(
                "GOOGLE_APPLICATION_CREDENTIALS", "service-account.json"
            ),
            oauth_client_secrets=os.getenv(
                "GOOGLE_OAUTH_CLIENT_SECRETS", "client_secret.json"
            ),
            oauth_token_file=os.getenv(
                "GOOGLE_OAUTH_TOKEN_FILE", "token.json"
            ),
            folder_id=os.getenv("GOOGLE_DRIVE_FOLDER_ID", ""),
            login_hint=os.getenv("GOOGLE_OAUTH_LOGIN_HINT", ""),
        )

    def as_dict(self) -> dict[str, str]:
        return asdict(self)


def load_settings() -> GoogleSettings:
    settings = GoogleSettings.from_environment()
    if not CONFIG_PATH.is_file():
        return settings
    try:
        stored = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return settings
    for field_name in settings.as_dict():
        value = stored.get(field_name)
        if isinstance(value, str) and value.strip():
            setattr(settings, field_name, value.strip())
    return settings


def save_settings(settings: GoogleSettings) -> Path:
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text(
        json.dumps(settings.as_dict(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    try:
        CONFIG_PATH.chmod(0o600)
    except OSError:
        pass
    return CONFIG_PATH
