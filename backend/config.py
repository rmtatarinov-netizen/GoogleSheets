from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DATABASE_PATH = Path(
    os.getenv("DATABASE_PATH", str(DATA_DIR / "crm.db"))
).expanduser()
REPORT_DEFAULT_MANAGER = os.getenv("REPORT_DEFAULT_MANAGER", "Администратор")
