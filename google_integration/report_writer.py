from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any, Mapping

from .google_drive_user import GoogleDriveUserCRUD
from .google_sheets import GoogleSheetsCRUD

TITLE_COLOR = "#1F3864"
ACCENT_COLOR = "#2F5597"
SOFT_BLUE = "#D9E2F3"
SOFT_GRAY = "#F2F2F2"
BORDER_COLOR = "#B4C6E7"
TEXT_COLOR = "#1F2937"
MUTED_COLOR = "#6B7280"
ROW_ALT_COLOR = "#F7F9FC"


def rgb(hex_color: str) -> dict[str, float]:
    value = hex_color.lstrip("#")
    return {
        "red": int(value[0:2], 16) / 255,
        "green": int(value[2:4], 16) / 255,
        "blue": int(value[4:6], 16) / 255,
    }


def solid_borders(
    color: str = BORDER_COLOR, width: int = 1
) -> dict[str, dict[str, Any]]:
    edge = {"style": "SOLID", "width": width, "color": rgb(color)}
    return {side: dict(edge) for side in ("top", "bottom", "left", "right")}


def make_style(
    background: str | None = None,
    foreground: str | None = None,
    bold: bool = False,
    italic: bool = False,
    font_size: int | None = None,
    horizontal: str | None = None,
    vertical: str | None = "MIDDLE",
    wrap: str | None = None,
    number_format: str | None = None,
    number_type: str = "NUMBER",
    borders: dict[str, Any] | None = None,
) -> dict[str, Any]:
    cell_format: dict[str, Any] = {}
    text_format: dict[str, Any] = {}
    if font_size is not None:
        text_format["fontSize"] = font_size
    if bold:
        text_format["bold"] = True
    if italic:
        text_format["italic"] = True
    if foreground:
        text_format["foregroundColor"] = rgb(foreground)
    if text_format:
        text_format["fontFamily"] = "Arial"
        cell_format["textFormat"] = text_format
    if background:
        cell_format["backgroundColor"] = rgb(background)
    if horizontal:
        cell_format["horizontalAlignment"] = horizontal
    if vertical:
        cell_format["verticalAlignment"] = vertical
    if wrap:
        cell_format["wrapStrategy"] = wrap
    if number_format:
        cell_format["numberFormat"] = {
            "type": number_type,
            "pattern": number_format,
        }
    if borders:
        cell_format["borders"] = borders
    return cell_format


def column_letter(index: int) -> str:
    letters = ""
    while index > 0:
        index, remainder = divmod(index - 1, 26)
        letters = chr(65 + remainder) + letters
    return letters


