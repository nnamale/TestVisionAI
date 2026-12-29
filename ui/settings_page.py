"""Раздел «Настройки»: подключение ИИ, оценивание, оформление, сведения."""
import platform
import tkinter as tk
import webbrowser

import customtkinter as ctk

import config
from modules.ai_service import AIService
from ui import theme as t
from ui.widgets import (Card, Page, auto_wrap, button, entry, label, option_menu, scroll_area, segmented, set_text)
from ui.worker import run_in_background

THEMES = {"Тёмная": "dark", "Светлая": "light", "Как в системе": "system"}
PROVIDER_BY_TITLE = {p["title"]: key for key, p in config.PROVIDERS.items()}


class SettingsPage(Page):
    def __init__(self, master, app):
        super().__init__(master, app, "Настройки")
        area = scroll_area(self.body)
        area.pack(fill="both", expand=True)
        area.columnconfigure((0, 1), weight=1, uniform="col")
        left, right = (ctk.CTkFrame(area, fg_color="transparent") for _ in range(2))
        left.grid(row=0, column=0, sticky="new", padx=(0, t.GAP // 2))
        right.grid(row=0, column=1, sticky="new", padx=(t.GAP // 2, 6))
        self._build_ai(left)
        self._build_grading(right)
        self._build_profile(right)
        self._build_about(left)

    @staticmethod
    def _field(master, caption: str, widget_factory, **pack):
        label(master, caption, 12, t.MUTED).pack(anchor="w", padx=t.INNER)
        widget = widget_factory(master)
        widget.pack(**{"fill": "x", "padx": t.INNER, "pady": (0, 10), **pack})
        return widget

    # ---------- карточки ----------
    def _build_ai(self, master) -> None:
        card = Card(master, "Подключение к нейросети")
        card.pack(fill="x")
        self.provider = self._field(card, "Сервис", lambda m: option_menu(
            m, list(PROVIDER_BY_TITLE), self._change_provider))
        self.model = self._field(card, "Модель", lambda m: option_menu(m, ["—"]))
        label(card, "API-ключ", 12, t.MUTED).pack(anchor="w", padx=t.INNER)
        key_row = ctk.CTkFrame(card, fg_color="transparent")
        key_row.pack(fill="x", padx=t.INNER, pady=(0, 10))
        button(key_row, "Вставить", self.paste_key, "ghost").pack(side="right")
        self.key = entry(key_row, "Ключ не задан", show="•")
        self.key.pack(side="left", fill="x", expand=True, padx=(0, 8))
        row = ctk.CTkFrame(card, fg_color="transparent")
        row.pack(fill="x", padx=t.INNER)
        button(row, "Сохранить", self.save_ai).pack(side="left")
        self.test_btn = button(row, "Проверить подключение", self.test_connection, "ghost")
        self.test_btn.pack(side="left", padx=8)
        button(row, "Получить ключ", self.open_key_page, "ghost").pack(side="left")
        self.ai_note = auto_wrap(label(card, "", 13), card, 2 * t.INNER)
        self.ai_note.pack(anchor="w", padx=t.INNER, pady=(8, 0))
        auto_wrap(label(card, "Ключ хранится только в файле .env на этом компьютере. На бесплатном тарифе "
                              "Gemini Google может использовать отправленные данные для улучшения сервисов: "
                              "не отправляйте снимки с лишними личными данными.", 12, t.MUTED),
                  card, 2 * t.INNER).pack(anchor="w", padx=t.INNER, pady=(4, t.INNER))

    def _build_grading(self, master) -> None:
        card = Card(master, "Оценивание")
        card.pack(fill="x")
        label(card, "Минимальный процент для оценки", 12, t.MUTED).pack(anchor="w", padx=t.INNER)
        row = ctk.CTkFrame(card, fg_color="transparent")
        row.pack(fill="x", padx=t.INNER, pady=(2, 10))
        self.grades = {}
        for key, title in (("grade5", "«5»"), ("grade4", "«4»"), ("grade3", "«3»")):
            label(row, title).pack(side="left", padx=(0, 6))
            self.grades[key] = entry(row, width=58)
            self.grades[key].pack(side="left", padx=(0, 16))
        self.partial = ctk.CTkSwitch(card, text="Частичный балл за вопросы с несколькими ответами",
                                     font=t.font(13), text_color=t.TEXT, progress_color=t.BLUE, fg_color=t.BORDER)
        self.partial.pack(anchor="w", padx=t.INNER, pady=(0, 10))
        self.threshold_text = label(card, "", 12, t.MUTED)
        self.threshold_text.pack(anchor="w", padx=t.INNER)
        self.threshold = ctk.CTkSlider(card, from_=0.4, to=0.95, number_of_steps=11, command=self._show_threshold,
                                       button_color=t.BLUE, button_hover_color=t.BLUE_HOVER,
                                       progress_color=t.BLUE, fg_color=t.BORDER)
        self.threshold.pack(fill="x", padx=t.INNER, pady=(4, 10))
        button(card, "Сохранить", self.save_grading).pack(anchor="w", padx=t.INNER)
        self.grade_note = auto_wrap(label(card, "", 13), card, 2 * t.INNER)
        self.grade_note.pack(anchor="w", padx=t.INNER, pady=(6, 12))

    def _build_profile(self, master) -> None:
        card = Card(master, "Преподаватель и оформление")
        card.pack(fill="x", pady=(t.GAP, 0))
        label(card, "Имя для приветствия", 12, t.MUTED).pack(anchor="w", padx=t.INNER)
        row = ctk.CTkFrame(card, fg_color="transparent")
        row.pack(fill="x", padx=t.INNER, pady=(0, 10))
        self.name = entry(row, "Например: Анна Сергеевна")
        self.name.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.name_btn = button(row, "Сохранить", self.save_name, "ghost")
        self.name_btn.pack(side="right")
        label(card, "Тема", 12, t.MUTED).pack(anchor="w", padx=t.INNER)
        self.theme = segmented(card, list(THEMES), lambda v: self.app.set_theme(THEMES[v]))
        self.theme.pack(anchor="w", padx=t.INNER, pady=(2, t.INNER))

    def _build_about(self, master) -> None:
        card = Card(master, "О приложении")
        card.pack(fill="x", pady=(t.GAP, 0))
        text = (f"{config.APP_NAME}, версия {config.APP_VERSION}\n{config.APP_THEME}\n"
                f"Python {platform.python_version()}, CustomTkinter {ctk.__version__}, SQLite, OpenCV\n"
                f"База данных: файл {config.DB_PATH.name} в папке {config.DATA_DIR.name}")
        auto_wrap(label(card, text, 13, t.MUTED), card, 2 * t.INNER).pack(anchor="w", padx=t.INNER,
                                                                          pady=(0, t.INNER))

    # ---------- заполнение ----------
    def on_show(self) -> None:
        values = self.app.settings.all()
        provider = config.PROVIDERS[values["provider"]]
        self.provider.set(provider["title"])
        self._change_provider(provider["title"])
        if values["model"] in provider["models"]:
            self.model.set(values["model"])
        for key, field in self.grades.items():
            set_text(field, f"{float(values[key]):g}")
        (self.partial.select if values["partial_credit"] == "1" else self.partial.deselect)()
        self.threshold.set(float(values["confidence_threshold"]))
        self._show_threshold(self.threshold.get())
        set_text(self.name, values["teacher_name"])
        self.theme.set(next(k for k, v in THEMES.items() if v == values["theme"]))
        self.grade_note.configure(text="")

    def _change_provider(self, title: str) -> None:
        key = PROVIDER_BY_TITLE[title]
        models = config.PROVIDERS[key]["models"]
        self.model.configure(values=models)
        self.model.set(models[0])
        set_text(self.key, self.app.settings.get_api_key(key))
        self.ai_note.configure(text="")

    def _show_threshold(self, value: float) -> None:
        self.threshold_text.configure(text=f"Просить проверить ответ, если ИИ уверен меньше чем на {value:.0%}")

    # ---------- действия ----------
    def _note(self, widget, text: str, color) -> None:
        widget.configure(text=text, text_color=color)

    def paste_key(self) -> None:
        """Заменяет содержимое поля ключом из буфера обмена."""
        try:
            key = self.clipboard_get().strip()
        except tk.TclError:                         # буфер пуст или в нём не текст
            key = ""
        if not key:
            return self._note(self.ai_note, "В буфере обмена нет текста. Скопируйте ключ на сайте сервиса.", t.AMBER)
        if len(key.split()) > 1:
            return self._note(self.ai_note, "Скопирован не ключ, а текст с пробелами. Скопируйте только ключ.", t.AMBER)
        set_text(self.key, key)
        self._note(self.ai_note, "Ключ вставлен. Нажмите «Сохранить».", t.GREEN)

    def save_ai(self) -> None:
        provider = PROVIDER_BY_TITLE[self.provider.get()]
        try:
            self.app.settings.save_api_key(provider, self.key.get())
        except OSError as exc:
            return self._note(self.ai_note, f"Не удалось записать файл .env: {exc}", t.RED)
        self.app.settings.save(provider=provider, model=self.model.get())
        self.app.refresh_ai_state()
        self._note(self.ai_note, "Настройки сохранены." if self.key.get().strip() else
                   "Сохранено, но без ключа распознавание работать не будет.", t.GREEN if self.key.get().strip() else t.AMBER)

    def test_connection(self) -> None:
        ai = AIService(PROVIDER_BY_TITLE[self.provider.get()], self.model.get(), self.key.get())
        self.test_btn.configure(state="disabled")
        self._note(self.ai_note, "Проверяю подключение…", t.MUTED)

        def finish(text, color):
            self.test_btn.configure(state="normal")
            self._note(self.ai_note, text, color)
        run_in_background(self, lambda progress: ai.check_connection(),
                          lambda text: finish(text, t.GREEN), lambda exc: finish(str(exc), t.RED))

    def open_key_page(self) -> None:
        webbrowser.open(config.PROVIDERS[PROVIDER_BY_TITLE[self.provider.get()]]["key_url"])

    def save_grading(self) -> None:
        try:
            values = [float(self.grades[k].get().replace(",", ".")) for k in ("grade5", "grade4", "grade3")]
        except ValueError:
            return self._note(self.grade_note, "Пороги оценок должны быть числами.", t.RED)
        try:
            self.app.settings.save_grades(*values)
        except ValueError as exc:
            return self._note(self.grade_note, str(exc), t.RED)
        self.app.settings.save(partial_credit=int(self.partial.get()),
                               confidence_threshold=round(self.threshold.get(), 2))
        self._note(self.grade_note, "Сохранено. Новые правила действуют для следующих проверок.", t.GREEN)

    def save_name(self) -> None:
        self.app.settings.save(teacher_name=self.name.get().strip())
        self.name_btn.configure(text="Сохранено")
        self.after(1500, lambda: self.name_btn.configure(text="Сохранить"))
