from __future__ import annotations

import os
import random
import re
import threading
import tkinter as tk
import webbrowser
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from tkinter import messagebox, ttk
from typing import Any

from google_integration.google_sheets import DEFAULT_SHEET_NAME, GoogleSheetsCRUD

ALL = "Все"
FALLBACK_SUPPLIERS = [
    "Поставщик 2",
    "Поставщик 3",
    "Поставщик 4",
    "Поставщик 5",
    "Поставщик 6",
    "Поставщик 7",
    "Поставщик 8",
]
FALLBACK_CATEGORIES = [
    "Электроника",
    "Красота и здоровье",
    "Одежда и обувь",
    "Товары для дома",
]

TITLE_COLOR = "#1F3864"
ACCENT_COLOR = "#2F5597"
SOFT_BLUE = "#D9E2F3"
LIGHT_BLUE = "#EAF0FA"
SOFT_GRAY = "#F2F2F2"
BORDER_COLOR = "#B4C6E7"
TEXT_COLOR = "#1F2937"
MUTED_COLOR = "#6B7280"
STATUS_CRITICAL_BG = "#FCE4E4"
STATUS_CRITICAL_FG = "#9C0006"
STATUS_WARNING_BG = "#FFF2CC"
STATUS_WARNING_FG = "#7F6000"
STATUS_OK_BG = "#E2F0D9"
STATUS_OK_FG = "#375623"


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


@dataclass(frozen=True)
class ReportParams:
    title: str
    date_from: date
    date_to: date
    supplier: str
    category: str
    manager: str
    row_count: int


@dataclass(frozen=True)
class ReportRow:
    number: int
    date: date
    supplier: str
    category: str
    amount: float
    overdue_days: int
    status: str


class ReportGenerator:
    def __init__(
        self, sheets: GoogleSheetsCRUD, source_sheet: str = DEFAULT_SHEET_NAME
    ) -> None:
        self.sheets = sheets
        self.source_sheet = source_sheet

    def load_catalogs(self) -> tuple[list[str], list[str]]:
        try:
            rows = self.sheets.get_all_values(self.source_sheet)
        except Exception:
            return list(FALLBACK_SUPPLIERS), list(FALLBACK_CATEGORIES)
        if not rows:
            return list(FALLBACK_SUPPLIERS), list(FALLBACK_CATEGORIES)
        headers = [str(value).strip().lower() for value in rows[0]]
        supplier_index = self._find_column(headers, "поставщик", 0)
        category_index = self._find_column(headers, "категория", 3)
        suppliers = self._unique_values(rows, supplier_index)
        categories = self._unique_values(rows, category_index)
        return (
            suppliers or list(FALLBACK_SUPPLIERS),
            categories or list(FALLBACK_CATEGORIES),
        )

    @staticmethod
    def _find_column(headers: list[str], needle: str, default: int) -> int:
        for index, header in enumerate(headers):
            if needle in header:
                return index
        return default

    @staticmethod
    def _unique_values(rows: list[list[Any]], column: int) -> list[str]:
        values = {
            str(row[column]).strip()
            for row in rows[1:]
            if len(row) > column and str(row[column]).strip()
        }
        return sorted(values)

    def generate(self, params: ReportParams) -> list[ReportRow]:
        suppliers, categories = self.load_catalogs()
        span = (params.date_to - params.date_from).days
        if span < 0:
            raise ValueError("Дата начала не может быть позже даты окончания")
        generated: list[ReportRow] = []
        for _ in range(params.row_count):
            overdue_days = random.randint(0, 365)
            generated.append(
                ReportRow(
                    number=0,
                    date=params.date_from
                    + timedelta(days=random.randint(0, span)),
                    supplier=params.supplier
                    if params.supplier != ALL
                    else random.choice(suppliers),
                    category=params.category
                    if params.category != ALL
                    else random.choice(categories),
                    amount=round(random.uniform(5_000, 500_000), 2),
                    overdue_days=overdue_days,
                    status=self._status(overdue_days),
                )
            )
        generated.sort(key=lambda row: row.date)
        return [replace(row, number=index) for index, row in enumerate(generated, 1)]

    @staticmethod
    def _status(overdue_days: int) -> str:
        if overdue_days == 0:
            return "Оплачен"
        if overdue_days <= 60:
            return f"Просрочен ({overdue_days} дн.)"
        return f"Критический ({overdue_days} дн.)"


