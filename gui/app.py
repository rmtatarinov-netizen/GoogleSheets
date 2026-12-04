from __future__ import annotations

import threading
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import Any, Callable

from google_integration.report_writer import export_report

from .api_client import ApiError, CrmApiClient
from .settings import GoogleSettings, load_settings, save_settings

BASE_DIR = Path(__file__).resolve().parent.parent

CLIENT_STATUS_LABELS = {"active": "Активен", "archived": "В архиве"}
DEAL_STATUS_LABELS = {
    "new": "Новая",
    "in_progress": "В работе",
    "won": "Успешная",
    "lost": "Проигранная",
}


def resolve_path(value: str) -> Path:
    path = Path(value).expanduser()
    if not path.is_absolute():
        path = BASE_DIR / path
    return path


class FormDialog(tk.Toplevel):
    def __init__(
        self,
        master: tk.Misc,
        title: str,
        fields: list[dict[str, Any]],
        initial: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(master)
        self.title(title)
        self.resizable(False, False)
        self.transient(master)
        self.result: dict[str, Any] | None = None
        self._fields = fields
        self._variables: dict[str, tk.Variable] = {}
        self._value_by_label: dict[str, dict[str, Any]] = {}
        initial = initial or {}

        body = ttk.Frame(self, padding=16)
        body.pack(fill="both", expand=True)

        for row, field in enumerate(fields):
            key = field["key"]
            label = field["label"]
            ttk.Label(body, text=label).grid(
                row=row, column=0, sticky="w", padx=(0, 12), pady=5
            )
            kind = field.get("type", "entry")
            if kind == "combo":
                choices = field.get("choices") or []
                labels = [choice_label for _, choice_label in choices]
                mapping = {
                    choice_label: value for value, choice_label in choices
                }
                value_by_label = {
                    value: choice_label for value, choice_label in choices
                }
                variable = tk.StringVar()
                current = initial.get(key)
                if current is not None:
                    variable.set(value_by_label.get(current, ""))
                else:
                    variable.set(field.get("default", ""))
                widget = ttk.Combobox(
                    body,
                    textvariable=variable,
                    values=labels,
                    state="readonly",
                    width=38,
                )
                self._value_by_label[key] = mapping
            elif kind == "check":
                variable = tk.BooleanVar(
                    value=bool(initial.get(key, field.get("default", False)))
                )
                widget = ttk.Checkbutton(body, variable=variable)
            elif kind == "number":
                variable = tk.StringVar(
                    value=str(initial.get(key, field.get("default", "")))
                )
                widget = ttk.Entry(body, textvariable=variable, width=40)
            else:
                variable = tk.StringVar(
                    value=str(initial.get(key, field.get("default", "")) or "")
                )
                widget = ttk.Entry(body, textvariable=variable, width=40)
            widget.grid(row=row, column=1, sticky="ew", pady=5)
            self._variables[key] = variable

        body.columnconfigure(1, weight=1)
        buttons = ttk.Frame(body)
        buttons.grid(row=len(fields), column=0, columnspan=2, pady=(16, 0))
        ttk.Button(buttons, text="Сохранить", command=self._save).pack(
            side="left", padx=4
        )
        ttk.Button(buttons, text="Отмена", command=self.destroy).pack(
            side="left", padx=4
        )

        self.bind("<Return>", lambda _event: self._save())
        self.bind("<Escape>", lambda _event: self.destroy())
        self.grab_set()
        self.wait_window()

    def _save(self) -> None:
        result: dict[str, Any] = {}
        for field in self._fields:
            key = field["key"]
            kind = field.get("type", "entry")
            variable = self._variables[key]
            if kind == "check":
                result[key] = bool(variable.get())
                continue
            if kind == "combo":
                label = str(variable.get())
                value = self._value_by_label.get(key, {}).get(label)
                result[key] = value
            else:
                raw = str(variable.get()).strip()
                if kind == "number":
                    result[key] = float(raw) if raw else 0.0
                else:
                    result[key] = raw
            if field.get("required") and not result[key]:
                messagebox.showerror(
                    "Проверка данных",
                    f"Поле «{field['label']}» обязательно для заполнения.",
                    parent=self,
                )
                return
        self.result = result
        self.destroy()


class SettingsDialog(tk.Toplevel):
    def __init__(
        self, master: "CrmApp", settings: GoogleSettings
    ) -> None:
        super().__init__(master)
        self.app = master
        self.title("Настройки Google")
        self.resizable(False, False)
        self.transient(master)
        self.result: GoogleSettings | None = None
        self._variables: dict[str, tk.StringVar] = {
            "service_account_path": tk.StringVar(
                value=settings.service_account_path
            ),
            "oauth_client_secrets": tk.StringVar(
                value=settings.oauth_client_secrets
            ),
            "oauth_token_file": tk.StringVar(value=settings.oauth_token_file),
            "folder_id": tk.StringVar(value=settings.folder_id),
            "login_hint": tk.StringVar(value=settings.login_hint),
        }
        self._build()
        self.grab_set()
        self.wait_window()

    def _build(self) -> None:
        body = ttk.Frame(self, padding=16)
        body.pack(fill="both", expand=True)
        rows = [
            (
                "service_account_path",
                "JSON сервисного аккаунта",
                "file",
            ),
            ("oauth_client_secrets", "OAuth client secret JSON", "file"),
            ("oauth_token_file", "Файл токена OAuth", "save"),
            ("folder_id", "ID папки Google Drive", "paste"),
            ("login_hint", "Email для входа (необязательно)", None),
        ]
        for row, (key, label, action) in enumerate(rows):
            ttk.Label(body, text=label).grid(
                row=row, column=0, sticky="w", padx=(0, 10), pady=5
            )
            ttk.Entry(
                body, textvariable=self._variables[key], width=60
            ).grid(row=row, column=1, sticky="ew", pady=5)
            button_frame = ttk.Frame(body)
            button_frame.grid(row=row, column=2, sticky="w", padx=(8, 0))
            if action == "file":
                ttk.Button(
                    button_frame,
                    text="Обзор",
                    command=lambda k=key: self._choose_file(k),
                ).pack(side="left")
            elif action == "save":
                ttk.Button(
                    button_frame,
                    text="Обзор",
                    command=lambda k=key: self._choose_save_file(k),
                ).pack(side="left")
            elif action == "paste":
                ttk.Button(
                    button_frame,
                    text="Вставить",
                    command=lambda k=key: self._paste(k),
                ).pack(side="left")
        body.columnconfigure(1, weight=1)

        buttons = ttk.Frame(body)
        buttons.grid(row=len(rows), column=0, columnspan=3, pady=(16, 0))
        ttk.Button(buttons, text="Сохранить", command=self._save).pack(
            side="left", padx=4
        )
        ttk.Button(
            buttons, text="Проверить Google", command=self._check_google
        ).pack(side="left", padx=4)
        ttk.Button(buttons, text="Отмена", command=self.destroy).pack(
            side="left", padx=4
        )

    def _choose_file(self, key: str) -> None:
        path = filedialog.askopenfilename(
            parent=self,
            title="Выберите JSON-файл",
            filetypes=[("JSON", "*.json"), ("Все файлы", "*.*")],
        )
        if path:
            self._variables[key].set(path)

    def _choose_save_file(self, key: str) -> None:
        path = filedialog.asksaveasfilename(
            parent=self,
            title="Выберите файл токена",
            defaultextension=".json",
            filetypes=[("JSON", "*.json"), ("Все файлы", "*.*")],
        )
        if path:
            self._variables[key].set(path)

    def _paste(self, key: str) -> None:
        try:
            value = self.clipboard_get()
        except tk.TclError:
            messagebox.showwarning(
                "Буфер обмена", "Буфер обмена пуст.", parent=self
            )
            return
        self._variables[key].set(value.strip())

    def _collect(self) -> GoogleSettings:
        return GoogleSettings(
            **{
                key: variable.get().strip()
                for key, variable in self._variables.items()
            }
        )

    def _check_google(self) -> None:
        settings = self._collect()
        if not settings.oauth_client_secrets or not settings.folder_id:
            messagebox.showwarning(
                "Настройки Google",
                "Укажите OAuth client secret JSON и ID папки.",
                parent=self,
            )
            return

        def job() -> int:
            from google_integration.google_drive_user import (
                GoogleDriveUserCRUD,
            )

            drive = GoogleDriveUserCRUD(
                client_secrets_path=resolve_path(
                    settings.oauth_client_secrets
                ),
                token_path=resolve_path(settings.oauth_token_file),
                folder_id=settings.folder_id,
                login_hint=settings.login_hint,
            )
            return len(drive.list_files(page_size=1000))

        self.app.run_async(
            job,
            lambda count: messagebox.showinfo(
                "Google Drive",
                f"Авторизация успешна. Файлов в папке: {count}.",
                parent=self,
            ),
            lambda error: messagebox.showerror(
                "Google Drive", str(error), parent=self
            ),
        )

    def _save(self) -> None:
        settings = self._collect()
        if not settings.folder_id:
            messagebox.showwarning(
                "Настройки Google",
                "Укажите ID папки Google Drive.",
                parent=self,
            )
            return
        save_settings(settings)
        self.result = settings
        self.destroy()


class CrudTab(ttk.Frame):
    entity = ""
    columns: tuple[str, ...] = ()
    headings: tuple[str, ...] = ()
    filter_options: list[tuple[str, str]] = [("", "Все")]

    def __init__(self, master: tk.Misc, app: "CrmApp") -> None:
        super().__init__(master, padding=8)
        self.app = app
        self.items: dict[int, dict[str, Any]] = {}
        self.search_var = tk.StringVar()
        self.filter_var = tk.StringVar()
        self._build()
        self.after(100, self.refresh)

    def _build(self) -> None:
        toolbar = ttk.Frame(self)
        toolbar.pack(fill="x", pady=(0, 8))

        ttk.Label(toolbar, text="Поиск:").pack(side="left")
        search_entry = ttk.Entry(
            toolbar, textvariable=self.search_var, width=28
        )
        search_entry.pack(side="left", padx=(6, 12))
        search_entry.bind("<Return>", lambda _event: self.refresh())
        self.search_var.trace_add(
            "write", lambda *_args: self.after(350, self.refresh)
        )

        if len(self.filter_options) > 1:
            ttk.Label(toolbar, text="Фильтр:").pack(side="left")
            self.filter_var.set(self.filter_options[0][1])
            filter_combo = ttk.Combobox(
                toolbar,
                textvariable=self.filter_var,
                values=[label for _, label in self.filter_options],
                state="readonly",
                width=18,
            )
            filter_combo.pack(side="left", padx=(6, 12))
            filter_combo.bind(
                "<<ComboboxSelected>>", lambda _event: self.refresh()
            )

        ttk.Button(toolbar, text="Обновить", command=self.refresh).pack(
            side="left", padx=3
        )
        ttk.Button(toolbar, text="Добавить", command=self.add_item).pack(
            side="left", padx=3
        )
        ttk.Button(toolbar, text="Изменить", command=self.edit_item).pack(
            side="left", padx=3
        )
        ttk.Button(toolbar, text="Удалить", command=self.delete_item).pack(
            side="left", padx=3
        )
        for text, command in self.extra_buttons():
            ttk.Button(toolbar, text=text, command=command).pack(
                side="left", padx=3
            )
        ttk.Button(
            toolbar, text="Выгрузить отчёт", command=self.export_report
        ).pack(side="right", padx=3)

        table_frame = ttk.Frame(self)
        table_frame.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(
            table_frame,
            columns=self.columns,
            show="headings",
            selectmode="browse",
        )
        for column, heading in zip(self.columns, self.headings):
            self.tree.heading(column, text=heading)
            width = 90 if column == "id" else 150
            if column in ("email", "title", "name", "company", "client_name"):
                width = 200
            self.tree.column(column, width=width, anchor="w")
        scrollbar = ttk.Scrollbar(
            table_frame, orient="vertical", command=self.tree.yview
        )
        self.tree.configure(yscrollcommand=scrollbar.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        self.tree.bind("<Double-1>", lambda _event: self.edit_item())

    def extra_buttons(self) -> list[tuple[str, Callable[[], None]]]:
        return []

    def _filter_value(self) -> str:
        selected = self.filter_var.get()
        for value, label in self.filter_options:
            if label == selected:
                return value
        return ""

    def _search_value(self) -> str | None:
        value = self.search_var.get().strip()
        return value or None

    def api_params(self) -> dict[str, Any]:
        return {"search": self._search_value()}

    def fetch(self, params: dict[str, Any]) -> list[dict[str, Any]]:
        raise NotImplementedError

    def render_row(self, item: dict[str, Any]) -> tuple[Any, ...]:
        raise NotImplementedError

    def dialog_payload(
        self, item: dict[str, Any] | None
    ) -> dict[str, Any] | None:
        raise NotImplementedError

    def create_record(self, payload: dict[str, Any]) -> Any:
        raise NotImplementedError

    def update_record(self, record_id: int, payload: dict[str, Any]) -> Any:
        raise NotImplementedError

    def delete_record(self, record_id: int) -> Any:
        raise NotImplementedError

    def report_kwargs(self) -> dict[str, Any]:
        return {"search": self._search_value()}

    def refresh(self) -> None:
        params = self.api_params()
        self.app.set_status("Загрузка данных...")

        def job() -> list[dict[str, Any]]:
            return self.fetch(params)

        self.app.run_async(job, self._render, self.app.show_error)

    def _render(self, data: list[dict[str, Any]]) -> None:
        self.items = {int(item["id"]): item for item in data}
        for row in self.tree.get_children():
            self.tree.delete(row)
        for item in data:
            self.tree.insert(
                "",
                "end",
                iid=str(item["id"]),
                values=self.render_row(item),
            )
        self.app.set_status(f"{self.entity}: записей {len(data)}")

    def _selected_id(self) -> int | None:
        selection = self.tree.selection()
        if not selection:
            messagebox.showinfo(
                "CRM", "Сначала выберите запись в таблице.", parent=self
            )
            return None
        return int(selection[0])

    def add_item(self) -> None:
        payload = self.dialog_payload(None)
        if payload is None:
            return

        def job() -> Any:
            return self.create_record(payload)

        self.app.run_async(job, lambda _result: self.refresh(), self.app.show_error)

    def edit_item(self) -> None:
        record_id = self._selected_id()
        if record_id is None:
            return
        payload = self.dialog_payload(self.items.get(record_id))
        if payload is None:
            return

        def job() -> Any:
            return self.update_record(record_id, payload)

        self.app.run_async(job, lambda _result: self.refresh(), self.app.show_error)

    def delete_item(self) -> None:
        record_id = self._selected_id()
        if record_id is None:
            return
        if not messagebox.askyesno(
            "Удаление", f"Удалить запись ID={record_id}?", parent=self
        ):
            return

        def job() -> Any:
            return self.delete_record(record_id)

        self.app.run_async(job, lambda _result: self.refresh(), self.app.show_error)

    def export_report(self) -> None:
        settings = self.app.settings
        if not settings.folder_id or not settings.oauth_client_secrets:
            messagebox.showinfo(
                "Отчёт",
                "Сначала заполните настройки Google и укажите папку.",
                parent=self,
            )
            self.app.open_settings()
            return
        kwargs = self.report_kwargs()
        self.app.set_status("Формирую отчёт...")

        def job() -> dict[str, str]:
            report = self.app.api.report(self.entity, **kwargs)
            return export_report(
                report,
                client_secrets_path=resolve_path(
                    settings.oauth_client_secrets
                ),
                token_path=resolve_path(settings.oauth_token_file),
                folder_id=settings.folder_id,
                login_hint=settings.login_hint,
            )

        self.app.run_async(job, self._report_ready, self.app.show_error)

    def _report_ready(self, result: dict[str, str]) -> None:
        self.app.set_status(f"Отчёт создан: {result['name']}")
        if messagebox.askyesno(
            "Отчёт создан",
            f"{result['name']}\n\nОткрыть таблицу в браузере?",
            parent=self,
        ):
            webbrowser.open(result["url"])


class ClientsTab(CrudTab):
    entity = "clients"
    columns = ("id", "name", "company", "email", "phone", "status", "created_at")
    headings = (
        "ID",
        "Клиент",
        "Компания",
        "Email",
        "Телефон",
        "Статус",
        "Создан",
    )
    filter_options = [
        ("", "Все"),
        ("active", "Активные"),
        ("archived", "В архиве"),
    ]

    def api_params(self) -> dict[str, Any]:
        return {
            "search": self._search_value(),
            "status": self._filter_value() or None,
        }

    def fetch(self, params: dict[str, Any]) -> list[dict[str, Any]]:
        return self.app.api.list_clients(**params)

    def render_row(self, item: dict[str, Any]) -> tuple[Any, ...]:
        return (
            item["id"],
            item["name"],
            item["company"] or "—",
            item["email"] or "—",
            item["phone"] or "—",
            CLIENT_STATUS_LABELS.get(item["status"], item["status"]),
            item["created_at"][:10],
        )

    def dialog_payload(
        self, item: dict[str, Any] | None
    ) -> dict[str, Any] | None:
        fields = [
            {"key": "name", "label": "Имя / название", "required": True},
            {"key": "company", "label": "Компания"},
            {"key": "email", "label": "Email"},
            {"key": "phone", "label": "Телефон"},
            {
                "key": "status",
                "label": "Статус",
                "type": "combo",
                "choices": [
                    ("active", CLIENT_STATUS_LABELS["active"]),
                    ("archived", CLIENT_STATUS_LABELS["archived"]),
                ],
            },
        ]
        initial = dict(item or {"status": "active"})
        return FormDialog(
            self, "Клиент", fields, initial
        ).result

    def create_record(self, payload: dict[str, Any]) -> Any:
        return self.app.api.create_client(payload)

    def update_record(self, record_id: int, payload: dict[str, Any]) -> Any:
        return self.app.api.update_client(record_id, payload)

    def delete_record(self, record_id: int) -> Any:
        return self.app.api.delete_client(record_id)

    def extra_buttons(self) -> list[tuple[str, Callable[[], None]]]:
        return [("В архив", self._archive_selected)]

    def _archive_selected(self) -> None:
        record_id = self._selected_id()
        if record_id is None:
            return

        def job() -> Any:
            return self.app.api.archive_client(record_id)

        self.app.run_async(job, lambda _result: self.refresh(), self.app.show_error)

    def report_kwargs(self) -> dict[str, Any]:
        return {
            "search": self._search_value(),
            "status": self._filter_value() or None,
        }


class DealsTab(CrudTab):
    entity = "deals"
    columns = (
        "id",
        "title",
        "client_name",
        "amount",
        "status",
        "created_at",
        "closed_at",
    )
    headings = (
        "ID",
        "Сделка",
        "Клиент",
        "Сумма, ₽",
        "Статус",
        "Создана",
        "Закрыта",
    )
    filter_options = [
        ("", "Все"),
        ("new", "Новые"),
        ("in_progress", "В работе"),
        ("won", "Успешные"),
        ("lost", "Проигранные"),
    ]

    def api_params(self) -> dict[str, Any]:
        return {
            "search": self._search_value(),
            "status": self._filter_value() or None,
        }

    def fetch(self, params: dict[str, Any]) -> list[dict[str, Any]]:
        return self.app.api.list_deals(**params)

    def render_row(self, item: dict[str, Any]) -> tuple[Any, ...]:
        return (
            item["id"],
            item["title"],
            item.get("client_name") or "—",
            f"{float(item['amount']):,.2f} ₽".replace(",", " "),
            DEAL_STATUS_LABELS.get(item["status"], item["status"]),
            item["created_at"][:10],
            (item.get("closed_at") or "—")[:10],
        )

    def dialog_payload(
        self, item: dict[str, Any] | None
    ) -> dict[str, Any] | None:
        choices = self.app.client_choices()
        fields = [
            {"key": "title", "label": "Название сделки", "required": True},
            {
                "key": "client_id",
                "label": "Клиент",
                "type": "combo",
                "choices": choices,
            },
            {"key": "amount", "label": "Сумма, ₽", "type": "number"},
            {
                "key": "status",
                "label": "Статус",
                "type": "combo",
                "choices": [
                    (value, label)
                    for value, label in DEAL_STATUS_LABELS.items()
                ],
            },
            {"key": "closed_at", "label": "Дата закрытия (ГГГГ-ММ-ДД)"},
            {"key": "description", "label": "Описание"},
        ]
        initial = dict(item or {"status": "new", "amount": 0})
        return FormDialog(self, "Сделка", fields, initial).result

    def create_record(self, payload: dict[str, Any]) -> Any:
        return self.app.api.create_deal(payload)

    def update_record(self, record_id: int, payload: dict[str, Any]) -> Any:
        return self.app.api.update_deal(record_id, payload)

    def delete_record(self, record_id: int) -> Any:
        return self.app.api.delete_deal(record_id)

    def report_kwargs(self) -> dict[str, Any]:
        return {
            "search": self._search_value(),
            "status": self._filter_value() or None,
        }


class TasksTab(CrudTab):
    entity = "tasks"
    columns = (
        "id",
        "title",
        "client_name",
        "deal_title",
        "due_date",
        "is_done",
        "created_at",
    )
    headings = (
        "ID",
        "Задача",
        "Клиент",
        "Сделка",
        "Срок",
        "Выполнена",
        "Создана",
    )
    filter_options = [
        ("", "Все"),
        ("false", "Не выполнены"),
        ("true", "Выполнены"),
    ]

    def api_params(self) -> dict[str, Any]:
        filter_value = self._filter_value()
        return {
            "search": self._search_value(),
            "is_done": None
            if filter_value == ""
            else filter_value == "true",
        }

    def fetch(self, params: dict[str, Any]) -> list[dict[str, Any]]:
        return self.app.api.list_tasks(**params)

    def render_row(self, item: dict[str, Any]) -> tuple[Any, ...]:
        return (
            item["id"],
            item["title"],
            item.get("client_name") or "—",
            item.get("deal_title") or "—",
            (item.get("due_date") or "—")[:10],
            "Да" if item["is_done"] else "Нет",
            item["created_at"][:10],
        )

    def dialog_payload(
        self, item: dict[str, Any] | None
    ) -> dict[str, Any] | None:
        client_choices = self.app.client_choices()
        deal_choices = self.app.deal_choices()
        fields = [
            {"key": "title", "label": "Название задачи", "required": True},
            {
                "key": "client_id",
                "label": "Клиент",
                "type": "combo",
                "choices": client_choices,
            },
            {
                "key": "deal_id",
                "label": "Сделка",
                "type": "combo",
                "choices": deal_choices,
            },
            {"key": "due_date", "label": "Срок (ГГГГ-ММ-ДД)"},
            {"key": "is_done", "label": "Выполнена", "type": "check"},
            {"key": "description", "label": "Описание"},
        ]
        initial = dict(item or {"is_done": False})
        return FormDialog(self, "Задача", fields, initial).result

    def create_record(self, payload: dict[str, Any]) -> Any:
        return self.app.api.create_task(payload)

    def update_record(self, record_id: int, payload: dict[str, Any]) -> Any:
        return self.app.api.update_task(record_id, payload)

    def delete_record(self, record_id: int) -> Any:
        return self.app.api.delete_task(record_id)

    def extra_buttons(self) -> list[tuple[str, Callable[[], None]]]:
        return [("Переключить статус", self._toggle_selected)]

    def _toggle_selected(self) -> None:
        record_id = self._selected_id()
        if record_id is None:
            return

        def job() -> Any:
            return self.app.api.toggle_task(record_id)

        self.app.run_async(job, lambda _result: self.refresh(), self.app.show_error)

    def report_kwargs(self) -> dict[str, Any]:
        filter_value = self._filter_value()
        return {
            "search": self._search_value(),
            "is_done": None
            if filter_value == ""
            else filter_value == "true",
        }


class CrmApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("Mini CRM")
        self.geometry("1240x720")
        self.minsize(980, 560)
        self.api = CrmApiClient()
        self.settings = load_settings()
        self._build()
        self.after(300, self._check_health)

    def _build(self) -> None:
        header = ttk.Frame(self, padding=(12, 10))
        header.pack(fill="x")
        ttk.Label(
            header,
            text="Мини-CRM",
            font=("Arial", 18, "bold"),
        ).pack(side="left")
        ttk.Button(
            header,
            text="Настройки Google",
            command=self.open_settings,
        ).pack(side="right")
        ttk.Button(
            header, text="Обновить всё", command=self.refresh_all
        ).pack(side="right", padx=6)

        self.notebook = ttk.Notebook(self)
        self.notebook.pack(fill="both", expand=True, padx=12, pady=(0, 8))
        self.clients_tab = ClientsTab(self.notebook, self)
        self.deals_tab = DealsTab(self.notebook, self)
        self.tasks_tab = TasksTab(self.notebook, self)
        self.notebook.add(self.clients_tab, text="Клиенты")
        self.notebook.add(self.deals_tab, text="Сделки")
        self.notebook.add(self.tasks_tab, text="Задачи")

        self.status_var = tk.StringVar(value="Готово")
        status_bar = ttk.Label(
            self,
            textvariable=self.status_var,
            relief="sunken",
            anchor="w",
            padding=4,
        )
        status_bar.pack(fill="x", side="bottom")

    def set_status(self, message: str) -> None:
        self.status_var.set(message)

    def show_error(self, error: Exception) -> None:
        self.set_status("Ошибка")
        if isinstance(error, ApiError):
            messagebox.showerror("Ошибка API", str(error))
        else:
            messagebox.showerror("Ошибка", str(error))

    def run_async(
        self,
        job: Callable[[], Any],
        on_success: Callable[[Any], None],
        on_error: Callable[[Exception], None] | None = None,
    ) -> None:
        def worker() -> None:
            try:
                result = job()
            except Exception as error:
                self.after(
                    0,
                    lambda err=error: (on_error or self.show_error)(err),
                )
                return
            self.after(0, lambda value=result: on_success(value))

        threading.Thread(target=worker, daemon=True).start()

    def _check_health(self) -> None:
        def job() -> dict[str, Any]:
            return self.api.health()

        self.run_async(
            job,
            lambda _result: self.set_status(
                f"API доступен: {self.api.base_url}"
            ),
            lambda error: self.set_status(f"API недоступен: {error}"),
        )

    def refresh_all(self) -> None:
        self.clients_tab.refresh()
        self.deals_tab.refresh()
        self.tasks_tab.refresh()

    def open_settings(self) -> None:
        dialog = SettingsDialog(self, self.settings)
        if dialog.result is not None:
            self.settings = dialog.result
            self.set_status("Настройки Google сохранены")

    def client_choices(self) -> list[tuple[int | None, str]]:
        try:
            items = self.api.list_clients(limit=1000)
        except ApiError as error:
            messagebox.showerror("Клиенты", str(error))
            return [(None, "—")]
        return [(None, "—")] + [
            (item["id"], f"{item['id']} — {item['name']}")
            for item in items
        ]

    def deal_choices(self) -> list[tuple[int | None, str]]:
        try:
            items = self.api.list_deals(limit=1000)
        except ApiError as error:
            messagebox.showerror("Сделки", str(error))
            return [(None, "—")]
        return [(None, "—")] + [
            (item["id"], f"{item['id']} — {item['title']}")
            for item in items
        ]


def main() -> None:
    app = CrmApp()
    app.mainloop()


if __name__ == "__main__":
    main()
