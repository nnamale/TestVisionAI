"""Собирает презентацию к защите. Скриншоты и итоги тестов берутся из проекта.

Запуск:  .venv\\Scripts\\python.exe tools\\build_presentation.py
"""
import copy
import io

import cv2
import numpy as np
from lxml import etree
from PIL import Image, ImageDraw, ImageFont
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION
from pptx.enum.dml import MSO_THEME_COLOR as C
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.opc.constants import RELATIONSHIP_TYPE as RT
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

from docx_kit import ROOT, SHOTS, personal, test_stats

BG, CARD, INK, MUTED = C.BACKGROUND_1, C.BACKGROUND_2, C.TEXT_1, C.TEXT_2
BLUE, VIOLET, AMBER, GREEN, RED, EDGE = (C.ACCENT_1, C.ACCENT_2, C.ACCENT_3, C.ACCENT_4, C.ACCENT_5, C.ACCENT_6)
# Цвета совпадают со светлой темой приложения (ui/theme.py)
THEME = {"dk1": "1B1F29", "lt1": "F3F4F7", "dk2": "565E70", "lt2": "FFFFFF", "accent1": "2F62D0",
         "accent2": "6B4FBF", "accent3": "96610A", "accent4": "247A4B", "accent5": "B93A37", "accent6": "D3D8E2",
         "hlink": "2F62D0", "folHlink": "6B4FBF"}
FONT = "Segoe UI"
L, R, TOP = 0.6, 12.73, 1.55                 # поля и верх содержимого, дюймы

stats = test_stats()
real_ai = stats["live"] and (SHOTS / "11_recognition.png").exists() and (SHOTS / "12_ai_result.png").exists()
prs = Presentation()


# ---------- оформление файла ----------
def setup() -> None:
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    master = prs.slide_master
    part = master.part.part_related_by(RT.THEME)
    root = etree.fromstring(part.blob)
    ns = {"a": "http://schemas.openxmlformats.org/drawingml/2006/main"}
    for name, value in THEME.items():
        node = root.find(f".//a:clrScheme/a:{name}", ns)
        for child in list(node):
            node.remove(child)
        etree.SubElement(node, qn("a:srgbClr")).set("val", value)
    for node in root.findall(".//a:fontScheme/*/a:latin", ns):
        node.set("typeface", FONT)
    root.set("name", "TestVision AI")
    part._blob = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)
    for layout in list(prs.slide_layouts):
        if layout.name not in ("Title Slide", "Title Only"):
            prs.slide_layouts.remove(layout)
    for holder in [master, *prs.slide_layouts]:
        for shape in list(holder.placeholders):
            kind = shape.placeholder_format.type
            if "DATE" in str(kind) or "FOOTER" in str(kind) or "SLIDE_NUMBER" in str(kind):
                shape._element.getparent().remove(shape._element)
    title_layout, content = prs.slide_layouts.get_by_name("Title Slide"), prs.slide_layouts.get_by_name("Title Only")
    for holder, box, size, anchor in ((master, (L, 0.45, 12.13, 0.8), 32, MSO_ANCHOR.MIDDLE),
                                      (content, (L, 0.45, 12.13, 0.8), 32, MSO_ANCHOR.MIDDLE),
                                      (title_layout, (L, 1.6, 6.0, 2.5), 38, MSO_ANCHOR.BOTTOM)):
        place(holder.placeholders[0], *box)
        title = holder.placeholders[0]
        frame(title.text_frame, anchor)
        style = title._element.txBody.find(qn("a:lstStyle"))
        for child in list(style):
            style.remove(child)
        level = etree.SubElement(style, qn("a:lvl1pPr"))
        level.set("algn", "l")
        etree.SubElement(level, qn("a:defRPr"), sz=str(size * 100), b="1")
    sub = title_layout.placeholders[1]
    place(sub, L, 4.3, 6.0, 0.9)
    frame(sub.text_frame, MSO_ANCHOR.TOP)
    style = sub._element.txBody.find(qn("a:lstStyle"))
    for child in list(style):
        style.remove(child)
    level = etree.SubElement(style, qn("a:lvl1pPr"))
    level.set("algn", "l")
    level.set("marL", "0")
    level.set("indent", "0")
    etree.SubElement(level, qn("a:buNone"))
    run = etree.SubElement(level, qn("a:defRPr"), sz="1800")
    etree.SubElement(etree.SubElement(run, qn("a:solidFill")), qn("a:schemeClr")).set("val", "tx2")
    slide_number(content)


def slide_number(layout) -> None:
    """Номер слайда стоит на макете, поэтому появляется на всех слайдах сам."""
    helper = prs.slides.add_slide(layout)
    box = text(helper, 12.03, 6.98, 0.7, 0.3, "0", 11, MUTED, align=PP_ALIGN.RIGHT)
    run = box._element.txBody.find(".//" + qn("a:r"))
    field = etree.Element(qn("a:fld"), id="{B6F15528-21DE-4FAA-801E-634DDDAF4B2B}", type="slidenum")
    for child in list(run):
        field.append(child)
    run.getparent().replace(run, field)
    layout.shapes._spTree.append(copy.deepcopy(box._element))
    ids = prs.slides._sldIdLst
    prs.part.drop_rel(ids[0].rId)
    ids.remove(ids[0])


