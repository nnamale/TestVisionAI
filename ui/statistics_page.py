"""Раздел «Статистика»."""
import customtkinter as ctk

from ui import theme as t
from ui.charts import Chart
from ui.widgets import Card, Page, StatTile, option_menu

ALL_TESTS = "Все тесты"


class StatisticsPage(Page):
    def __init__(self, master, app):
        super().__init__(master, app, "Статистика", "Результаты всех проверенных работ")
        self.filter = option_menu(self.actions, [ALL_TESTS], lambda _: self.refresh(), 300)
        self.filter.set(ALL_TESTS)
        self.filter.pack()
        tiles = ctk.CTkFrame(self.body, fg_color="transparent")
        tiles.pack(fill="x")
        self.tiles = {}
        for i, (key, caption) in enumerate((("works", "Проверено работ"), ("average", "Средний процент"),
                                            ("average_grade", "Средняя оценка"),
                                            ("passed", "Успеваемость"))):
            tiles.columnconfigure(i, weight=1, uniform="tile")
            tile = StatTile(tiles, caption)
            tile.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else t.GAP, 0))
            self.tiles[key] = tile

        card = Card(self.body, "Динамика: средний процент по дням")
        card.pack(fill="both", expand=True, pady=t.GAP)
        self.dynamics = Chart(card, 180)
        self.dynamics.pack(fill="both", expand=True, padx=12, pady=(0, 10))
        row = ctk.CTkFrame(self.body, fg_color="transparent")
        row.pack(fill="both", expand=True)
        row.columnconfigure((0, 1), weight=1, uniform="half")
        row.rowconfigure(0, weight=1)
        left = Card(row, "Распределение оценок, работ")
        left.grid(row=0, column=0, sticky="nsew", padx=(0, t.GAP // 2))
        self.grades = Chart(left, 180)
        self.grades.pack(fill="both", expand=True, padx=12, pady=(0, 10))
        right = Card(row, "Средний процент по тестам")
        right.grid(row=0, column=1, sticky="nsew", padx=(t.GAP // 2, 0))
        self.by_test = Chart(right, 180)
        self.by_test.pack(fill="both", expand=True, padx=12, pady=(0, 10))

    def on_show(self) -> None:
        titles = [ALL_TESTS, *self.app.stats.test_titles()]
        self.filter.configure(values=titles)
        if self.filter.get() not in titles:
            self.filter.set(ALL_TESTS)
        self.refresh()

    def refresh(self) -> None:
        test = "" if self.filter.get() == ALL_TESTS else self.filter.get()
        stats = self.app.stats
        s = stats.summary(test)
        empty = not s["works"]
        self.tiles["works"].set(str(s["works"]))
        self.tiles["average"].set("—" if empty else f"{s['average']:.1f}%".replace(".", ","))
        self.tiles["average_grade"].set("—" if empty else f"{s['average_grade']:.2f}".replace(".", ","))
        self.tiles["passed"].set("—" if empty else f"{s['passed']:.0f}%", "" if empty else "работ с оценкой «3» и выше")
        self.dynamics.draw_dynamics(stats.dynamics(test))
        self.grades.draw_grades(stats.grade_distribution(test))
        self.by_test.draw_tests(stats.by_test())

    def on_theme(self) -> None:
        self.refresh()
