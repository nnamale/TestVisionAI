"""Раздел «Тесты»: список тестов слева, вопросы выбранного теста справа."""
import os
import re
from tkinter import filedialog

import customtkinter as ctk

from database.models import EXTENDED, OPTION_LETTERS, QUESTION_TYPES
from modules.answer_checker import fmt, parse_criteria
from modules.test_printer import PrintError, estimate_pages, save_sheet
from ui import theme as t
from ui.import_dialog import ImportDialog
from ui.question_dialog import QuestionDialog, TestDialog
from ui.widgets import Card, Page, auto_wrap, button, clear, confirm, label, scroll_area, show_error


class TestsPage(Page):
    __test__ = False

    def __init__(self, master, app):
        super().__init__(master, app, "Тесты", "Вопросы, правильные ответы и критерии задаёт преподаватель")
        button(self.actions, "Создать тест", self.create_test, icon="add").pack(side="right")
        button(self.actions, "Тест из кода", self.import_test, "ghost", "code").pack(side="right", padx=8)
        self.body.columnconfigure(1, weight=1)
        self.body.rowconfigure(0, weight=1)
        self.list = scroll_area(self.body, width=280)
        self.list.grid(row=0, column=0, sticky="ns", padx=(0, t.GAP))
        self.detail = Card(self.body)
        self.detail.grid(row=0, column=1, sticky="nsew")
        self.selected: int | None = None

    def on_show(self, create: bool = False) -> None:
        self.refresh()
        if create:
            self.after(150, self.create_test)

    def refresh(self) -> None:
        tests = self.app.tests.list_tests()
        if self.selected not in [x.id for x in tests]:
            self.selected = tests[0].id if tests else None
        clear(self.list)
        for test in tests:
            self._test_item(test)
        self._show_detail()

    def _test_item(self, test) -> None:
        active = test.id == self.selected
        card = ctk.CTkFrame(self.list, corner_radius=t.RADIUS, border_width=1, cursor="hand2",
                            fg_color=t.CARD, border_color=t.BLUE if active else t.BORDER)
        card.pack(fill="x", pady=(0, 8), padx=(0, 6))
        title = label(card, test.title, 13, bold=True, wrap=236)
        title.pack(anchor="w", padx=14, pady=(10, 0))
        info = f"{test.subject or 'Без предмета'}\nВопросов: {test.question_count} · Баллов: {fmt(test.max_score)}"
        note = label(card, info, 12, t.MUTED, wrap=236)
        note.pack(anchor="w", padx=14, pady=(2, 10))
        for widget in (card, title, note):
            widget.bind("<Button-1>", lambda e, i=test.id: self.select(i))

    def select(self, test_id: int) -> None:
        self.selected = test_id
        self.refresh()

    # ---------- правая часть ----------
    def _show_detail(self) -> None:
        clear(self.detail)
        if self.selected is None:
            box = ctk.CTkFrame(self.detail, fg_color="transparent")
            box.place(relx=0.5, rely=0.45, anchor="center")
            label(box, "Тестов пока нет", 17, bold=True).pack()
            label(box, "Создайте тест вручную или вставьте готовый код с вопросами.",
                  color=t.MUTED).pack(pady=(4, 14))
            row = ctk.CTkFrame(box, fg_color="transparent")
            row.pack()
            button(row, "Тест из кода", self.import_test, "ghost", "code").pack(side="left", padx=(0, 8))
            button(row, "Создать тест", self.create_test, icon="add").pack(side="left")
            return
        test = self.app.tests.get_test(self.selected)
        head = ctk.CTkFrame(self.detail, fg_color="transparent")
        head.pack(fill="x", padx=t.INNER, pady=(14, 8))
        tools = ctk.CTkFrame(head, fg_color="transparent")
        tools.pack(side="right", anchor="n")
        button(tools, "Добавить вопрос", self.add_question, icon="add").pack(side="right")
        button(tools, "", self.delete_test, "ghost", "delete", 36).pack(side="right", padx=8)
        button(tools, "Изменить", self.edit_test, "ghost", "edit").pack(side="right")
        texts = ctk.CTkFrame(head, fg_color="transparent")
        texts.pack(side="left", fill="x", expand=True)
        auto_wrap(label(texts, test.title, 17, bold=True), texts, 10).pack(anchor="w")
        if test.description:
            auto_wrap(label(texts, test.description, 13, t.MUTED), texts, 10).pack(anchor="w")
        if test.questions:
            row = ctk.CTkFrame(self.detail, fg_color="transparent")
            row.pack(fill="x", padx=t.INNER, pady=(0, 10))
            button(row, "Бланк для печати", self.print_test, "ghost", "print").pack(side="left")
            pages = estimate_pages(test)
            if pages > 1:
                auto_wrap(label(row, f"Бланк займёт около {pages} страниц, а проверяется одна фотография. "
                                     "Лучше разделить тест.", 12, t.AMBER), row, 210).pack(side="left", padx=12)

        area = scroll_area(self.detail)
        area.pack(fill="both", expand=True, padx=(8, 4), pady=(0, 8))
        if not test.questions:
            label(area, "В тесте нет вопросов. Нажмите «Добавить вопрос».", color=t.MUTED).pack(
                anchor="w", padx=10, pady=10)
        for q in test.questions:
            self._question_item(area, q)

    def _question_item(self, area, q) -> None:
        box = ctk.CTkFrame(area, fg_color=t.FIELD, corner_radius=t.RADIUS)
        box.pack(fill="x", pady=(0, 8), padx=(0, 6))
        tools = ctk.CTkFrame(box, fg_color="transparent")
        tools.pack(side="right", anchor="n", padx=10, pady=10)
        button(tools, "", lambda: self.delete_question(q), "ghost", "delete", 34, 32).pack(side="right")
        button(tools, "", lambda: self.edit_question(q), "ghost", "edit", 34, 32).pack(side="right", padx=6)
        body = ctk.CTkFrame(box, fg_color="transparent")
        body.pack(side="left", fill="x", expand=True, padx=14, pady=10)
        auto_wrap(label(body, f"{q.position}. {q.text}", 13, bold=True), body, 6).pack(anchor="w")
        label(body, f"{QUESTION_TYPES[q.type]} · {fmt(q.points)} б.", 12, t.MUTED).pack(anchor="w")
        if q.options:
            for i, option in enumerate(q.options):
                label(body, f"{OPTION_LETTERS[i]})  {option.text}" + ("   — верно" if option.is_correct else ""),
                      13, t.GREEN if option.is_correct else t.TEXT, height=22).pack(anchor="w")
        else:
            auto_wrap(label(body, f"Эталон: {q.key_text()}", 13, t.GREEN), body, 6).pack(anchor="w")
        if q.type == EXTENDED:
            lines = "\n".join(f"• {text} (вес {fmt(weight)})" for text, weight in parse_criteria(q))
            auto_wrap(label(body, lines, 12, t.MUTED), body, 6).pack(anchor="w", pady=(2, 0))

    # ---------- действия ----------
    def create_test(self) -> None:
        test_id = TestDialog(self, self.app).run()
        if test_id:
            self.selected = test_id
            self.refresh()

    def import_test(self) -> None:
        test_id = ImportDialog(self, self.app).run()
        if test_id:
            self.selected = test_id
            self.refresh()

    def print_test(self) -> None:
        """Сохраняет бланк и открывает его в Word: оттуда его можно напечатать."""
        test = self.app.tests.get_test(self.selected)
        name = re.sub(r'[\\/:*?"<>|\s]+', " ", test.title).strip(" .")[:80] or "Тест"
        path = filedialog.asksaveasfilename(parent=self, title="Сохранить бланк", defaultextension=".docx",
                                            initialfile=f"{name}.docx", filetypes=[("Документ Word", "*.docx")])
        if not path:
            return
        try:
            save_sheet(test, path)
        except PrintError as exc:
            return show_error(self, str(exc))
        try:
            os.startfile(path)
        except OSError:
            show_error(self, f"Бланк сохранён, но открыть его не удалось. Нужен Word или другая программа "
                             f"для файлов .docx.\n\n{path}", "Бланк сохранён")

    def edit_test(self) -> None:
        if TestDialog(self, self.app, self.app.tests.get_test(self.selected)).run():
            self.refresh()

    def delete_test(self) -> None:
        test = self.app.tests.get_test(self.selected)
        if confirm(self, "Удалить тест?", f"«{test.title}» и все его вопросы будут удалены без возможности "
                                          "восстановления. Проверенные работы останутся в результатах."):
            self.app.tests.delete_test(test.id)
            self.refresh()

    def add_question(self) -> None:
        if QuestionDialog(self, self.app, self.selected).run():
            self.refresh()

    def edit_question(self, q) -> None:
        if QuestionDialog(self, self.app, self.selected, q).run():
            self.refresh()

    def delete_question(self, q) -> None:
        if confirm(self, "Удалить вопрос?", f"Вопрос {q.position} «{q.text}» будет удалён из теста."):
            self.app.tests.delete_question(q.id)
            self.refresh()