# ---------- элементы ----------
def place(shape, x, y, w, h) -> None:
    shape.left, shape.top, shape.width, shape.height = (Inches(v) for v in (x, y, w, h))


def frame(tf, anchor=MSO_ANCHOR.TOP, margin=0.0) -> None:
    tf.word_wrap, tf.vertical_anchor = True, anchor
    tf.margin_left = tf.margin_right = Inches(margin)
    tf.margin_top = tf.margin_bottom = Inches(margin / 2)


def write(tf, content, size, color=INK, bold=False, align=PP_ALIGN.LEFT, gap=0.0) -> None:
    """content: строка или список абзацев; **жирный** внутри строки."""
    for i, line in enumerate(content if isinstance(content, list) else [content]):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        if i:
            p.space_before = Pt(gap)
        for k, piece in enumerate(line.split("**")):
            if piece:
                run = p.add_run()
                run.text, run.font.size, run.font.bold = piece, Pt(size), bold or k % 2 == 1
                run.font.color.theme_color = color


def text(slide, x, y, w, h, content, size=16, color=INK, bold=False, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP,
         gap=0.0, font=None):
    box = slide.shapes.add_textbox(*(Inches(v) for v in (x, y, w, h)))
    frame(box.text_frame, anchor)
    write(box.text_frame, content, size, color, bold, align, gap)
    if font:
        for p in box.text_frame.paragraphs:
            for run in p.runs:
                run.font.name = font
    return box


def box(slide, x, y, w, h, content="", fill=CARD, edge=EDGE, size=14, color=INK, bold=False,
        align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE, radius=0.08, margin=0.1, name=""):
    shape = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, *(Inches(v) for v in (x, y, w, h)))
    shape.adjustments[0] = min(0.5, radius / min(w, h))
    shape.shadow.inherit = False
    shape.fill.solid()
    shape.fill.fore_color.theme_color = fill
    if edge is None:
        shape.line.fill.background()
    else:
        shape.line.color.theme_color, shape.line.width = edge, Pt(1)
    frame(shape.text_frame, anchor, margin)
    if fill in (BLUE, VIOLET) and color == INK:
        color = CARD                                # на цветной плашке текст белый
    if content:
        write(shape.text_frame, content, size, color, bold, align)
    if name:
        shape.name = name
    return shape


def arrow(slide, a, side_a, b, side_b, both=False, head=True):
    """Соединитель, привязанный к фигурам. Стороны: 0 верх, 1 слева, 2 низ, 3 справа."""
    line = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, 0, 0, 0, 0)
    line.begin_connect(a, side_a)
    line.end_connect(b, side_b)
    return ends(line, both, head)


def ends(line, both=True, head=True):
    """Цвет линии и стрелки на концах."""
    line.line.color.theme_color, line.line.width = MUTED, Pt(1.75)
    props = line.line._get_or_add_ln()
    if both:
        etree.SubElement(props, qn("a:headEnd")).set("type", "triangle")
    if head:
        etree.SubElement(props, qn("a:tailEnd")).set("type", "triangle")
    return line


def picture(slide, source, x, y, w, alt, h=None, crop=None):
    """Картинка с тонкой рамкой. crop – доли (слева, сверху, справа, снизу)."""
    pic = slide.shapes.add_picture(source if isinstance(source, io.BytesIO) else str(source), Inches(x), Inches(y),
                                   width=Inches(w))
    if crop:
        pic.crop_left, pic.crop_top, pic.crop_right, pic.crop_bottom = crop
    if h:
        pic.height = Inches(h)
    pic.line.color.theme_color, pic.line.width = EDGE, Pt(1)
    pic._element.nvPicPr.cNvPr.set("descr", alt)
    return pic


ICONS = {"home": 0xE80F, "tests": 0xE9D5, "camera": 0xE722, "history": 0xE81C, "stats": 0xE9D2, "settings": 0xE713,
         "edit": 0xE70F, "print": 0xE749, "code": 0xE943, "lock": 0xE72E, "check": 0xE73E, "warn": 0xE7BA, "globe": 0xE774}


def icon(slide, name, x, y, size=0.55, fill=BLUE):
    """Значок из шрифта Segoe MDL2 Assets, тот же набор, что и в приложении."""
    box(slide, x, y, size, size, fill=fill, edge=None, radius=0.1)
    img = Image.new("RGBA", (256, 256))
    glyph = ImageFont.truetype("C:/Windows/Fonts/segmdl2.ttf", 220)
    ImageDraw.Draw(img).text((128, 128), chr(ICONS[name]), font=glyph, fill="#FFFFFF", anchor="mm")
    data = io.BytesIO()
    img.save(data, "PNG")
    data.seek(0)
    k = size * 0.5
    pic = slide.shapes.add_picture(data, Inches(x + (size - k) / 2), Inches(y + (size - k) / 2), width=Inches(k))
    pic._element.nvPicPr.cNvPr.set("descr", "")


def slide(title: str, notes: str):
    s = prs.slides.add_slide(prs.slide_layouts.get_by_name("Title Only"))
    s.shapes.title.text = title
    s.notes_slide.notes_text_frame.text = notes
    return s


