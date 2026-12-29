"""Графики Matplotlib, встроенные в окно приложения."""
import textwrap

import customtkinter as ctk
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure
from matplotlib.ticker import MaxNLocator

from ui import theme as t


class Chart(ctk.CTkFrame):
    """Область для графика. Методы draw_* перерисовывают её по новым данным."""

    def __init__(self, master, height: int = 220):
        super().__init__(master, fg_color="transparent", height=height)
        self.pack_propagate(False)
        self.scale = self._get_widget_scaling()
        self.figure = Figure(figsize=(4, 2), dpi=96 * self.scale, layout="constrained")
        self.canvas = FigureCanvasTkAgg(self.figure, self)
        self.canvas.get_tk_widget().configure(highlightthickness=0, borderwidth=0)
        self.canvas.get_tk_widget().pack(fill="both", expand=True)

    def _axes(self):
        background, muted = t.pick(t.CARD), t.pick(t.MUTED)
        self.figure.clear()
        self.figure.set_facecolor(background)
        self.canvas.get_tk_widget().configure(background=background)
        ax = self.figure.add_subplot()
        ax.set_facecolor(background)
        ax.tick_params(colors=muted, labelsize=8.5, length=0, pad=6)
        for side, spine in ax.spines.items():
            spine.set_visible(side == "bottom")
            spine.set_color(t.pick(t.BORDER))
        for lbl in ax.get_xticklabels() + ax.get_yticklabels():
            lbl.set_family(t.FAMILY)
        return ax

    def _finish(self, ax) -> None:
        for lbl in ax.get_xticklabels() + ax.get_yticklabels():
            lbl.set_family(t.FAMILY)
        self.canvas.draw_idle()

    def _text(self, ax, x, y, text, **kw):
        ax.annotate(text, (x, y), textcoords="offset points", color=t.pick(t.TEXT), fontsize=9,
                    family=t.FAMILY, **kw)

    def draw_empty(self, message: str) -> None:
        ax = self._axes()
        ax.axis("off")
        ax.text(0.5, 0.5, message, ha="center", va="center", color=t.pick(t.MUTED), fontsize=9.5,
                family=t.FAMILY, transform=ax.transAxes)
        self.canvas.draw_idle()

    def draw_dynamics(self, points) -> None:
        """Линия: средний процент по дням проверки."""
        if not points:
            return self.draw_empty("Здесь появится график после первой проверки")
        ax = self._axes()
        color = t.pick(t.BLUE)
        xs, ys = range(len(points)), [value for _, value in points]
        ax.plot(xs, ys, color=color, linewidth=2, marker="o", markersize=6,
                markeredgecolor=t.pick(t.CARD), markeredgewidth=1.5, clip_on=False, zorder=3)
        ax.set_ylim(0, 108)
        ax.set_yticks([0, 25, 50, 75, 100], ["0", "25", "50", "75", "100%"])
        ax.set_xlim(-0.4, max(len(points) - 0.6, 0.4))
        step = max(1, -(-len(points) // 8))             # не больше восьми подписей
        ticks = list(xs)[::-1][::step][::-1]
        ax.set_xticks(ticks, [points[i][0].strftime("%d.%m") for i in ticks])
        ax.grid(axis="y", color=t.pick(t.BORDER), linewidth=0.8)
        falls = len(ys) > 1 and ys[-1] < ys[-2] and ys[-1] > 15      # подпись не должна лечь на линию
        self._text(ax, len(points) - 1, ys[-1], f"{ys[-1]:.0f}%", xytext=(0, -17 if falls else 9), ha="center")
        self._finish(ax)

    def draw_grades(self, counts: dict[int, int]) -> None:
        """Столбцы: сколько работ получили каждую оценку."""
        if not sum(counts.values()):
            return self.draw_empty("Нет проверенных работ")
        ax = self._axes()
        grades = list(counts)
        ax.bar(range(len(grades)), list(counts.values()), width=0.52, color=t.pick(t.BLUE), zorder=3)
        ax.set_xticks(range(len(grades)), [f"«{g}»" for g in grades])
        ax.yaxis.set_major_locator(MaxNLocator(integer=True, nbins=4))
        ax.set_yticklabels([])
        ax.set_ylim(0, max(counts.values()) * 1.2)
        for i, grade in enumerate(grades):
            self._text(ax, i, counts[grade], str(counts[grade]), xytext=(0, 4), ha="center")
        self._finish(ax)

    def draw_tests(self, rows: list[tuple[str, float, int]]) -> None:
        """Горизонтальные полосы: средний процент по каждому тесту."""
        if not rows:
            return self.draw_empty("Нет проверенных работ")
        ax = self._axes()
        rows = rows[:6][::-1]
        ax.barh(range(len(rows)), [r[1] for r in rows], height=min(0.5, 0.16 * len(rows)),
                color=t.pick(t.BLUE), zorder=3)
        names = ["\n".join(textwrap.wrap(r[0], 24)[:2]) for r in rows]
        ax.set_yticks(range(len(rows)), names)
        ax.set_xlim(0, 118)
        ax.set_ylim(-0.6, len(rows) - 0.4)
        ax.set_xticks([0, 50, 100], ["0", "50", "100%"])
        for i, (_, value, _) in enumerate(rows):
            self._text(ax, value, i, f"{value:.0f}%", xytext=(6, 0), va="center")
        self._finish(ax)
