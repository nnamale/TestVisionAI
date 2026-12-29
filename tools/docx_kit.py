"""Общие функции для сборки документов Word (python-docx)."""
import ast
import xml.etree.ElementTree as ET
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor
from dotenv import dotenv_values
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
SHOTS = ROOT / "assets" / "screenshots"
DIAGRAMS = ROOT / "assets" / "diagrams"
PERSONAL = dotenv_values(ROOT / "титул.txt")


def personal(key: str, blank: str) -> str:
    """Данные для титула из файла титул.txt. Пустое поле остаётся местом для заполнения."""
    return (PERSONAL.get(key) or "").strip() or f"[{blank}]"


def source(path: str, *names: str) -> str:
    """Возвращает исходный текст функций или методов прямо из файла проекта."""
    text = (ROOT / path).read_text(encoding="utf-8")
    found = {}
    for node in ast.walk(ast.parse(text)):
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
            found.setdefault(node.name, node)
    lines, parts = text.splitlines(), []
    for name in names:
        node = found[name]
        start = min([node.lineno, *(d.lineno for d in node.decorator_list)]) - 1
        block = lines[start:node.end_lineno]
        cut = len(block[0]) - len(block[0].lstrip())
        parts.append("\n".join(line[cut:] for line in block))
    return "\n\n".join(parts)


def test_stats() -> dict:
    """Итоги последнего прогона автотестов из протоколов pytest."""
    groups, total, live = {}, {"passed": 0, "skipped": 0, "failed": 0}, False
    for file in sorted((ROOT / "reports" / "tests").glob("*.xml")):
        for case in ET.parse(file).iter("testcase"):
            name = case.get("classname").split(".")[-1]
            state = ("skipped" if case.find("skipped") is not None else
                     "failed" if case.find("failure") is not None or case.find("error") is not None else "passed")
            groups.setdefault(name, {"passed": 0, "skipped": 0, "failed": 0})[state] += 1
            total[state] += 1
    # Запуски с настоящей нейросетью лежат отдельно: они тратят дневной лимит и зависят от сервиса.
    for file in (ROOT / "reports" / "tests" / "live").glob("*.xml"):
        live |= any(case.find("failure") is None and case.find("skipped") is None and case.find("error") is None
                    for case in ET.parse(file).iter("testcase"))
    return {"groups": groups, "total": total, "live": live}


