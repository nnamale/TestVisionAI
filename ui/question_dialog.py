"""Окна создания теста и вопроса."""
import tkinter as tk

import customtkinter as ctk

from database.models import (EXTENDED, MULTIPLE, OPTION_LETTERS, QUESTION_TYPES, SHORT, SINGLE,
                             AnswerOption, Question, Test)
from modules.answer_checker import fmt
from ui import theme as t
from ui.widgets import Dialog, button, clear, entry, label, option_menu, scroll_area, textbox


class TestDialog(Dialog):
    """Название, предмет и описание теста."""

    def __init__(self, master, app, test: Test | None = None):
        super().__init__(master, "Изменить тест" if test else "Новый тест", 500)
        self.app, self.test = app, test
        label(self.content, "Название", 12, t.MUTED).pack(anchor="w")
        self.name = entry(self.content, "Например: Циклы и функции")
        self.name.pack(fill="x", pady=(0, 10))
        label(self.content, "Предмет", 12, t.MUTED).pack(anchor="w")
        self.subject = entry(self.content, "Например: Программирование")
        self.subject.pack(fill="x", pady=(0, 10))
        label(self.content, "Описание (необязательно)", 12, t.MUTED).pack(anchor="w")
        self.description = textbox(self.content, 70)
        self.description.pack(fill="x")
        if test:
            self.name.insert(0, test.title)
            if test.subject:
                self.subject.insert(0, test.subject)
            self.description.insert("1.0", test.description)
        self.add_buttons("Сохранить", self.save)
        self.after(200, self.name.focus_set)

    def save(self) -> None:
        try:
            self.result = self.app.tests.save_test(
                self.name.get(), self.subject.get(), self.description.get("1.0", "end"),
                self.test.id if self.test else None)
        except ValueError as exc:
            return self.fail(str(exc))
        self.destroy()