class ReportWriter:
    COLUMN_COUNT = 6

    def __init__(self, sheets: GoogleSheetsCRUD) -> None:
        self.sheets = sheets

    def write(
        self, params: ReportParams, rows: list[ReportRow]
    ) -> tuple[str, int]:
        sheet_title = self._sheet_title(params.title)
        sheet_id = self.sheets.create_sheet(
            sheet_title,
            row_count=max(50, len(rows) + 20),
            column_count=self.COLUMN_COUNT,
        )
        data_end = 8 + len(rows)
        total_row = data_end + 1
        self._write_values(params, rows, sheet_title, total_row)
        self._format(rows, sheet_id, data_end, total_row)
        return sheet_title, sheet_id

    @staticmethod
    def _sheet_title(title: str) -> str:
        cleaned = re.sub(r"[\[\]:*?/\\]", "-", title).strip()
        cleaned = re.sub(r"\s+", " ", cleaned) or "Отчёт"
        stamp = datetime.now().strftime("%Y-%m-%d %H-%M-%S")
        return f"{cleaned} {stamp}"[:100]

    def _write_values(
        self,
        params: ReportParams,
        rows: list[ReportRow],
        sheet_title: str,
        total_row: int,
    ) -> None:
        total = sum(row.amount for row in rows)
        average = total / len(rows) if rows else 0
        overdue = sum(1 for row in rows if row.status != "Оплачен")
        subtitle = (
            f"Период: {params.date_from:%d.%m.%Y} — {params.date_to:%d.%m.%Y}"
            f"    |    Поставщик: {params.supplier}"
            f"    |    Категория: {params.category}"
        )
        meta = (
            f"Сформирован: {datetime.now():%d.%m.%Y %H:%M:%S}"
            f"    |    Ответственный: {params.manager}"
            f"    |    Записей: {len(rows)}"
        )
        headers = ["№", "Дата", "Поставщик", "Категория", "Сумма, ₽", "Статус"]
        matrix = [[""] * self.COLUMN_COUNT for _ in range(total_row + 1)]
        matrix[0][0] = params.title
        matrix[1][0] = subtitle
        matrix[2][0] = meta
        matrix[4][0] = "Всего записей"
        matrix[4][2] = "Общая сумма"
        matrix[4][4] = "Средняя сумма"
        matrix[4][5] = "Просрочено"
        matrix[5][0] = len(rows)
        matrix[5][2] = total
        matrix[5][4] = average
        matrix[5][5] = overdue
        matrix[7] = headers
        for index, row in enumerate(rows):
            matrix[8 + index] = [
                row.number,
                row.date.isoformat(),
                row.supplier,
                row.category,
                row.amount,
                row.status,
            ]
        matrix[total_row - 1][0] = "ИТОГО"
        matrix[total_row - 1][4] = total
        matrix[total_row - 1][5] = f"{len(rows)} строк"
        matrix[total_row][0] = (
            "Отчёт сформирован автоматически. Данные являются симуляцией."
        )
        self.sheets.write_range(
            f"A1:F{total_row + 1}", matrix, sheet_name=sheet_title
        )

    def _format(
        self,
        rows: list[ReportRow],
        sheet_id: int,
        data_end: int,
        total_row: int,
    ) -> None:
        borders = solid_borders()
        requests: list[dict[str, Any]] = []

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

        add_merge(1, 1, 1, 6)
        add_format(
            1,
            1,
            1,
            6,
            make_style(
                background=TITLE_COLOR,
                foreground="#FFFFFF",
                bold=True,
                font_size=18,
                horizontal="CENTER",
                wrap="CLIP",
            ),
        )
        add_merge(2, 1, 2, 6)
        add_format(
            2,
            1,
            2,
            6,
            make_style(
                background=SOFT_BLUE,
                foreground=TITLE_COLOR,
                bold=True,
                font_size=11,
                horizontal="CENTER",
                wrap="CLIP",
            ),
        )
        add_merge(3, 1, 3, 6)
        add_format(
            3,
            1,
            3,
            6,
            make_style(
                background=SOFT_GRAY,
                foreground=MUTED_COLOR,
                italic=True,
                font_size=9,
                horizontal="CENTER",
                wrap="CLIP",
            ),
        )
        add_format(
            5,
            1,
            5,
            6,
            make_style(
                background=SOFT_BLUE,
                foreground=TITLE_COLOR,
                bold=True,
                font_size=10,
                horizontal="CENTER",
                wrap="CLIP",
                borders=borders,
            ),
        )
        add_merge(5, 1, 5, 2)
        add_merge(5, 3, 5, 4)
        add_format(
            6,
            1,
            6,
            6,
            make_style(
                background="#FFFFFF",
                foreground=ACCENT_COLOR,
                bold=True,
                font_size=14,
                horizontal="CENTER",
                wrap="CLIP",
                borders=borders,
            ),
        )
        add_merge(6, 1, 6, 2)
        add_merge(6, 3, 6, 4)
        add_format(6, 1, 6, 2, make_style(number_format="0"))
        add_format(6, 3, 6, 4, make_style(number_format='#,##0.00 ₽'))
        add_format(6, 5, 6, 5, make_style(number_format='#,##0.00 ₽'))
        add_format(6, 6, 6, 6, make_style(number_format="0"))
        add_format(
            8,
            1,
            8,
            6,
            make_style(
                background=TITLE_COLOR,
                foreground="#FFFFFF",
                bold=True,
                font_size=10,
                horizontal="CENTER",
                wrap="CLIP",
                borders=borders,
            ),
        )
        for index, row in enumerate(rows):
            row_number = 9 + index
            background = "#FFFFFF" if index % 2 == 0 else "#F7F9FC"
            add_format(
                row_number,
                1,
                row_number,
                6,
                make_style(
                    background=background,
                    foreground=TEXT_COLOR,
                    font_size=10,
                    vertical="MIDDLE",
                    horizontal="LEFT",
                    borders=borders,
                ),
            )
            status_background = STATUS_OK_BG
            status_foreground = STATUS_OK_FG
            if row.status.startswith("Критический"):
                status_background = STATUS_CRITICAL_BG
                status_foreground = STATUS_CRITICAL_FG
            elif row.status.startswith("Просрочен"):
                status_background = STATUS_WARNING_BG
                status_foreground = STATUS_WARNING_FG
            add_format(
                row_number,
                6,
                row_number,
                6,
                make_style(
                    background=status_background,
                    foreground=status_foreground,
                    bold=True,
                    font_size=10,
                    horizontal="CENTER",
                    borders=borders,
                ),
            )
        add_format(9, 1, data_end, 1, make_style(horizontal="CENTER"))
        add_format(
            9,
            2,
            data_end,
            2,
            make_style(horizontal="CENTER", number_format="dd.mm.yyyy"),
        )
        add_format(
            9,
            5,
            data_end,
            5,
            make_style(
                horizontal="RIGHT",
                number_format='#,##0.00 ₽',
            ),
        )
        add_format(
            total_row,
            1,
            total_row,
            6,
            make_style(
                background=SOFT_BLUE,
                foreground=TITLE_COLOR,
                bold=True,
                font_size=11,
                horizontal="CENTER",
                borders=borders,
            ),
        )
        add_merge(total_row, 1, total_row, 4)
        add_format(
            total_row,
            5,
            total_row,
            5,
            make_style(number_format='#,##0.00 ₽'),
        )
        add_format(
            total_row + 1,
            1,
            total_row + 1,
            6,
            make_style(
                foreground=MUTED_COLOR,
                italic=True,
                font_size=9,
                horizontal="CENTER",
                wrap="CLIP",
            ),
        )
        add_merge(total_row + 1, 1, total_row + 1, 6)
        requests.extend(
            GoogleSheetsCRUD.column_widths_requests(
                sheet_id, {1: 55, 2: 110, 3: 175, 4: 190, 5: 135, 6: 165}
            )
        )
        heights = {
            1: 46,
            2: 30,
            3: 24,
            4: 10,
            5: 28,
            6: 32,
            7: 10,
            8: 32,
            total_row: 30,
            total_row + 1: 24,
        }
        heights.update({9 + index: 26 for index in range(len(rows))})
        requests.extend(
            GoogleSheetsCRUD.row_heights_requests(sheet_id, heights)
        )
        requests.append(GoogleSheetsCRUD.freeze_rows_request(sheet_id, 8))
        requests.append(
            GoogleSheetsCRUD.tab_color_request(sheet_id, rgb(ACCENT_COLOR))
        )
        self.sheets.batch_update(requests)


class ReportApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("Генератор отчётов Google Sheets")
        self.geometry("660x590")
        self.minsize(620, 560)
        self.configure(bg="#F7F9FC")
        try:
            self.sheets = GoogleSheetsCRUD()
        except Exception as error:
            messagebox.showerror("Ошибка подключения", str(error))
            raise SystemExit(1) from error
        self.generator = ReportGenerator(self.sheets)
        self.writer = ReportWriter(self.sheets)
        self._busy = False
        self._status_var = tk.StringVar(value="Загрузка справочников...")
        self._title_var = tk.StringVar(value="Отчёт по задолженности")
        self._date_from_var = tk.StringVar(value=date.today().replace(day=1).isoformat())
        self._date_to_var = tk.StringVar(value=date.today().isoformat())
        self._supplier_var = tk.StringVar(value=ALL)
        self._category_var = tk.StringVar(value=ALL)
        self._manager_var = tk.StringVar(
            value=os.getenv("REPORT_DEFAULT_MANAGER", "Администратор")
        )
        self._count_var = tk.StringVar(value="12")
        self._build_ui()
        threading.Thread(target=self._load_catalogs, daemon=True).start()

    def _build_ui(self) -> None:
        style = ttk.Style(self)
        style.configure("TFrame", background="#F7F9FC")
        style.configure("TLabel", background="#F7F9FC", foreground=TEXT_COLOR)
        style.configure("Header.TLabel", font=("Arial", 16, "bold"), foreground=TITLE_COLOR)
        style.configure("Hint.TLabel", foreground=MUTED_COLOR, font=("Arial", 9))
        style.configure("Accent.TButton", font=("Arial", 10, "bold"), padding=10)

        container = ttk.Frame(self, padding=20)
        container.pack(fill="both", expand=True)

        ttk.Label(
            container,
            text="Генератор красивых отчётов",
            style="Header.TLabel",
        ).grid(row=0, column=0, columnspan=4, sticky="w")
        ttk.Label(
            container,
            text="Заполните параметры — отчёт появится новым листом в Google Таблице.",
            style="Hint.TLabel",
        ).grid(row=1, column=0, columnspan=4, sticky="w", pady=(4, 16))

        form = ttk.LabelFrame(container, text="Параметры отчёта", padding=16)
        form.grid(row=2, column=0, columnspan=4, sticky="nsew")
        form.columnconfigure(1, weight=1)
        form.columnconfigure(3, weight=1)

        ttk.Label(form, text="Название отчёта").grid(
            row=0, column=0, sticky="w", pady=6
        )
        ttk.Entry(form, textvariable=self._title_var).grid(
            row=0, column=1, columnspan=3, sticky="ew", pady=6
        )

        ttk.Label(form, text="Период с").grid(row=1, column=0, sticky="w", pady=6)
        ttk.Entry(form, textvariable=self._date_from_var).grid(
            row=1, column=1, sticky="ew", pady=6, padx=(0, 12)
        )
        ttk.Label(form, text="по").grid(row=1, column=2, sticky="w", pady=6)
        ttk.Entry(form, textvariable=self._date_to_var).grid(
            row=1, column=3, sticky="ew", pady=6
        )
        ttk.Label(
            form,
            text="Формат дат: ГГГГ-ММ-ДД",
            style="Hint.TLabel",
        ).grid(row=2, column=1, columnspan=3, sticky="w", pady=(0, 8))

        ttk.Label(form, text="Поставщик").grid(
            row=3, column=0, sticky="w", pady=6
        )
        self._supplier_box = ttk.Combobox(
            form,
            textvariable=self._supplier_var,
            values=[ALL],
            state="readonly",
        )
        self._supplier_box.grid(
            row=3, column=1, sticky="ew", pady=6, padx=(0, 12)
        )
        ttk.Label(form, text="Категория").grid(
            row=3, column=2, sticky="w", pady=6
        )
        self._category_box = ttk.Combobox(
            form,
            textvariable=self._category_var,
            values=[ALL],
            state="readonly",
        )
        self._category_box.grid(row=3, column=3, sticky="ew", pady=6)

        ttk.Label(form, text="Ответственный").grid(
            row=4, column=0, sticky="w", pady=6
        )
        ttk.Entry(form, textvariable=self._manager_var).grid(
            row=4, column=1, sticky="ew", pady=6, padx=(0, 12)
        )
        ttk.Label(form, text="Строк в отчёте").grid(
            row=4, column=2, sticky="w", pady=6
        )
        ttk.Spinbox(
            form,
            from_=1,
            to=50,
            textvariable=self._count_var,
            width=8,
        ).grid(row=4, column=3, sticky="w", pady=6)

        actions = ttk.Frame(container)
        actions.grid(row=3, column=0, columnspan=4, sticky="ew", pady=(18, 0))
        actions.columnconfigure(0, weight=1)
        self._button = ttk.Button(
            actions,
            text="Сформировать отчёт",
            style="Accent.TButton",
            command=self._submit,
        )
        self._button.grid(row=0, column=0, sticky="ew")
        ttk.Label(
            container,
            textvariable=self._status_var,
            style="Hint.TLabel",
        ).grid(row=4, column=0, columnspan=4, sticky="w", pady=(12, 0))

    def _load_catalogs(self) -> None:
        try:
            suppliers, categories = self.generator.load_catalogs()
        except Exception as error:
            self.after(
                0,
                lambda err=error: self._set_catalogs([], [], err),
            )
        else:
            self.after(0, lambda: self._set_catalogs(suppliers, categories, None))

    def _set_catalogs(
        self,
        suppliers: list[str],
        categories: list[str],
        error: Exception | None,
    ) -> None:
        if error is not None:
            self._status_var.set("Не удалось загрузить справочники, используются значения по умолчанию")
            return
        self._supplier_box.configure(values=[ALL, *suppliers])
        self._category_box.configure(values=[ALL, *categories])
        self._supplier_var.set(ALL)
        self._category_var.set(ALL)
        self._status_var.set("Готово к формированию отчёта")

    def _collect_params(self) -> ReportParams:
        title = self._title_var.get().strip()
        if not title:
            raise ValueError("Введите название отчёта")
        try:
            date_from = date.fromisoformat(self._date_from_var.get().strip())
            date_to = date.fromisoformat(self._date_to_var.get().strip())
        except ValueError as error:
            raise ValueError("Дата должна быть в формате ГГГГ-ММ-ДД") from error
        if date_from > date_to:
            raise ValueError("Дата начала не может быть позже даты окончания")
        try:
            row_count = int(self._count_var.get())
        except ValueError as error:
            raise ValueError("Количество строк должно быть целым числом") from error
        if not 1 <= row_count <= 50:
            raise ValueError("Количество строк должно быть от 1 до 50")
        manager = self._manager_var.get().strip() or "Не указан"
        return ReportParams(
            title=title,
            date_from=date_from,
            date_to=date_to,
            supplier=self._supplier_var.get() or ALL,
            category=self._category_var.get() or ALL,
            manager=manager,
            row_count=row_count,
        )

    def _submit(self) -> None:
        if self._busy:
            return
        try:
            params = self._collect_params()
        except ValueError as error:
            messagebox.showerror("Проверьте поля", str(error))
            return
        self._busy = True
        self._button.configure(state=tk.DISABLED)
        self._status_var.set("Формируем отчёт и записываем его в Google Таблицу...")
        threading.Thread(
            target=self._generate_worker, args=(params,), daemon=True
        ).start()

    def _generate_worker(self, params: ReportParams) -> None:
        try:
            rows = self.generator.generate(params)
            sheet_title, sheet_id = self.writer.write(params, rows)
        except Exception as error:
            self.after(0, lambda err=error: self._on_error(err))
            return
        url = (
            f"https://docs.google.com/spreadsheets/d/"
            f"{self.sheets.spreadsheet_id}/edit#gid={sheet_id}"
        )
        self.after(0, lambda: self._on_success(sheet_title, url))

    def _on_success(self, sheet_title: str, url: str) -> None:
        self._busy = False
        self._button.configure(state=tk.NORMAL)
        self._status_var.set(f"Отчёт создан: {sheet_title}")
        if messagebox.askyesno(
            "Отчёт готов",
            f"Создан новый лист:\n{sheet_title}\n\nОткрыть его в браузере?",
        ):
            webbrowser.open(url)

    def _on_error(self, error: Exception) -> None:
        self._busy = False
        self._button.configure(state=tk.NORMAL)
        self._status_var.set("Ошибка при формировании отчёта")
        messagebox.showerror("Не удалось создать отчёт", str(error))


def main() -> None:
    app = ReportApp()
    app.mainloop()


if __name__ == "__main__":
    main()