class Doc:
    def __init__(self, size: float = 14, spacing: float = 1.5, indent: float = 1.25):
        self.doc = Document()
        self.size, self.spacing, self.indent = size, spacing, indent
        self.figures = self.tables = 0
        section = self.doc.sections[0]
        section.page_width, section.page_height = Cm(21), Cm(29.7)
        section.left_margin, section.right_margin = Cm(3), Cm(1.5)
        section.top_margin = section.bottom_margin = Cm(2)
        self.width = 16.5
        normal = self.doc.styles["Normal"]
        self._font(normal, size)
        fmt = normal.paragraph_format
        fmt.line_spacing, fmt.space_after, fmt.space_before = spacing, Pt(0), Pt(0)
        for level, points in ((1, size + 2), (2, size), (3, size)):
            style = self.doc.styles[f"Heading {level}"]
            self._font(style, points, True)
            style.font.color.rgb = RGBColor(0, 0, 0)
            style.font.italic = False
            pf = style.paragraph_format
            pf.space_before, pf.space_after = Pt(14 if level > 1 else 18), Pt(8)
            pf.keep_with_next, pf.line_spacing = True, 1.15
        for name in ("List Bullet", "List Number"):
            self._font(self.doc.styles[name], size)
        self._page_numbers(section)

    @staticmethod
    def _font(style, size, bold=False, name="Times New Roman"):
        style.font.name, style.font.size, style.font.bold = name, Pt(size), bold
        fonts = style.element.get_or_add_rPr().get_or_add_rFonts()
        for key in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
            fonts.set(qn(key), name)
        for key in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
            fonts.attrib.pop(qn(key), None)

    @staticmethod
    def _field(paragraph, code: str, hint: str = "") -> None:
        for kind, text in (("begin", None), (None, code), ("separate", None), ("text", hint), ("end", None)):
            run = paragraph.add_run()
            if kind == "text":
                run.text = hint
            elif kind is None:
                item = OxmlElement("w:instrText")
                item.set(qn("xml:space"), "preserve")
                item.text = text
                run._r.append(item)
            else:
                item = OxmlElement("w:fldChar")
                item.set(qn("w:fldCharType"), kind)
                run._r.append(item)

    def _page_numbers(self, section) -> None:
        section.different_first_page_header_footer = True      # титульный лист без номера
        p = section.footer.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        self._field(p, "PAGE")

    # ---------- текст ----------
    def h(self, text: str, level: int = 1, new_page: bool = False, center: bool = False) -> None:
        p = self.doc.add_heading(text, level)
        p.paragraph_format.page_break_before = new_page
        if center:
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER

    def p(self, text: str, align: str = "justify", indent: bool = True, bold: bool = False, size: float = 0,
          keep: bool = False, after: float = 0, mark: bool = False):
        p = self.doc.add_paragraph()
        p.alignment = {"justify": WD_ALIGN_PARAGRAPH.JUSTIFY, "center": WD_ALIGN_PARAGRAPH.CENTER,
                       "left": WD_ALIGN_PARAGRAPH.LEFT, "right": WD_ALIGN_PARAGRAPH.RIGHT}[align]
        if indent and self.indent:
            p.paragraph_format.first_line_indent = Cm(self.indent)
        p.paragraph_format.keep_with_next = keep
        p.paragraph_format.space_after = Pt(after)
        self._runs(p, text, bold, size, mark)
        return p

    @staticmethod
    def _runs(p, text, bold=False, size=0, mark=False) -> None:
        """Поддерживает **жирный** внутри текста."""
        for i, part in enumerate(text.split("**")):
            if part:
                run = p.add_run(part)
                run.bold = bold or i % 2 == 1 or None
                if size:
                    run.font.size = Pt(size)
                if mark:
                    run.font.highlight_color = 7

    def bullets(self, *items: str) -> None:
        for item in items:
            p = self.doc.add_paragraph(style="List Bullet")
            p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            self._runs(p, item)

    def steps(self, *items: str, align=WD_ALIGN_PARAGRAPH.JUSTIFY) -> None:
        """Нумерованный список; каждый новый список начинается с единицы."""
        numbering = self.doc.part.numbering_part.numbering_definitions._numbering
        base = self.doc.styles["List Number"].element.pPr.numPr.numId.val
        abstract = numbering.num_having_numId(base).abstractNumId.val
        num = numbering.add_num(abstract)
        num.add_lvlOverride(ilvl=0).add_startOverride(1)
        for item in items:
            p = self.doc.add_paragraph(style="List Number")
            p.alignment = align
            p.paragraph_format.left_indent, p.paragraph_format.first_line_indent = Cm(1.25), Cm(-0.9)
            pr = p._p.get_or_add_pPr().get_or_add_numPr()
            pr.get_or_add_ilvl().val = 0
            pr.get_or_add_numId().val = num.numId
            self._runs(p, item)

    def code(self, text: str, size: float = 9.5) -> None:
        lines = text.strip("\n").split("\n")
        size = max(7.5, min(size, int(445 / 0.55 / max(map(len, lines)) * 2) / 2))    # длинные строки не переносятся
        p = self.doc.add_paragraph()
        pf = p.paragraph_format
        pf.line_spacing, pf.space_before, pf.space_after = 1.0, Pt(6), Pt(10)
        pf.left_indent = Cm(0.2)
        shade = OxmlElement("w:shd")
        for key, value in (("w:val", "clear"), ("w:color", "auto"), ("w:fill", "F3F4F7")):
            shade.set(qn(key), value)
        p._p.get_or_add_pPr().append(shade)
        for i, line in enumerate(lines):
            run = p.add_run(line)
            run.font.name, run.font.size = "Consolas", Pt(size)
            run._r.get_or_add_rPr().get_or_add_rFonts().set(qn("w:cs"), "Consolas")
            if i < len(lines) - 1:
                run.add_break(WD_BREAK.LINE)

    def toc(self) -> None:
        self._field(self.doc.add_paragraph(), 'TOC \\o "1-2" \\h \\z \\u',
                    "Чтобы построить содержание, щёлкните здесь и нажмите F9.")

    def figure(self, path: Path, caption: str, width: float = 16.0, max_height: float = 20.0) -> None:
        with Image.open(path) as img:
            ratio = img.height / img.width
        width = min(width, max_height / ratio)
        p = self.doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before, p.paragraph_format.keep_with_next = Pt(8), True
        p.paragraph_format.line_spacing = 1.0
        picture = p.add_run().add_picture(str(path), width=Cm(width))
        picture._inline.docPr.set("descr", caption)
        self.figures += 1
        self.p(f"Рисунок {self.figures} – {caption}", "center", False, size=self.size - 2, after=10)

    def table(self, caption: str, head: list[str], rows: list[list[str]], widths: list[float],
              size: float = 11) -> None:
        if caption:
            self.tables += 1
            p = self.p(f"Таблица {self.tables} – {caption}", "left", False, size=self.size - 2, keep=True)
            p.paragraph_format.space_before = Pt(8)
        table = self.doc.add_table(rows=0, cols=len(head))
        table.style, table.alignment, table.autofit = "Table Grid", WD_TABLE_ALIGNMENT.CENTER, False
        for r, values in enumerate([head, *rows]):
            row = table.add_row()
            props = row._tr.get_or_add_trPr()
            props.append(OxmlElement("w:cantSplit"))
            if r == 0:
                props.append(OxmlElement("w:tblHeader"))
            for cell, value, width in zip(row.cells, values, widths):
                cell.width = Cm(width)
                p = cell.paragraphs[0]
                p.paragraph_format.line_spacing = 1.0
                p.paragraph_format.space_before = p.paragraph_format.space_after = Pt(2)
                p.paragraph_format.keep_with_next = r < len(rows)            # таблица не рвётся между страницами
                self._runs(p, str(value), r == 0, size)
                if r == 0:
                    shade = OxmlElement("w:shd")
                    for key, val in (("w:val", "clear"), ("w:color", "auto"), ("w:fill", "E6EDFB")):
                        shade.set(qn(key), val)
                    cell._tc.get_or_add_tcPr().append(shade)
        for column, width in zip(table.columns, widths):
            column.width = Cm(width)
        self.p("", indent=False).paragraph_format.line_spacing = Pt(8)      # небольшой отступ после таблицы

    def save(self, path: Path, title: str) -> None:
        self.doc.core_properties.title = title
        self.doc.core_properties.author = ""
        self.doc.core_properties.language = "ru-RU"
        path.parent.mkdir(parents=True, exist_ok=True)
        self.doc.save(path)
        print("Создан файл", path.name)