class QuestionDialog(Dialog):
    """Вопрос любого из четырёх типов. Поля ниже меняются вместе с типом."""

    def __init__(self, master, app, test_id: int, question: Question | None = None):
        super().__init__(master, "Изменить вопрос" if question else "Новый вопрос", 640, 640)
        self.app, self.test_id = app, test_id
        self.question = question or Question(SINGLE, "", 1, [AnswerOption(""), AnswerOption("")])
        q = self.question

        top = ctk.CTkFrame(self.content, fg_color="transparent")
        top.pack(fill="x")
        left = ctk.CTkFrame(top, fg_color="transparent")
        left.pack(side="left")
        label(left, "Тип задания", 12, t.MUTED).pack(anchor="w")
        self.kind = option_menu(left, list(QUESTION_TYPES.values()), self._change_kind, 300)
        self.kind.set(QUESTION_TYPES[q.type])
        self.kind.pack()
        right = ctk.CTkFrame(top, fg_color="transparent")
        right.pack(side="left", padx=16)
        label(right, "Максимальный балл", 12, t.MUTED).pack(anchor="w")
        self.points = entry(right, width=130)
        self.points.insert(0, fmt(q.points))
        self.points.pack()

        label(self.content, "Текст вопроса", 12, t.MUTED).pack(anchor="w", pady=(10, 0))
        self.text = textbox(self.content, 62)
        self.text.insert("1.0", q.text)
        self.text.pack(fill="x")
        self.area = scroll_area(self.content)
        self.area.pack(fill="both", expand=True, pady=(8, 0))

        self.type = q.type
        self.options = [[o.text, o.is_correct] for o in q.options] or [["", False], ["", False]]
        self.reference, self.criteria = q.reference_answer, q.criteria
        self.reference_box = self.criteria_box = None
        self.rows = []
        self._build_area()
        self.add_buttons("Сохранить вопрос", self.save)

    # ---------- изменяемая часть ----------
    def _change_kind(self, title: str) -> None:
        self._collect()
        self.type = next(k for k, v in QUESTION_TYPES.items() if v == title)
        if self.type == SINGLE:                         # оставить только одну отметку
            marked = [i for i, o in enumerate(self.options) if o[1]]
            for i in marked[1:]:
                self.options[i][1] = False
        self._build_area()

    def _build_area(self) -> None:
        clear(self.area)
        self.rows, self.reference_box, self.criteria_box = [], None, None
        if self.type in (SINGLE, MULTIPLE):
            self._build_options()
        elif self.type == SHORT:
            label(self.area, "Допустимые ответы — каждый с новой строки", 12, t.MUTED).pack(anchor="w")
            self.reference_box = textbox(self.area, 100)
            self.reference_box.insert("1.0", self.reference)
            self.reference_box.pack(fill="x")
            label(self.area, "Точное совпадение засчитывается сразу, регистр и «ё» не важны. "
                             "Другую формулировку оценит ИИ по этим вариантам.", 12, t.MUTED, wrap=560).pack(
                anchor="w", pady=(6, 0))
        else:
            label(self.area, "Эталонный ответ", 12, t.MUTED).pack(anchor="w")
            self.reference_box = textbox(self.area, 90)
            self.reference_box.insert("1.0", self.reference)
            self.reference_box.pack(fill="x")
            label(self.area, "Критерии — каждый с новой строки, вес после черты", 12, t.MUTED).pack(
                anchor="w", pady=(10, 0))
            self.criteria_box = textbox(self.area, 90)
            self.criteria_box.insert("1.0", self.criteria)
            self.criteria_box.pack(fill="x")
            label(self.area, "Пример: Названа обработка ошибок | 2. Без критериев ИИ сравнит ответ "
                             "с эталоном целиком.", 12, t.MUTED, wrap=560).pack(anchor="w", pady=(6, 0))

    def _build_options(self) -> None:
        hint = "Отметьте правильный вариант" if self.type == SINGLE else "Отметьте все правильные варианты"
        label(self.area, hint, 12, t.MUTED).pack(anchor="w", pady=(0, 4))
        self.choice = tk.IntVar(value=next((i for i, o in enumerate(self.options) if o[1]), -1))
        for i, (text, correct) in enumerate(self.options):
            row = ctk.CTkFrame(self.area, fg_color="transparent")
            row.pack(fill="x", pady=3)
            common = dict(text=OPTION_LETTERS[i], width=52, font=t.font(13, True), text_color=t.TEXT,
                          fg_color=t.BLUE, hover_color=t.BLUE_HOVER, border_color=t.MUTED)
            if self.type == SINGLE:
                mark = ctk.CTkRadioButton(row, variable=self.choice, value=i, radiobutton_width=20,
                                          radiobutton_height=20, **common)
            else:
                mark = ctk.CTkCheckBox(row, checkbox_width=20, checkbox_height=20, corner_radius=4, **common)
                if correct:
                    mark.select()
            mark.pack(side="left")
            field = entry(row, "Текст варианта")
            if text:
                field.insert(0, text)
            field.pack(side="left", fill="x", expand=True, padx=(4, 8))
            remove = button(row, "", lambda n=i: self._remove_option(n), "ghost", "delete", 36)
            remove.pack(side="right")
            if len(self.options) <= 2:
                remove.configure(state="disabled")
            self.rows.append((mark, field))
        if len(self.options) < len(OPTION_LETTERS):
            button(self.area, "Добавить вариант", self._add_option, "ghost", "add").pack(anchor="w", pady=8)

    def _collect(self) -> None:
        """Запоминает введённое перед перестроением полей."""
        if self.rows:
            self.options = [[field.get(), self.choice.get() == i if self.type == SINGLE else bool(mark.get())]
                            for i, (mark, field) in enumerate(self.rows)]
        if self.reference_box:
            self.reference = self.reference_box.get("1.0", "end").strip()
        if self.criteria_box:
            self.criteria = self.criteria_box.get("1.0", "end").strip()

    def _add_option(self) -> None:
        self._collect()
        self.options.append(["", False])
        self._build_area()

    def _remove_option(self, index: int) -> None:
        self._collect()
        del self.options[index]
        self._build_area()

    def save(self) -> None:
        self._collect()
        try:
            points = float(self.points.get().strip().replace(",", "."))
        except ValueError:
            return self.fail("Балл должен быть числом, например 1 или 2,5.")
        q = Question(self.type, self.text.get("1.0", "end").strip(), points,
                     [AnswerOption(text.strip(), correct) for text, correct in self.options]
                     if self.type in (SINGLE, MULTIPLE) else [],
                     self.reference, self.criteria if self.type == EXTENDED else "",
                     self.question.position, self.question.id)
        try:
            self.result = self.app.tests.save_question(self.test_id, q)
        except ValueError as exc:
            return self.fail(str(exc))
        self.destroy()
