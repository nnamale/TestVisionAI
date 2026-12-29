"""Раздел «Результаты»: история проверок и подробный разбор работы."""
from datetime import datetime

import customtkinter as ctk

from database.models import METHOD_TITLES, REVIEW, STATUS_TITLES
from modules.answer_checker import fmt
from modules.image_processor import open_stored
from ui import theme as t
from ui.checking_page import PhotoWindow
from ui.widgets import (Card, Dialog, Page, StatTile, Table, auto_wrap, button, clear, confirm, entry, label,
                        option_menu, scroll_area, set_enabled, show_error)
from ui.worker import run_in_background

ALL_TESTS = "Все тесты"
SUBTITLE = "История проверенных работ. Двойной щелчок открывает подробный разбор"


class ResultsPage(Page):
    def __init__(self, master, app):
        super().__init__(master, app, "Результаты", SUBTITLE)
        self.opened: int | None = None
        self.list_view = ctk.CTkFrame(self.body, fg_color="transparent")
        self.detail_view = ctk.CTkFrame(self.body, fg_color="transparent")
        self._build_list()

    # ---------- список ----------
    def _build_list(self) -> None:
        bar = ctk.CTkFrame(self.list_view, fg_color="transparent")
        bar.pack(fill="x", pady=(0, 12))
        self.search = entry(bar, "Поиск по ФИО или группе", 240)
        self.search.pack(side="left")
        self.search.bind("<KeyRelease>", lambda e: self.refresh())
        self.filter = option_menu(bar, [ALL_TESTS], lambda _: self.refresh(), 290)
        self.filter.set(ALL_TESTS)
        self.filter.pack(side="left", padx=10)
        self.only_review = ctk.CTkSwitch(bar, text="Требуют проверки", command=self.refresh, font=t.font(13),
                                         text_color=t.TEXT, progress_color=t.BLUE, fg_color=t.BORDER)
        self.only_review.pack(side="left", padx=6)
        self.delete_btn = button(bar, "Удалить", self.delete, "ghost", "delete")
        self.delete_btn.pack(side="right")
        self.open_btn = button(bar, "Открыть", self.open_selected, "ghost", "open")
        self.open_btn.pack(side="right", padx=8)
        self.table = Table(self.list_view, [
            ("Дата", 125, "w"), ("Студент", 190, "w"), ("Группа", 70, "w"), ("Тест", 270, "w"),
            ("Баллы", 85, "center"), ("Процент", 75, "center"), ("Оценка", 70, "center"),
            ("Состояние", 130, "w")], self.open_selected, self._update_buttons)
        self.table.pack(fill="both", expand=True)
        self.empty = label(self.list_view, "", 13, t.MUTED)

    def on_show(self, open_id: int | None = None) -> None:
        if open_id is not None:
            self.show_detail(open_id)
        else:
            self.show_list()

    def show_list(self) -> None:
        self.opened = None
        self.detail_view.pack_forget()
        self.title_label.configure(text="Результаты")
        self.subtitle_label.configure(text=SUBTITLE)
        clear(self.actions)
        titles = [ALL_TESTS, *self.app.stats.test_titles()]
        self.filter.configure(values=titles)
        if self.filter.get() not in titles:
            self.filter.set(ALL_TESTS)
        self.list_view.pack(fill="both", expand=True)
        self.refresh()

    def refresh(self) -> None:
        test = self.filter.get()
        rows = self.app.results.list_results(self.search.get(), "" if test == ALL_TESTS else test,
                                             bool(self.only_review.get()))
        self.table.fill([(str(r["id"]), (
            datetime.fromisoformat(r["checked_at"]).strftime("%d.%m.%Y %H:%M"), r["student_name"],
            r["group_name"], r["test_title"], f"{fmt(r['score'])} из {fmt(r['max_score'])}",
            f"{r['percent']:.0f}%", r["grade"],
            f"Проверить: {r['review']}" if r["review"] else "Демо" if r["is_demo"] else "Проверено"),
            "AMBER" if r["review"] else "") for r in rows])
        self.empty.pack_forget()
        if not rows:
            self.empty.configure(text="Ничего не найдено. Измените условия поиска или проверьте новую работу.")
            self.empty.pack(anchor="w", pady=10)
        self._update_buttons()

    def _update_buttons(self) -> None:
        for btn in (self.open_btn, self.delete_btn):
            set_enabled(btn, bool(self.table.selected()))

    def open_selected(self) -> None:
        if self.table.selected():
            self.show_detail(int(self.table.selected()))

    def delete(self) -> None:
        chosen = self.table.selected()
        if not chosen:
            return
        name = self.table.tree.item(chosen, "values")[1]
        if confirm(self, "Удалить результат?", f"Работа студента «{name}» и все её баллы будут удалены "
                                               "без возможности восстановления."):
            self.app.results.delete(int(chosen))
            self.refresh()

    # ---------- подробный разбор ----------
    def show_detail(self, submission_id: int) -> None:
        self.opened = submission_id
        row, answers = self.app.results.get_result(submission_id)
        self.list_view.pack_forget()
        date = datetime.fromisoformat(row["checked_at"]).strftime("%d.%m.%Y в %H:%M")
        group = f", {row['group_name']}" if row["group_name"] else ""
        self.title_label.configure(text=f"{row['student_name']}{group}")
        self.subtitle_label.configure(text=f"{row['test_title']} · проверено {date}"
                                           + (" · демонстрационная работа" if row["is_demo"] else ""))
        clear(self.actions)
        button(self.actions, "К списку", self.show_list, "ghost", "back").pack(side="right")
        if row["image_path"]:
            button(self.actions, "Фотография", lambda: self.show_photo(row["image_path"]), "ghost",
                   "image").pack(side="right", padx=8)
        if any(a.status == REVIEW and a.question_type in ("short", "extended") and a.answer_text
               for a in answers) and row["test_id"]:
            self.retry_btn = button(self.actions, "Повторить оценку ИИ", lambda: self.retry_ai(row), "ai")
            self.retry_btn.pack(side="right")

        clear(self.detail_view)
        self.detail_view.pack(fill="both", expand=True)
        tiles = ctk.CTkFrame(self.detail_view, fg_color="transparent")
        tiles.pack(fill="x", pady=(0, t.GAP))
        pending = sum(a.status == REVIEW for a in answers)
        data = [
            ("Оценка", str(row["grade"]), "предварительная" if pending else "итоговая", t.grade_color(row["grade"])),
            ("Баллы", f"{fmt(row['score'])} из {fmt(row['max_score'])}",
             f"{fmt(row['percent'])}% выполнения", t.TEXT),
            ("Вопросов", str(row["total"]), f"верно {row['correct']}, частично {row['partial']}", t.TEXT),
            ("Неверно", str(row["wrong"]), "включая пропущенные", t.TEXT),
            ("Проверить", str(row["review"]), f"без балла: {pending}" if pending else "спорных ответов",
             t.AMBER if row["review"] else t.TEXT)]
        for i, (caption, value, note, color) in enumerate(data):
            tiles.columnconfigure(i, weight=1, uniform="tile")
            tile = StatTile(tiles, caption)
            tile.set(value, note, color)
            tile.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 12, 0))
        area = scroll_area(self.detail_view)
        area.pack(fill="both", expand=True)
        for a in answers:
            self._answer_card(area, a)

    def _answer_card(self, area, a) -> None:
        card = Card(area)
        card.pack(fill="x", pady=(0, 10), padx=(0, 6))
        side = ctk.CTkFrame(card, fg_color="transparent")
        side.pack(side="right", anchor="n", padx=t.INNER, pady=14)
        label(side, f"{fmt(a.points)} из {fmt(a.max_points)}", 17, bold=True).pack(anchor="e")
        label(side, STATUS_TITLES[a.status], 13, t.status_color(a.status)).pack(anchor="e")
        button(side, "Изменить балл", lambda: self.edit_points(a), "ghost", height=30).pack(anchor="e", pady=(8, 0))
        if a.needs_review and a.status != REVIEW:
            button(side, "Балл верный", lambda: self.accept(a), "ghost", height=30).pack(anchor="e", pady=(6, 0))

        body = ctk.CTkFrame(card, fg_color="transparent")
        body.pack(side="left", fill="x", expand=True, padx=(t.INNER, 0), pady=14)
        auto_wrap(label(body, f"{a.position}. {a.question_text}", 14, bold=True), body, 10).pack(anchor="w")
        answer = a.answer_text or ("неразборчиво" if not a.legible else "нет ответа")
        lines = [("Ответ студента", answer, t.TEXT)]
        if a.edited and a.recognized_text and a.recognized_text.strip() != a.answer_text:
            lines.append(("Прочитал ИИ", a.recognized_text, t.MUTED))
        lines.append(("Правильный ответ", a.correct_answer, t.TEXT))
        grid = ctk.CTkFrame(body, fg_color="transparent")
        grid.pack(fill="x", pady=(6, 4))
        grid.columnconfigure(1, weight=1)
        for i, (caption, text, color) in enumerate(lines):
            label(grid, caption, 12, t.MUTED, width=130).grid(row=i, column=0, sticky="nw")
            auto_wrap(label(grid, text, 13, color), grid, 145).grid(row=i, column=1, sticky="w")
        auto_wrap(label(body, a.explanation, 13, t.AMBER if a.needs_review else t.TEXT), body, 10).pack(
            anchor="w", pady=(2, 2))
        note = METHOD_TITLES[a.method]
        if not a.edited and a.confidence < 1:
            note += f" · уверенность распознавания {a.confidence:.0%}"
        elif a.edited and a.recognized_text:
            note += " · текст исправлен преподавателем"
        label(body, note, 12, t.VIOLET_TEXT if a.method == "ai" else t.MUTED).pack(anchor="w")

    # ---------- действия ----------
    def edit_points(self, a) -> None:
        if PointsDialog(self, self.app, a).run():
            self.show_detail(self.opened)

    def accept(self, a) -> None:
        self.app.results.confirm_points(a.id)
        self.show_detail(self.opened)

    def show_photo(self, name: str) -> None:
        image = open_stored(name)
        if image is None:
            return show_error(self, "Файл фотографии не найден в папке данных. Результат проверки сохранён.")
        PhotoWindow(self, image)

    def retry_ai(self, row: dict) -> None:
        ai = self.app.ai()
        if not ai.has_key:
            return show_error(self, "API-ключ не задан. Добавьте его в разделе «Настройки» или выставьте "
                                    "балл вручную.", "ИИ не настроен")
        self.retry_btn.configure(text="ИИ оценивает…")
        set_enabled(self.retry_btn, False)
        sub_id = row["id"]

        def work(progress):
            return self.app.results.retry_ai(sub_id, self.app.tests.get_questions(row["test_id"]), ai)

        def finish(count):
            if self.opened == sub_id:
                self.show_detail(sub_id)
            if not count:
                show_error(self, "ИИ не смог оценить ответы. Причина указана в пояснении к каждому ответу.")

        def failed(exc):
            if self.opened == sub_id:
                self.show_detail(sub_id)
            show_error(self, str(exc))

        run_in_background(self, work, finish, failed)

    def on_theme(self) -> None:
        self.table.restyle()


class PointsDialog(Dialog):
    """Ручное выставление балла."""

    def __init__(self, master, app, answer):
        super().__init__(master, "Изменить балл")
        self.app, self.answer = app, answer
        label(self.content, f"Вопрос {answer.position}", 16, bold=True).pack(anchor="w")
        label(self.content, f"Балл от 0 до {fmt(answer.max_points)}", 12, t.MUTED).pack(anchor="w", pady=(8, 0))
        self.points = entry(self.content, width=120)
        self.points.insert(0, fmt(answer.points))
        self.points.pack(anchor="w")
        label(self.content, "Комментарий (необязательно)", 12, t.MUTED).pack(anchor="w", pady=(10, 0))
        self.comment = entry(self.content, "Например: допущена неточность в термине")
        self.comment.pack(fill="x")
        self.add_buttons("Сохранить", self.save)
        self.bind("<Return>", lambda e: self.save())

    def save(self) -> None:
        try:
            points = float(self.points.get().strip().replace(",", "."))
        except ValueError:
            return self.fail("Введите число, например 1 или 1,5.")
        try:
            self.result = self.app.results.set_points(self.answer.id, points, self.comment.get())
        except ValueError as exc:
            return self.fail(str(exc))
        self.destroy()
