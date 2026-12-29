"""Бланк теста для печати: документ Word с местом для ответов. Правильных ответов в нём нет."""
import math
import re
from pathlib import Path

from docx import Document
from docx.enum.text import WD_TAB_ALIGNMENT, WD_TAB_LEADER
from docx.oxml.ns import qn
from docx.shared import Cm, Pt

from database.models import EXTENDED, MULTIPLE, OPTION_LETTERS, SHORT, SINGLE, Question, Test
from modules.answer_checker import fmt

WIDTH, HEIGHT = 17.4, 26.7          # см: рабочая область листа А4
LINE_CHARS = 88                     # столько знаков шрифта 12 пт помещается в строку
LONG_ANSWER_LINES = 4


class PrintError(Exception):
    """Бланк не удалось сохранить."""


def save_sheet(test: Test, path: str | Path) -> Path:
    """Сохраняет бланк. Каждый вопрос целиком остаётся на одной странице."""
    path = Path(path)
    doc = Document()
    section = doc.sections[0]
    section.page_width, section.page_height = Cm(21), Cm(29.7)
    section.left_margin = section.right_margin = Cm(1.8)
    section.top_margin = section.bottom_margin = Cm(1.5)
    style = doc.styles["Normal"]
    style.font.name, style.font.size = "Times New Roman", Pt(12)
    style.element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), "Times New Roman")
    style.paragraph_format.space_after, style.paragraph_format.line_spacing = Pt(0), 1.0

    _line(doc, test.title, bold=True, size=15, after=6)
    _blank(doc, "ФИО:", [11.5], "Группа:", after=4)
    if any(q.type in (SINGLE, MULTIPLE) for q in test.questions):
        _line(doc, "В вопросах с вариантами впишите букву в строку «Ответ». Пишите разборчиво.", size=10, after=2)
    for q in test.questions:
        _question(doc, q)
    doc.core_properties.title, doc.core_properties.author = _clean(test.title), ""
    try:
        doc.save(path)
    except OSError as exc:
        raise PrintError("Не удалось сохранить бланк. Если файл открыт в Word, закройте его и повторите.") from exc
    return path


def estimate_pages(test: Test) -> int:
    """Примерное число страниц: программа проверяет одну фотографию, поэтому длинный бланк неудобен."""
    used, pages = 2.3, 1
    for q in test.questions:
        height = 0.35 + 0.49 * _lines(_heading(q))
        height += 0.49 * sum(_lines(line) for line in _options(q))
        height += 0.73 * (LONG_ANSWER_LINES if q.type == EXTENDED else 1)
        if used + height > HEIGHT:
            pages, used = pages + 1, 0.0
        used += height
    return pages


# ---------- части бланка ----------
def _question(doc, q: Question) -> None:
    _line(doc, _heading(q), bold=True, before=10, keep=True)
    for line in _options(q):
        _line(doc, line, keep=True, indent=0.6)
    _blank(doc, "Ответ:", [], before=7, keep=q.type == EXTENDED)
    if q.type == EXTENDED:
        for i in range(LONG_ANSWER_LINES - 1):
            _blank(doc, "", [], before=7, keep=i < LONG_ANSWER_LINES - 2)


def _heading(q: Question) -> str:
    several = "выберите несколько, " if q.type == MULTIPLE else ""
    return f"{q.position}. {q.text} ({several}{fmt(q.points)} б.)"


def _options(q: Question) -> list[str]:
    """Короткие варианты печатаются в одну строку, длинные — каждый со своей."""
    if q.type in (SHORT, EXTENDED):
        return []
    items = [f"{OPTION_LETTERS[i]}) {o.text}" for i, o in enumerate(q.options)]
    joined = "      ".join(items)
    return [joined] if len(joined) < LINE_CHARS - 6 and "\n" not in joined else items


def _lines(text: str) -> int:
    return sum(max(1, math.ceil(len(part) / LINE_CHARS)) for part in text.split("\n"))


def _clean(text: str) -> str:
    """Служебные символы нельзя записать в файл Word."""
    return re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", "", text)


def _line(doc, text: str, bold=False, size=0, before=0.0, after=0.0, keep=False, indent=0.0):
    p = doc.add_paragraph()
    run = p.add_run(_clean(text))
    run.bold = bold
    if size:
        run.font.size = Pt(size)
    fmt_ = p.paragraph_format
    fmt_.space_before, fmt_.space_after = Pt(before), Pt(after)
    fmt_.keep_with_next, fmt_.keep_together, fmt_.left_indent = keep, True, Cm(indent)
    return p


def _blank(doc, caption: str, stops: list[float], second: str = "", before=0.0, after=0.0, keep=False) -> None:
    """Подпись и линия для записи от руки до правого края."""
    p = _line(doc, f"{caption} \t" + (f" {second} \t" if second else ""), before=before, after=after, keep=keep)
    for stop in [*stops, WIDTH]:
        p.paragraph_format.tab_stops.add_tab_stop(Cm(stop), WD_TAB_ALIGNMENT.LEFT if stop != WIDTH
                                                  else WD_TAB_ALIGNMENT.RIGHT, WD_TAB_LEADER.LINES)