def photo_before_after() -> tuple[io.BytesIO, io.BytesIO]:
    """Учебная фотография до и после настоящей обработки модулем image_processor."""
    import sys
    sys.path.insert(0, str(ROOT))
    from modules import image_processor as ip
    raw = cv2.imdecode(np.fromfile(ROOT / "samples" / "работа_2_с_ошибками.jpg", np.uint8), cv2.IMREAD_COLOR)
    ready = ip.clean_background(ip.straighten(raw, ip.find_sheet(raw)))
    result = []
    for frame_ in (raw, ready):
        scale = 1100 / max(frame_.shape[:2])
        ok, data = cv2.imencode(".jpg", cv2.resize(frame_, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA),
                                [cv2.IMWRITE_JPEG_QUALITY, 90])
        result.append(io.BytesIO(data.tobytes()))
    return tuple(result)


def fit(data: io.BytesIO, h: float) -> float:
    """Ширина картинки при заданной высоте."""
    with Image.open(data) as img:
        width = h * img.width / img.height
    data.seek(0)
    return width


# ---------- слайды ----------
def s01_title():
    s = prs.slides.add_slide(prs.slide_layouts.get_by_name("Title Slide"))
    s.shapes.title.text = "Система автоматической проверки результатов тестирования"
    s.placeholders[1].text = "Курсовая работа. Приложение TestVision AI"
    text(s, L, 5.5, 6.0, 1.2, [
        f"Выполнил(а): {personal('ФИО_СТУДЕНТА', 'ФИО студента')}, группа {personal('ГРУППА', 'номер')}",
        f"Руководитель: {personal('ФИО_ПРЕПОДАВАТЕЛЯ', 'ФИО преподавателя')}",
        ", ".join((personal("КОЛЛЕДЖ", "колледж"), personal("ГОРОД", "город"), personal("ГОД", "год")))], 14, MUTED, gap=4)
    picture(s, SHOTS / ("12_ai_result.png" if real_ai else "06_result.png"), 7.15, 1.0, 6.183, "Результат проверки работы в приложении TestVision AI",
            h=5.5, crop=(0.17, 0, 0.17, 0.03))
    s.notes_slide.notes_text_frame.text = (
        "Здравствуйте. Тема моей курсовой работы — «Система автоматической проверки результатов тестирования». "
        "Я разработал(а) настольное приложение TestVision AI. Оно помогает подготовить письменный "
        "тест, распечатать бланк и проверить работы по фотографии. "
        "На слайде настоящий экран программы с результатом проверки.")


def s02_relevance(before):
    s = slide("Бумажные тесты приходится проверять вручную",
              "Письменные тесты по-прежнему распространены: не нужны компьютерный класс и учётные записи. Но проверять их "
              "долго и однообразно. Современные мультимодальные нейросети умеют читать текст с фотографии, поэтому часть "
              "работы можно передать программе. При этом нейросеть может ошибаться, и решение должно остаться за "
              "преподавателем. На фото учебный образец, он создан программно и имитирует снимок телефоном.")
    h = 5.2
    w = fit(before, h)
    picture(s, before, L, TOP, w, "Учебная фотография выполненной работы", h=h)
    x = L + w + 0.55
    items = (("edit", "Много механической работы", "Сверить ключ, прочитать ответы, сложить баллы", BLUE),
             ("warn", "Возможны ошибки", "Похожие ответы легко оценить по-разному", BLUE),
             ("camera", "Нейросети читают фото", "Рукописный лист можно не перепечатывать", VIOLET),
             ("check", "Последнее слово за человеком", "Любой ответ и балл можно исправить", BLUE))
    for i, (glyph, head, body, fill) in enumerate(items):
        y = TOP + 0.1 + i * 1.32
        icon(s, glyph, x, y, 0.7, fill)
        text(s, x + 0.95, y - 0.07, R - x - 0.95, 0.42, head, 20, bold=True)
        text(s, x + 0.95, y + 0.36, R - x - 0.95, 0.4, body, 16, MUTED)


def s03_goal():
    s = slide("Цель и задачи",
              "Цель — разработать приложение, которое помогает быстро подготовить тест, распознаёт ответы на фотографии и "
              "проверяет их по ключу и критериям преподавателя. Для этого я решил(а) шесть задач: от сравнения аналогов "
              "до тестирования. Объект исследования — процесс проверки письменных работ, предмет — методы и программные "
              "средства его автоматизации.")
    box(s, L, TOP, 4.3, 5.2, fill=BLUE, edge=None, radius=0.12)
    text(s, L + 0.35, TOP + 0.35, 3.6, 0.5, "Цель", 20, CARD, bold=True)
    text(s, L + 0.35, TOP + 1.0, 3.6, 3.9, "Разработать приложение, которое помогает подготовить тест, читает ответы с "
         "фотографии и проверяет их по ключу и критериям преподавателя", 24, CARD)
    tasks = ("Сравнить аналоги и выбрать технологии", "Спроектировать архитектуру и базу данных",
             "Создать тесты из кода и бланк для печати", "Подключить нейросеть для чтения фотографий",
             "Разработать алгоритм расчёта баллов", "Протестировать приложение и обработку ошибок")
    for i, task in enumerate(tasks):
        y = TOP + i * 0.88
        box(s, 5.3, y, 0.62, 0.62, str(i + 1), size=18, bold=True, margin=0)
        text(s, 6.2, y, R - 6.2, 0.62, task, 20, anchor=MSO_ANCHOR.MIDDLE)


