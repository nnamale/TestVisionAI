"""Главная панель: показатели, график и последние проверки."""
from datetime import datetime

import customtkinter as ctk

from ui import theme as t
from ui.charts import Chart
from ui.widgets import Card, Page, StatTile, button, clear, label


def greeting(name: str) -> str:
    hour = datetime.now().hour
    text = ("Доброй ночи" if hour < 5 else "Доброе утро" if hour < 12 else
            "Добрый день" if hour < 18 else "Добрый вечер")
    return f"{text}, {name}" if name else text


class DashboardPage(Page):
    def __init__(self, master, app):
        super().__init__(master, app, "", "TestVision AI проверяет выполненные задания по фотографиям")
        button(self.actions, "Проверить работу", lambda: app.show("check"), icon="check").pack(side="right")
        button(self.actions, "Создать тест", lambda: app.show("tests", create=True), "ghost", "add").pack(
            side="right", padx=8)
        button(self.actions, "Открыть статистику", lambda: app.show("stats"), "ghost", "stats").pack(side="right")

        tiles = ctk.CTkFrame(self.body, fg_color="transparent")
        tiles.pack(fill="x")
        self.tiles = {}
        for i, (key, caption) in enumerate((("tests", "Создано тестов"), ("works", "Проверено работ"),
                                            ("average", "Средний результат"), ("review", "Требуют внимания"))):
            tiles.columnconfigure(i, weight=1, uniform="tile")
            tile = StatTile(tiles, caption)
            tile.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else t.GAP, 0))
            self.tiles[key] = tile

        row = ctk.CTkFrame(self.body, fg_color="transparent")
        row.pack(fill="both", expand=True, pady=(t.GAP, 0))
        row.columnconfigure((0, 1), weight=1, uniform="half")
        row.rowconfigure(0, weight=1)
        chart_card = Card(row, "Средний результат по дням")
        chart_card.grid(row=0, column=0, sticky="nsew", padx=(0, t.GAP // 2))
        self.chart = Chart(chart_card)
        self.chart.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        recent_card = Card(row, "Последние проверки")
        recent_card.grid(row=0, column=1, sticky="nsew", padx=(t.GAP // 2, 0))
        self.recent = ctk.CTkFrame(recent_card, fg_color="transparent")
        self.recent.pack(fill="both", expand=True, padx=8, pady=(0, 8))

    def on_show(self) -> None:
        stats = self.app.stats.summary()
        self.title_label.configure(text=greeting(self.app.settings.get("teacher_name")))
        tests = self.app.tests.list_tests()
        self.tiles["tests"].set(str(len(tests)), f"вопросов в них: {sum(x.question_count for x in tests)}")
        last = self.app.results.list_results(limit=1)
        self.tiles["works"].set(str(stats["works"]), "" if not last else "последняя " +
                                datetime.fromisoformat(last[0]["checked_at"]).strftime("%d.%m.%Y"))
        average = stats["average"]
        self.tiles["average"].set("—" if average is None else f"{average:.0f}%",
                                  "" if average is None else
                                  f"средняя оценка {stats['average_grade']:.1f}".replace(".", ","))
        self.tiles["review"].set(str(stats["review"]), "работ со спорными ответами",
                                 t.AMBER if stats["review"] else t.TEXT)
        self.chart.draw_dynamics(self.app.stats.dynamics())
        self._fill_recent()

    def _fill_recent(self) -> None:
        clear(self.recent)
        rows = self.app.results.list_results(limit=7)
        if not rows:
            label(self.recent, "Проверенных работ пока нет. Нажмите «Проверить работу».",
                  color=t.MUTED).pack(anchor="w", padx=10, pady=10)
        for row in rows:
            self._recent_row(row)

    def _recent_row(self, row: dict) -> None:
        line = ctk.CTkFrame(self.recent, fg_color="transparent", corner_radius=6)
        line.pack(fill="x", pady=1)
        line.columnconfigure(0, weight=1)
        date = datetime.fromisoformat(row["checked_at"]).strftime("%d.%m.%Y")
        name = label(line, row["student_name"], bold=True, height=20)
        name.grid(row=0, column=0, sticky="w", padx=10, pady=(5, 0))
        note = label(line, f"{row['test_title']} · {date}", 12, t.MUTED, height=18)
        note.grid(row=1, column=0, sticky="w", padx=10, pady=(0, 5))
        percent = label(line, f"{row['percent']:.0f}%", 13, t.MUTED)
        percent.grid(row=0, column=1, rowspan=2, padx=10)
        grade = label(line, str(row["grade"]), 18, t.grade_color(row["grade"]), bold=True)
        grade.grid(row=0, column=2, rowspan=2, padx=(4, 14))
        for widget in (line, name, note, percent, grade):
            widget.bind("<Button-1>", lambda e, i=row["id"]: self.app.show("results", open_id=i))
            widget.bind("<Enter>", lambda e: line.configure(fg_color=t.HOVER))
            widget.bind("<Leave>", lambda e: line.configure(fg_color="transparent"))
            widget.configure(cursor="hand2")

    def on_theme(self) -> None:
        self.chart.draw_dynamics(self.app.stats.dynamics())
