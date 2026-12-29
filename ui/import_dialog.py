"""Окно «Тест из кода»: запрос для нейросети, вставка кода, просмотр и создание теста."""
import tkinter as tk

import customtkinter as ctk

from database.models import EXTENDED, OPTION_LETTERS, QUESTION_TYPES
from modules.answer_checker import fmt, parse_criteria
from modules.test_import import build_prompt, parse_test_code
from ui import theme as t
from ui.widgets import Dialog, auto_wrap, button, clear, entry, label, scroll_area, set_text, textbox


class ImportDialog(Dialog):
    """Два шага: вставить код и просмотреть вопросы. До просмотра в базу ничего не пишется."""

    def __init__(self, master, app):
        super().__init__(master, "Тест из кода", 760, 660)
        self.app, self.test, self.code_text = app, None, ""
        self.topic_text, self.count_text = "", "10"
        self._build_code_step()

    # ---------- шаг 1: код ----------
    def _build_code_step(self) -> None:
        self._start_step()
        label(self.content, "1. Получите код у любой нейросети", 15, bold=True).pack(anchor="w")
        label(self.content, "Скопируйте готовый запрос, вставьте его в чат с нейросетью и скопируйте её ответ.",
              13, t.MUTED).pack(anchor="w", pady=(2, 6))
        row = ctk.CTkFrame(self.content, fg_color="transparent")
        row.pack(fill="x")
        self.copy_btn = button(row, "Скопировать запрос", self.copy_prompt, "ghost")
        self.copy_btn.pack(side="right")
        self.count = entry(row, width=56)
        self.count.pack(side="right", padx=8)
        label(row, "Вопросов", 12, t.MUTED).pack(side="right")
        self.topic = entry(row, "Тема, например: циклы в Python")
        self.topic.pack(side="left", fill="x", expand=True, padx=(0, 12))
        set_text(self.topic, self.topic_text)
        set_text(self.count, self.count_text)

        head = ctk.CTkFrame(self.content, fg_color="transparent")
        head.pack(fill="x", pady=(18, 6))
        label(head, "2. Вставьте код теста", 15, bold=True).pack(side="left")
        button(head, "Вставить", self.paste_code, "ghost").pack(side="right")
        self.code = textbox(self.content, 200)
        self.code.configure(font=ctk.CTkFont("Consolas", 13), wrap="none")
        self.code.insert("1.0", self.code_text)
        self.code.pack(fill="both", expand=True)
        self.add_buttons("Далее", self.preview)

    def _start_step(self) -> None:
        clear(self.content)
        clear(self.footer)
        self.fail("")

    def _remember(self) -> None:
        self.topic_text, self.count_text = self.topic.get(), self.count.get()
        self.code_text = self.code.get("1.0", "end").strip()

    def copy_prompt(self) -> None:
        try:
            prompt = build_prompt(self.topic.get(), self.count.get())
        except ValueError as exc:
            return self.fail(str(exc))
        self.clipboard_clear()
        self.clipboard_append(prompt)
        self.fail("")
        self.copy_btn.configure(text="Скопировано")
        self.after(2000, lambda b=self.copy_btn: b.winfo_exists() and b.configure(text="Скопировать запрос"))

    def paste_code(self) -> None:
        try:
            text = self.clipboard_get()
        except tk.TclError:                         # буфер пуст или в нём не текст
            text = ""
        if not text.strip():
            return self.fail("В буфере обмена нет текста. Скопируйте ответ нейросети.")
        self.code.delete("1.0", "end")
        self.code.insert("1.0", text)
        self.fail("")

    # ---------- шаг 2: просмотр ----------
    def preview(self) -> None:
        self._remember()
        try:
            self.test = parse_test_code(self.code_text)
        except ValueError as exc:
            return self.fail(str(exc))
        self._start_step()
        label(self.content, "Проверьте вопросы и правильные ответы", 15, bold=True).pack(anchor="w")
        auto_wrap(label(self.content, "Нейросеть могла ошибиться, а по этому ключу будут выставляться баллы. "
                                      "После создания любой вопрос можно изменить.", 13, t.AMBER),
                  self.content).pack(anchor="w", pady=(2, 8))
        label(self.content, "Название теста", 12, t.MUTED).pack(anchor="w")
        self.name = entry(self.content, "Например: Циклы и функции")
        self.name.pack(fill="x", pady=(0, 10))
        set_text(self.name, self.test.title)
        area = scroll_area(self.content)
        area.pack(fill="both", expand=True)
        for q in self.test.questions:
            self._question(area, q)
        label(self.footer, f"Вопросов: {self.test.question_count} · Баллов: {fmt(self.test.max_score)}",
              13, t.MUTED).pack(side="left")
        button(self.footer, "Создать тест", self.save).pack(side="right")
        button(self.footer, "Назад", self._build_code_step, "ghost", "back").pack(side="right", padx=(0, 8))

    @staticmethod
    def _question(area, q) -> None:
        box = ctk.CTkFrame(area, fg_color=t.CARD, corner_radius=t.RADIUS)
        box.pack(fill="x", pady=(0, 8), padx=(0, 6))
        body = ctk.CTkFrame(box, fg_color="transparent")
        body.pack(fill="x", padx=14, pady=10)
        lines = [(f"{q.position}. {q.text}", 13, t.TEXT, True),
                 (f"{QUESTION_TYPES[q.type]} · {fmt(q.points)} б.", 12, t.MUTED, False)]
        lines += [(f"{OPTION_LETTERS[i]})  {o.text}" + ("   — верно" if o.is_correct else ""), 13,
                   t.GREEN if o.is_correct else t.TEXT, False) for i, o in enumerate(q.options)]
        if not q.options:
            lines.append((f"Эталон: {q.key_text()}", 13, t.GREEN, False))
        if q.type == EXTENDED:
            lines += [(f"• {text} (вес {fmt(weight)})", 12, t.MUTED, False) for text, weight in parse_criteria(q)]
        for text, size, color, bold in lines:
            auto_wrap(label(body, text, size, color, bold), body, 6).pack(anchor="w")

    def save(self) -> None:
        self.test.title = self.name.get()
        try:
            self.result = self.app.tests.import_test(self.test)
        except ValueError as exc:
            return self.fail(str(exc))
        self.destroy()