def s04_features():
    s = slide("Возможности приложения",
              "В приложении шесть разделов, на слайде — главные возможности. Преподаватель вставляет код теста, проверяет "
              "ключ и печатает бланк. Заполненный лист он фотографирует, а программа читает ответы и показывает разбор. "
              "Любой балл можно исправить. Если интернета или ключа нет, ответы вводятся вручную, и вопросы с вариантами "
              "всё равно проверятся.")
    items = (("code", "Тест из кода", "Вопросы и ключ вставляются одним текстом", BLUE),
             ("print", "Бланк для печати", "Документ Word с местом для ответов, без ключа", BLUE),
             ("camera", "Проверка по фото", "Нейросеть читает лист, снятый на телефон", VIOLET),
             ("check", "Разбор и правка", "Объяснение каждого балла, балл можно изменить", BLUE),
             ("history", "История и статистика", "Поиск работ, графики, средний результат", BLUE),
             ("lock", "Работа без нейросети", "Ответы вводятся вручную, ключ сверяется локально", BLUE))
    for i, (glyph, head, body, fill) in enumerate(items):
        x, y = L + (i % 3) * 4.11, TOP + (i // 3) * 2.68
        box(s, x, y, 3.9, 2.48)
        icon(s, glyph, x + 0.28, y + 0.28, 0.6, fill)
        text(s, x + 0.28, y + 1.03, 3.4, 0.4, head, 18, bold=True)
        text(s, x + 0.28, y + 1.45, 3.4, 0.9, body, 15, MUTED)


def s05_code():
    s = slide("Тест вставляется готовым кодом",
              "Набирать вопросы вручную долго. Поэтому в программе есть окно «Тест из кода». Преподаватель пишет тему, "
              "копирует готовый запрос и отправляет его любой нейросети. Полученный код в формате JSON он вставляет в окно. "
              "Затем программа показывает вопросы и правильные ответы. Этот шаг важен: нейросеть могла ошибиться в ключе, "
              "поэтому его подтверждает преподаватель. Если правильного ответа нет среди вариантов, тест не создаётся, а "
              "программа называет номер вопроса с ошибкой.")
    w, h = 5.3, 5.3 * 825 / 950
    for x, name, caption in ((L, "13_import_code", "1. Вставить код"),
                             (R - w, "14_import_preview", "2. Проверить вопросы и ключ")):
        picture(s, SHOTS / f"{name}.png", x, TOP, w, caption, h=h)
        text(s, x, TOP + h + 0.1, w, 0.4, caption, 18, bold=True)
    mark = s.shapes.add_shape(MSO_SHAPE.RIGHT_ARROW, Inches(6.415), Inches(TOP + h / 2 - 0.25), Inches(0.5), Inches(0.44))
    mark.fill.solid()
    mark.fill.fore_color.theme_color = BLUE
    mark.line.fill.background()


def s06_sheet():
    s = slide("Бланк печатается сразу",
              "Когда тест создан, кнопка «Бланк для печати» сохраняет документ Word. В нём есть место для фамилии, вопросы, "
              "варианты и строки для ответов. Правильных ответов в бланке нет. Проверяется одна фотография, поэтому о "
              "длинном бланке программа предупреждает. Бланк не обязателен: можно сфотографировать обычный лист с номерами "
              "ответов, я проверял(а) это на тетрадном листе.")
    h = 5.3
    with Image.open(SHOTS / "15_sheet.png") as img:
        w = h * img.width / img.height
    picture(s, SHOTS / "15_sheet.png", L, TOP, w, "Бланк теста для печати", h=h)
    x = L + w + 0.7
    items = (("print", "Обычный документ Word", "Его можно распечатать или поправить"),
             ("lock", "Правильных ответов нет", "Ключ остаётся только в программе"),
             ("warn", "Один лист — одна фотография", "О длинном бланке программа предупредит"),
             ("edit", "Подходит и тетрадный лист", "Достаточно номеров вопросов и ответов"))
    for i, (glyph, head, body) in enumerate(items):
        y = TOP + 0.1 + i * 1.32
        icon(s, glyph, x, y, 0.7)
        text(s, x + 0.95, y - 0.07, R - x - 0.95, 0.42, head, 20, bold=True)
        text(s, x + 0.95, y + 0.36, R - x - 0.95, 0.4, body, 16, MUTED)


def s07_technologies():
    s = slide("Технологии",
              "Основной язык — Python 3.12. CustomTkinter отвечает за окно, SQLite хранит данные в одном файле и не требует "
              "сервера. OpenCV и Pillow готовят фотографию. Запросы к нейросети идут через библиотеку requests, ключ лежит "
              "в файле .env. Подключены два сервиса с бесплатным тарифом: Groq и Google Gemini, они переключаются в настройках. Pandas считает "
              "статистику, Matplotlib рисует графики, python-docx создаёт бланк, pytest запускает автотесты.")
    groups = (("Интерфейс", BLUE, (("Python 3.12", "язык проекта"), ("CustomTkinter", "окна и темы"),
                                   ("Matplotlib", "графики"))),
              ("Данные", BLUE, (("SQLite", "база в одном файле"), ("python-docx", "бланк в формате Word"),
                                ("Pandas", "расчёт статистики"))),
              ("Фото и ИИ", VIOLET, (("OpenCV, Pillow", "обработка снимка"), ("Groq API", "чтение и оценка"),
                                     ("Gemini API", "второй сервис"))))
    for i, (head, fill, rows) in enumerate(groups):
        x = L + i * 4.11
        box(s, x, TOP, 3.9, 0.65, head, fill=fill, edge=None, size=18, bold=True)
        for k, (name, role) in enumerate(rows):
            y = TOP + 0.85 + k * 1.32
            box(s, x, y, 3.9, 1.14)
            text(s, x + 0.28, y + 0.17, 3.4, 0.42, name, 20, bold=True)
            text(s, x + 0.28, y + 0.61, 3.4, 0.36, role, 15, MUTED)
    text(s, L, 6.62, 11, 0.3, "Все библиотеки бесплатные. Для запроса к нейросети нужен бесплатный API-ключ.", 14, MUTED)


def s08_architecture():
    s = slide("Архитектура: три слоя",
              "Программа разделена на три слоя. Интерфейс показывает данные и принимает команды. Логика проверяет ответы, "
              "обрабатывает фото и обращается к нейросети. Слой доступа к данным работает с SQLite. Логика не зависит от "
              "интерфейса, поэтому её можно тестировать без окна. Долгие операции идут в фоновом потоке.")
    for y, h, head, folder in ((TOP, 0.95, "Интерфейс", "ui"), (2.85, 2.12, "Логика", "modules"),
                               (5.25, 0.6, "Данные", "database")):
        text(s, L, y, 1.6, h, [f"**{head}**", folder], 16, anchor=MSO_ANCHOR.MIDDLE)
    x, w, pad = 2.4, R - 2.4, 0.18
    half = w / 2
    ui = box(s, x, TOP, w, 0.95, ["**Главная, Тесты, Проверка работ, Результаты, Статистика, Настройки**",
                                  "worker.py: фоновые потоки"], size=15)
    logic = box(s, x, 2.85, w, 2.12, fill=BG)
    names = ("test_manager\nтесты и вопросы", "test_import\nтест из кода", "test_printer\nбланк для печати",
             "image_processor\nобработка фото", "answer_checker\nпроверка и баллы", "result_manager\nистория работ",
             "statistics\nпоказатели", "settings_manager\nнастройки, ключ")
    k = (w - 2 * pad - 3 * 0.15) / 4
    for i, name in enumerate(names):
        box(s, x + pad + (i % 4) * (k + 0.15), 2.97 + (i // 4) * 0.7, k, 0.6, name.split("\n"), size=14, margin=0.04)
    box(s, x + pad, 4.37, w - 2 * pad, 0.48, "ai_service: чтение фото, оценка открытых ответов", fill=VIOLET, edge=None,
        size=14, bold=True, margin=0.04)
    left, right = x + w / 4 - 1.9, x + 3 * w / 4 - 1.9
    db = box(s, left, 5.25, 3.8, 0.6, "db.py: транзакции", size=14)
    sqlite = box(s, left, 6.2, 3.8, 0.6, "SQLite", size=16, bold=True)
    box(s, right, 6.2, 3.8, 0.6, "API: Groq или Gemini", fill=VIOLET, edge=None, size=16, bold=True)
    arrow(s, ui, 2, logic, 0, both=True)
    arrow(s, db, 2, sqlite, 0, both=True)
    for cx, y0, y1 in ((left + 1.9, 4.97, 5.25), (right + 1.9, 4.97, 6.2)):
        line = s.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(cx), Inches(y0), Inches(cx), Inches(y1))
        ends(line)
    text(s, right + 2.05, 5.4, 1.5, 0.35, "HTTPS", 14, MUTED)


def s09_database():
    s = slide("База данных: семь таблиц",
              "База состоит из семи таблиц. У теста много вопросов, у вопроса — варианты. Проверенная работа хранит ответы "
              "и один итог. Настройки лежат отдельно, а API-ключа в базе нет. При удалении теста результаты сохраняются, "
              "потому что работа хранит копии названия теста, вопросов и правильных ответов. Все изменения выполняются "
              "транзакциями: либо записывается всё, либо ничего.")

    def table(x, y, name, fields, w=3.3):
        head = box(s, x, y, w, 0.45, name, fill=BLUE, edge=None, size=14, bold=True, radius=0.04)
        body = box(s, x, y + 0.45, w, 0.17 + 0.29 * len(fields), fields, size=13, align=PP_ALIGN.LEFT, radius=0.02,
                   margin=0.15)
        return head, body
    tests = table(L, TOP, "tests", ["id", "title, subject", "description"])
    questions = table(L + 4.3, TOP, "questions", ["id, test_id", "type, text, points", "reference_answer, criteria"])
    options = table(L + 8.6, TOP, "answer_options", ["id, question_id", "text", "is_correct"], 3.53)
    works = table(L, 3.75, "student_submissions", ["id, test_id", "student_name, group_name", "image_path, ai_model"])
    answers = table(L + 4.3, 3.75, "submission_answers", ["id, submission_id, question_id", "recognized_text, answer_text",
                                                          "points, status, explanation"])
    results = table(L + 8.6, 3.75, "results", ["id, submission_id", "score, max_score", "percent, grade"], 3.53)
    for a, i, b, j in ((tests[1], 3, questions[1], 1), (questions[1], 3, options[1], 1), (tests[1], 2, works[0], 0),
                       (questions[1], 2, answers[0], 0), (works[1], 3, answers[1], 1)):
        arrow(s, a, i, b, j, head=False)
    low = 5.62                                      # итог связан с работой линией под таблицами
    for x0, y0, x1, y1 in ((2.25, 5.24, 2.25, low), (2.25, low, 10.965, low), (10.965, low, 10.965, 5.24)):
        line = s.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, *(Inches(v) for v in (x0, y0, x1, y1)))
        line.line.color.theme_color, line.line.width = MUTED, Pt(1.75)
    for x, y, t in ((3.95, 2.13, "1"), (4.63, 2.13, "N"), (8.25, 2.13, "1"), (8.93, 2.13, "N"), (2.32, 3.08, "1"),
                    (2.32, 3.43, "N"), (6.62, 3.08, "1"), (6.62, 3.43, "N"), (3.95, 4.33, "1"), (4.63, 4.33, "N"),
                    (2.32, 5.27, "1"), (11.04, 5.27, "1")):
        text(s, x, y, 0.25, 0.28, t, 13, MUTED, True)
    box(s, L, 6.1, 3.3, 0.6, "settings: key, value", size=14)
    text(s, L + 4.3, 6.1, 7.8, 0.6, "Настройки хранятся отдельно, API-ключ в базу не попадает", 16, MUTED,
         anchor=MSO_ANCHOR.MIDDLE)


def s10_ai():
    s = slide("Нейросеть читает, программа считает баллы",
              "Нейросеть используется дважды. Сначала она читает ответы: получает фото и вопросы, но не правильные ответы, "
              "поэтому не может подогнать прочитанное под ключ. Затем для открытых вопросов получает эталон и критерии "
              "преподавателя и по каждому критерию отвечает: выполнен, частично, не выполнен. Балл вычисляет обычный код "
              "на Python. Пример: критерии с весами 2 и 1, выполнен первый, вопрос стоит 3 балла. Две трети от трёх — это "
              "2 балла. При ошибке сервиса балл не ставится, ответ ждёт преподавателя.")
    col = 3.84
    heads = (("1. Чтение фотографии", VIOLET, "Получает", "фото и вопросы, без правильных ответов",
              "Возвращает", "текст, разборчивость, уверенность"),
             ("2. Оценка открытых ответов", VIOLET, "Получает", "ответ, эталон и критерии преподавателя",
              "Возвращает", "вердикт по каждому критерию"),
             ("3. Расчёт балла", BLUE, "Выполняет", "код на Python, без нейросети",
              "Формула", "выполненный вес / общий вес × балл"))
    cards = []
    for i, (head, fill, a, a2, b, b2) in enumerate(heads):
        x = L + i * (col + 0.305)
        cards.append(box(s, x, TOP, col, 3.15))
        box(s, x, TOP, col, 0.62, head, fill=fill, edge=None, size=17, bold=True)
        text(s, x + 0.25, TOP + 0.82, col - 0.5, 1.05, [a, f"**{a2}**"], 16, gap=2)
        text(s, x + 0.25, TOP + 1.98, col - 0.5, 1.05, [b, f"**{b2}**"], 16, gap=2)
    text(s, L, 4.98, 12.1, 0.4, "Пример: вопрос на 3 балла", 18, bold=True)
    parts = (("Критерий с весом 2", "выполнен", GREEN), ("Критерий с весом 1", "не выполнен", RED),
             ("Балл", "2 / 3 × 3 = 2", INK))
    for i, (a, b, color) in enumerate(parts):
        x = L + i * (col + 0.305)
        card = box(s, x, 5.5, col, 1.15)
        text(s, x + 0.25, 5.6, col - 0.5, 0.4, a, 15, MUTED)
        text(s, x + 0.25, 5.98, col - 0.5, 0.5, b, 20, color, True)


def s11_algorithm(before, after):
    s = slide("Алгоритм проверки фотографии",
              "Сначала программа проверяет формат и размер файла. OpenCV находит лист, выравнивает его и убирает тени — на "
              "слайде настоящий результат этой обработки. В интернет снимок уходит только после нажатия кнопки. Нейросеть "
              "возвращает ответы в виде JSON, преподаватель сверяет их с фото, затем программа считает баллы и сохраняет "
              "работу в SQLite.")
    h = 3.0
    w1, w2 = fit(before, h), fit(after, h)
    picture(s, before, L, TOP, w1, "Исходная фотография", h=h)
    picture(s, after, L + w1 + 0.7, TOP, w2, "Фотография после обработки", h=h)
    mark = s.shapes.add_shape(MSO_SHAPE.RIGHT_ARROW, Inches(L + w1 + 0.16), Inches(TOP + h / 2 - 0.17), Inches(0.38),
                              Inches(0.34))
    mark.fill.solid()
    mark.fill.fore_color.theme_color = BLUE
    mark.line.fill.background()
    x = L + w1 + w2 + 1.25
    text(s, x, TOP, R - x, 0.4, "Подготовка снимка", 20, bold=True)
    text(s, x, TOP + 0.6, R - x, 2.4, ["Найти контур листа", "Исправить перспективу", "Убрать тени и неровный свет",
                                       "Оценить резкость и яркость"], 18, gap=8)
    steps = (("Проверка файла", "PNG, JPEG до\u00a015\u00a0МБ", CARD), ("Обработка", "OpenCV и Pillow", CARD),
             ("Распознавание", "только по кнопке", VIOLET), ("Сверка", "правит преподаватель", CARD),
             ("Баллы", "ключ и критерии", CARD), ("Сохранение", "SQLite", CARD))
    w, previous = 1.82, None
    for i, (head, body, fill) in enumerate(steps):
        shape = box(s, L + i * (w + 0.242), 5.15, w, 1.5, fill=fill, edge=None if fill == VIOLET else EDGE)
        write(shape.text_frame, [f"**{head}**", body], 14, CARD if fill == VIOLET else INK, gap=4, align=PP_ALIGN.CENTER)
        if previous is not None:
            arrow(s, previous, 3, shape, 1)
        previous = shape


def s12_demo():
    s = slide("Демонстрация: от фотографии до оценки",
              "Здесь показана проверка учебных фотографий через сервис Groq. Выбираем тест, вводим студента, загружаем фото. Получаем ответы и нажимаем "
              "«Проверить работу». Открывается разбор: ответ студента, правильный ответ, балл и объяснение. "
              + ("" if real_ai else "На этих снимках API-ключ не задан, поэтому ответы введены вручную, а развёрнутые "
                 "вопросы ждут преподавателя и оценка отмечена как предварительная. ")
              + "Далее я покажу это в самой программе.")
    if real_ai:
        shots = (("04_photo", "1. Фото загружено и выровнено"), ("11_recognition", "2. Нейросеть прочитала ответы"),
                 ("12_ai_result", "3. Баллы с объяснением"))
    else:
        shots = (("04_photo", "1. Фото загружено и выровнено"), ("05_answers", "2. Ответы введены вручную"),
                 ("06_result", "3. Баллы с объяснением"))
    w = 6.75
    picture(s, SHOTS / f"{shots[2][0]}.png", R - w, TOP, w, shots[2][1])
    text(s, R - w, TOP + w * 0.606 + 0.1, w, 0.4, shots[2][1], 16, bold=True)
    small = 4.95
    h = 2.27                                       # нижняя часть экрана обрезана, чтобы текст читался
    cut = 1 - h / (small * 0.606 / 1)
    for i, (name, caption) in enumerate(shots[:2]):
        y = TOP + i * (h + 0.48)
        picture(s, SHOTS / f"{name}.png", L, y, small, caption, h=h, crop=(0, 0, 0, cut))
        text(s, L, y + h + 0.05, small, 0.35, caption, 16, bold=True)
    if not real_ai:
        text(s, R - w, TOP + w * 0.606 + 0.48, w, 0.4, "Пример без API-ключа: открытые вопросы ждут преподавателя", 14,
             AMBER)


def s13_testing():
    total = stats["total"]
    s = slide("Результаты тестирования",
              f"Приложение проверено автотестами на pytest: успешно {total['passed']}, с ошибкой {total['failed']}. На графике "
              "видно, что проверялось. Эти тесты работают без настоящей нейросети: её заменяет локальный сервер. Отдельно я "
              "проверил(а) настоящие нейросети. Две учебные работы Groq и Gemini прочитали одинаково: по 8 ответов из 8, баллы "
              "совпали. Через Gemini проверен ещё тетрадный лист, заполненный от руки: 10 из 10. Через Groq — снимок, где "
              "два ответа закрашены: один ушёл на ручную проверку, а второй программа не отметила, поэтому результат надо "
              "сверять с фото. Четырёх работ мало, чтобы судить о любом почерке. Иногда запуски прерывались из-за лимитов и "
              "перегрузки сервиса, но выдуманных баллов не было.")
    text(s, L, TOP + 0.05, 3.7, 1.25, str(total["passed"]), 80, GREEN, True, anchor=MSO_ANCHOR.MIDDLE)
    text(s, L, TOP + 1.4, 3.7, 0.4, "автотест пройден" if total["passed"] % 10 == 1 and total["passed"] % 100 != 11
         else "автотестов пройдено", 20)
    text(s, L, TOP + 2.0, 3.7, 0.4, f"С ошибкой: {total['failed']}", 18, MUTED)
    names = (("test_checker", "Расчёт баллов"), ("test_code_import", "Тест из кода, бланк"),
             ("test_ai_service", "Клиент нейросети"), ("test_database", "База и тесты"), ("test_images", "Обработка фото"),
             ("test_results", "История и статистика"), ("test_ui", "Окно приложения"))
    names = sorted(names, key=lambda n: stats["groups"][n[0]]["passed"])
    data = CategoryChartData()
    data.categories = [n[1] for n in names]
    data.add_series("Пройдено тестов", [stats["groups"][n[0]]["passed"] for n in names])
    graphic = s.shapes.add_chart(XL_CHART_TYPE.BAR_CLUSTERED, Inches(4.6), Inches(TOP), Inches(R - 4.6), Inches(3.95), data)
    graphic._element.nvGraphicFramePr.cNvPr.set("descr", "Количество пройденных тестов по частям программы")
    chart = graphic.chart
    chart.has_legend, chart.has_title = False, True
    chart.chart_title.text_frame.text = "Пройдено тестов по частям программы"
    run = chart.chart_title.text_frame.paragraphs[0].runs[0]
    run.font.size, run.font.bold, run.font.color.theme_color = Pt(16), True, INK
    run.font.name = FONT
    chart.font.size, chart.font.name = Pt(15), FONT
    chart.font.color.theme_color = INK
    chart.value_axis.visible = chart.value_axis.has_major_gridlines = False
    chart.category_axis.format.line.fill.background()
    plot = chart.plots[0]
    plot.gap_width, plot.has_data_labels = 60, True
    plot.data_labels.position, plot.data_labels.show_value = XL_LABEL_POSITION.OUTSIDE_END, True
    plot.series[0].format.fill.solid()
    plot.series[0].format.fill.fore_color.theme_color = BLUE
    note = ("Groq и Gemini одинаково прочитали две учебные работы: по 8 ответов из 8. Тетрадный лист, заполненный от руки, "
            "проверен через Gemini: 10 из 10")
    glyph, fill = "check", VIOLET
    box(s, L, 5.75, R - L, 1.0)
    icon(s, glyph, L + 0.22, 5.95, 0.6, fill)
    text(s, L + 1.1, 5.75, R - L - 1.4, 1.0, note, 17, anchor=MSO_ANCHOR.MIDDLE)


def s14_pros():
    s = slide("Преимущества и ограничения",
              "Главные преимущества: тест быстро создаётся и печатается, подходит обычный лист, балл всегда объяснён, данные хранятся на компьютере, а при ошибке "
              "сервиса программа ничего не выдумывает. Ограничения я тоже учитываю: нужен интернет и ключ, почерк может "
              "быть прочитан неверно, за раз проверяется один лист. На моих ключах Groq даёт 100 запросов в сутки, это "
              "около 50 работ с развёрнутыми ответами, а Gemini — 20 запросов, около 10 работ. На бесплатном тарифе Gemini данные могут "
              "использоваться для улучшения сервиса, поэтому фамилию на листе лучше закрывать.")
    columns = (("Преимущества", "check", BLUE, ("Тест создаётся из кода и печатается", "Подходит бланк или обычный лист",
                                                "Каждый балл объяснён, его можно исправить", "База и фото хранятся на компьютере",
                                                "Ошибка сервиса не создаёт ложный балл")),
               ("Ограничения", "warn", VIOLET, ("Для распознавания нужны интернет и ключ", "Точность зависит от почерка и снимка",
                                               "За один раз проверяется один лист", "В сутки 100 запросов Groq, 20 Gemini",
                                               "Снимок обрабатывает сторонний сервис")))
    w = 5.92
    for i, (head, glyph, fill, rows) in enumerate(columns):
        x = L + i * (w + 0.29)
        box(s, x, TOP, w, 5.2)
        icon(s, glyph, x + 0.35, TOP + 0.35, 0.65, fill)
        text(s, x + 1.25, TOP + 0.35, w - 1.5, 0.65, head, 22, bold=True, anchor=MSO_ANCHOR.MIDDLE)
        text(s, x + 0.35, TOP + 1.4, w - 0.7, 3.6, list(rows), 20, gap=20)


def s15_end():
    s = slide("Заключение",
              "Цель достигнута: приложение создаёт тест из кода, печатает бланк и проверяет работу по фотографии. Нейросеть помогает читать и сопоставлять "
              "ответы, но ключ, критерии и последнее слово остаются за преподавателем. Дальше можно добавить пакетную "
              "проверку группы, работы на нескольких листах и выгрузку в Excel. Спасибо за внимание, готов(а) ответить на "
              "вопросы.")
    text(s, L, TOP, 11.8, 1.0, "Разработано приложение, которое ведёт письменный тест от подготовки заданий до оценки с объяснением",
         24)
    facts = (("6", "разделов приложения"), ("4", "типа заданий"), ("7", "таблиц в базе"),
             (str(stats["total"]["passed"]), "автотест пройден" if stats["total"]["passed"] % 10 == 1 else "автотестов пройдено"))
    w = 2.85
    for i, (number, label) in enumerate(facts):
        x = L + i * (w + 0.243)
        box(s, x, 2.85, w, 1.75)
        text(s, x + 0.25, 2.95, w - 0.4, 0.95, number, 48, bold=True, anchor=MSO_ANCHOR.MIDDLE)
        text(s, x + 0.25, 3.95, w - 0.4, 0.4, label, 15, MUTED)
    text(s, L, 5.0, 6, 0.4, "Что можно развить", 18, bold=True)
    for i, item in enumerate(("Проверка целой группы", "Работы на нескольких листах", "Выгрузка ведомости в Excel")):
        box(s, L + i * 4.11, 5.5, 3.9, 0.7, item, size=16)
    text(s, L, 6.5, 8, 0.45, "Спасибо за внимание!", 20, bold=True)


setup()
raw, ready = photo_before_after()
s01_title()
s02_relevance(raw)
s03_goal()
s04_features()
s05_code()
s06_sheet()
s07_technologies()
s08_architecture()
s09_database()
s10_ai()
raw.seek(0)
s11_algorithm(raw, ready)
s12_demo()
s13_testing()
s14_pros()
s15_end()
prs.core_properties.title = "Система автоматической проверки результатов тестирования"
prs.core_properties.author = ""
prs.core_properties.language = "ru-RU"
target = ROOT / "presentations" / "Презентация_TestVision_AI.pptx"
target.parent.mkdir(exist_ok=True)
prs.save(target)
print("Создан файл", target.name, "слайдов:", len(prs.slides))