class GoogleReportWriter:
    def __init__(self, sheets: GoogleSheetsCRUD) -> None:
        self.sheets = sheets

    def build_matrix(
        self, report: Mapping[str, Any]
    ) -> tuple[list[list[Any]], int, int]:
        columns = list(report.get("columns") or [])
        if not columns:
            raise ValueError("В отчёте нет колонок")
        column_count = len(columns)
        summary_items = list((report.get("summary") or {}).items())
        rows = list(report.get("rows") or [])
        generated_at = report.get("generated_at") or datetime.now().isoformat()

        matrix: list[list[Any]] = []
        matrix.append([report.get("title", "Отчёт")] + [""] * (column_count - 1))
        matrix.append(
            [
                f"Сформирован: {generated_at}    |    Записей: {len(rows)}"
            ]
            + [""] * (column_count - 1)
        )
        matrix.append([""] * column_count)
        matrix.append(["Сводка"] + [""] * (column_count - 1))
        for label, value in summary_items:
            matrix.append(
                [label, value] + [""] * max(0, column_count - 2)
            )
        matrix.append([""] * column_count)
        header_row = len(matrix) + 1
        matrix.append(columns)
        for row in rows:
            matrix.append(list(row) + [""] * (column_count - len(row)))
        return matrix, header_row, column_count

    def write(self, report: Mapping[str, Any]) -> dict[str, Any]:
        sheet_name = self.sheets.get_first_sheet_name()
        sheet_id = self.sheets.get_sheet_id(sheet_name)
        matrix, header_row, column_count = self.build_matrix(report)
        last_column = column_letter(column_count)
        last_row = len(matrix)
        self.sheets.write_range(
            f"A1:{last_column}{last_row}",
            matrix,
            sheet_name=sheet_name,
        )

        requests: list[dict[str, Any]] = []
        borders = solid_borders()

        def add_format(
            start_row: int,
            start_column: int,
            end_row: int,
            end_column: int,
            cell_format: dict[str, Any],
        ) -> None:
            requests.append(
                GoogleSheetsCRUD.repeat_cell_request(
                    sheet_id,
                    start_row,
                    start_column,
                    end_row,
                    end_column,
                    cell_format,
                )
            )

        def add_merge(
            start_row: int,
            start_column: int,
            end_row: int,
            end_column: int,
        ) -> None:
            requests.append(
                GoogleSheetsCRUD.merge_cells_request(
                    sheet_id,
                    start_row,
                    start_column,
                    end_row,
                    end_column,
                )
            )

        add_merge(1, 1, 1, column_count)
        add_format(
            1,
            1,
            1,
            column_count,
            make_style(
                background=TITLE_COLOR,
                foreground="#FFFFFF",
                bold=True,
                font_size=16,
                horizontal="CENTER",
                wrap="CLIP",
            ),
        )
        add_merge(2, 1, 2, column_count)
        add_format(
            2,
            1,
            2,
            column_count,
            make_style(
                background=SOFT_BLUE,
                foreground=TITLE_COLOR,
                bold=True,
                font_size=10,
                horizontal="CENTER",
                wrap="CLIP",
            ),
        )

        summary_start = 5
        summary_items = list((report.get("summary") or {}).items())
        summary_end = summary_start + len(summary_items) - 1
        if summary_items:
            add_merge(4, 1, 4, column_count)
            add_format(
                4,
                1,
                4,
                column_count,
                make_style(
                    background=SOFT_GRAY,
                    foreground=TITLE_COLOR,
                    bold=True,
                    font_size=17,
                    horizontal="LEFT",
                    borders=borders,
                ),
            )
            for offset, _ in enumerate(summary_items):
                row = summary_start + offset
                add_format(
                    row,
                    1,
                    row,
                    1,
                    make_style(
                        background=SOFT_GRAY,
                        foreground=TITLE_COLOR,
                        bold=True,
                        font_size=10,
                        horizontal="LEFT",
                        borders=borders,
                    ),
                )
                value_end = min(column_count, 4)
                if value_end > 2:
                    add_merge(row, 2, row, value_end)
                add_format(
                    row,
                    2,
                    row,
                    value_end,
                    make_style(
                        background="#FFFFFF",
                        foreground=ACCENT_COLOR,
                        bold=True,
                        font_size=10,
                        horizontal="LEFT",
                        borders=borders,
                    ),
                )

        add_format(
            header_row,
            1,
            header_row,
            column_count,
            make_style(
                background=TITLE_COLOR,
                foreground="#FFFFFF",
                bold=True,
                font_size=10,
                horizontal="CENTER",
                vertical="MIDDLE",
                wrap="CLIP",
                borders=borders,
            ),
        )

        amount_index = next(
            (
                index
                for index, name in enumerate(report.get("columns") or [])
                if "сумма" in str(name).lower()
            ),
            None,
        )
        status_index = next(
            (
                index
                for index, name in enumerate(report.get("columns") or [])
                if "статус" in str(name).lower()
            ),
            None,
        )
        date_indexes = {
            index
            for index, name in enumerate(report.get("columns") or [])
            if any(
                token in str(name).lower()
                for token in ("создан", "закрыт", "срок")
            )
        }
        for offset, row in enumerate(report.get("rows") or []):
            sheet_row = header_row + 1 + offset
            background = ROW_ALT_COLOR if offset % 2 else "#FFFFFF"
            add_format(
                sheet_row,
                1,
                sheet_row,
                column_count,
                make_style(
                    background=background,
                    foreground=TEXT_COLOR,
                    font_size=10,
                    horizontal="LEFT",
                    borders=borders,
                ),
            )
            add_format(
                sheet_row, 1, sheet_row, 1, make_style(horizontal="CENTER")
            )
            for index in date_indexes:
                add_format(
                    sheet_row,
                    index + 1,
                    sheet_row,
                    index + 1,
                    make_style(horizontal="CENTER"),
                )
            if amount_index is not None:
                add_format(
                    sheet_row,
                    amount_index + 1,
                    sheet_row,
                    amount_index + 1,
                    make_style(
                        horizontal="RIGHT",
                        number_format='#,##0.00 ₽',
                    ),
                )
            if status_index is not None:
                add_format(
                    sheet_row,
                    status_index + 1,
                    sheet_row,
                    status_index + 1,
                    make_style(
                        bold=True,
                        horizontal="CENTER",
                    ),
                )

        widths = {
            index + 1: self._column_width(str(name))
            for index, name in enumerate(report.get("columns") or [])
        }
        requests.extend(
            GoogleSheetsCRUD.column_widths_requests(sheet_id, widths)
        )
        requests.append(
            GoogleSheetsCRUD.freeze_rows_request(sheet_id, header_row)
        )

        self.sheets.batch_update(requests)
        return {
            "sheet_name": sheet_name,
            "header_row": header_row,
            "summary_rows": (summary_start, summary_end),
            "rows": len(report.get("rows") or []),
        }

    @staticmethod
    def _column_width(name: str) -> int:
        lowered = name.lower()
        if lowered == "id":
            return 70
        if "сумма" in lowered:
            return 130
        if "статус" in lowered:
            return 130
        if any(token in lowered for token in ("создан", "закрыт", "срок")):
            return 110
        if "email" in lowered:
            return 220
        if "телефон" in lowered:
            return 150
        return 200


def export_report(
    report: Mapping[str, Any],
    client_secrets_path: str | Path,
    token_path: str | Path,
    folder_id: str,
    login_hint: str = "",
) -> dict[str, str]:
    drive = GoogleDriveUserCRUD(
        client_secrets_path=client_secrets_path,
        token_path=token_path,
        folder_id=folder_id,
        login_hint=login_hint,
    )
    stamp = datetime.now().strftime("%Y-%m-%d %H-%M-%S")
    file_name = f"{report.get('title', 'Отчёт')} {stamp}"
    spreadsheet = drive.create_spreadsheet(file_name)
    spreadsheet_id = spreadsheet.get("id")
    if not spreadsheet_id:
        raise RuntimeError("Google Drive не вернул ID созданной таблицы")
    sheets = GoogleSheetsCRUD(
        spreadsheet_id=spreadsheet_id,
        sheet_name="",
        credentials=drive.credentials,
    )
    GoogleReportWriter(sheets).write(report)
    url = spreadsheet.get("webViewLink") or (
        f"https://docs.google.com/spreadsheets/d/{spreadsheet_id}/edit"
    )
    return {
        "id": spreadsheet_id,
        "name": spreadsheet.get("name", file_name),
        "url": url,
    }
