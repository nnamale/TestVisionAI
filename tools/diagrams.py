"""Рисует схемы для отчёта: архитектура, база данных, блок-схемы."""
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parent.parent / "assets" / "diagrams"
INK, LINE, BLUE, VIOLET, GREY = "#1B1F29", "#5A6478", "#E6EDFB", "#ECE6F8", "#F3F4F7"


def face(size, bold=False):
    return ImageFont.truetype(f"C:/Windows/Fonts/arial{'bd' if bold else ''}.ttf", size)


class Canvas:
    def __init__(self, w, h):
        self.img = Image.new("RGB", (w, h), "white")
        self.d = ImageDraw.Draw(self.img)

    def text(self, box, text, size=26, bold=False, align="center"):
        """Текст с переносом слов внутри прямоугольника."""
        x0, y0, x1, y1 = box
        f, lines = face(size, bold), []
        for part in text.split("\n"):
            line = ""
            for word in part.split():
                trial = f"{line} {word}".strip()
                if f.getlength(trial) > x1 - x0 - 20 and line:
                    lines.append(line)
                    line = word
                else:
                    line = trial
            lines.append(line)
        step = size * 1.28
        assert len(lines) * step <= y1 - y0 + 4, f"текст не помещается: {text}"
        y = (y0 + y1) / 2 - step * (len(lines) - 1) / 2
        for line in lines:
            if align == "center":
                self.d.text(((x0 + x1) / 2, y), line, font=f, fill=INK, anchor="mm")
            else:
                self.d.text((x0 + 14, y), line, font=f, fill=INK, anchor="lm")
            y += step

    def box(self, x, y, w, h, text, fill=BLUE, size=26, bold=False, shape="rect"):
        r = (x, y, x + w, y + h)
        if shape == "rect":
            self.d.rounded_rectangle(r, 8, fill=fill, outline=LINE, width=3)
        elif shape == "oval":
            self.d.rounded_rectangle(r, h // 2, fill=fill, outline=LINE, width=3)
        elif shape == "diamond":
            pts = [(x + w / 2, y), (x + w, y + h / 2), (x + w / 2, y + h), (x, y + h / 2)]
            self.d.polygon(pts, fill=fill, outline=LINE, width=3)
            r = (x + w * .17, y + h * .16, x + w * .83, y + h * .84)
        elif shape == "io":
            s = 28
            self.d.polygon([(x + s, y), (x + w, y), (x + w - s, y + h), (x, y + h)], fill=fill, outline=LINE, width=3)
            r = (x + s, y, x + w - s, y + h)
        self.text(r, text, size, bold)

    def arrow(self, *pts, label="", at=None, both=False):
        self.d.line(pts, fill=LINE, width=4, joint="curve")
        ends = [(pts[-2], pts[-1])] + ([(pts[1], pts[0])] if both else [])
        for (x0, y0), (x1, y1) in ends:
            a = math.atan2(y1 - y0, x1 - x0)
            self.d.polygon([(x1, y1)] + [(x1 - 20 * math.cos(a + s), y1 - 20 * math.sin(a + s)) for s in (.42, -.42)],
                           fill=LINE)
        if label:
            self.d.text(at, label, font=face(24), fill=INK, anchor="mm")

    def save(self, name):
        OUT.mkdir(parents=True, exist_ok=True)
        self.img.save(OUT / f"{name}.png", dpi=(200, 200))


def architecture():
    c = Canvas(1500, 1080)

    def layer(y, h, title):
        c.d.rounded_rectangle((20, y, 1480, y + h), 12, fill=GREY, outline="#C9CED8", width=2)
        c.text((30, y, 260, y + h), title, 26, True, "left")
    layer(20, 200, "Интерфейс\nпапка ui")
    layer(300, 300, "Логика\nпапка modules")
    layer(680, 160, "Доступ к данным\nпапка database")
    for i, t in enumerate(("Главная", "Тесты", "Проверка работ", "Результаты", "Статистика", "Настройки")):
        c.box(280 + i * 197, 45, 182, 90, t, "white", 23)
    c.box(280, 150, 1167, 52, "app.py — окно и навигация, worker.py — фоновые потоки", "white", 23)
    names = ["test_manager.py\nтесты и вопросы", "test_import.py\nтест из кода", "test_printer.py\nбланк для печати",
             "image_processor.py\nобработка фото", "answer_checker.py\nпроверка и баллы",
             "result_manager.py\nистория работ", "statistics.py\nпоказатели", "settings_manager.py\nнастройки и ключ"]
    for i, t in enumerate(names):
        c.box(280 + (i % 4) * 296, 320 + (i // 4) * 95, 279, 80, t, BLUE, 23)
    c.box(280, 510, 1167, 72, "ai_service.py — распознавание фото и оценка открытых ответов", VIOLET, 24)
    c.box(280, 700, 560, 120, "db.py — соединения и транзакции\ninit_db.py — создание таблиц\nmodels.py — модели данных", "white", 23)
    c.box(280, 930, 375, 110, "SQLite\ndata/testvision.db", "white", 25, True)
    c.box(676, 930, 375, 110, "Файлы\nфотографии и .env", "white", 25, True)
    c.box(1072, 930, 375, 110, "API нейросети\nGemini или Groq", VIOLET, 25, True)
    c.arrow((740, 220), (740, 300), both=True)
    c.arrow((467, 600), (467, 700), both=True)
    c.arrow((467, 820), (467, 930), both=True)
    c.arrow((945, 600), (945, 930), both=True)
    c.arrow((1380, 582), (1380, 930), both=True, label="HTTPS", at=(1310, 890))
    c.save("architecture")


def database():
    c = Canvas(1640, 1330)

    def table(x, y, w, name, fields):
        c.d.rectangle((x, y, x + w, y + 46), fill="#2F62D0", outline=LINE, width=2)
        c.d.text((x + 14, y + 23), name, font=face(25, True), fill="white", anchor="lm")
        h = 46 + len(fields) * 33 + 10
        c.d.rectangle((x, y + 46, x + w, y + h), fill="white", outline=LINE, width=2)
        for i, f in enumerate(fields):
            key = f.split()[0] in ("PK", "FK")
            c.d.text((x + 14, y + 67 + i * 33), f, font=face(22, key), fill=INK, anchor="lm")
        return h
    table(30, 30, 430, "tests", ["PK id", "title", "subject", "description", "created_at", "updated_at"])
    table(605, 30, 430, "questions", ["PK id", "FK test_id", "position", "type", "text", "points",
                                      "reference_answer", "criteria"])
    table(1180, 30, 430, "answer_options", ["PK id", "FK question_id", "position", "text", "is_correct"])
    table(30, 520, 430, "student_submissions", ["PK id", "FK test_id", "test_title", "student_name", "group_name",
                                                "image_path", "ai_model", "is_demo", "created_at"])
    table(605, 520, 430, "submission_answers", [
        "PK id", "FK submission_id", "FK question_id", "position, question_type", "question_text",
        "correct_answer", "recognized_text", "answer_text", "confidence, legible", "edited", "points, max_points",
        "status, method", "explanation", "needs_review"])
    table(30, 960, 430, "results", ["PK id", "FK submission_id (UNIQUE)", "total, correct, partial", "wrong, review",
                                    "score, max_score", "percent, grade", "checked_at"])
    table(1180, 960, 430, "settings", ["PK key", "value"])

    def link(pts, one, many):
        c.d.line(pts, fill=LINE, width=4)
        c.d.text(one, "1", font=face(26, True), fill=INK, anchor="mm")
        c.d.text(many[:2], many[2], font=face(26, True), fill=INK, anchor="mm")
    link((460, 95, 605, 95), (480, 75), (585, 75, "N"))
    link((1035, 95, 1180, 95), (1055, 75), (1160, 75, "N"))
    link((245, 284, 245, 520), (225, 305), (225, 500, "N"))
    link((820, 350, 820, 520), (800, 372), (800, 500, "N"))
    link((460, 640, 605, 640), (480, 620), (585, 620, "N"))
    link((245, 873, 245, 960), (225, 893), (225, 940, "1"))
    c.save("database")


def ai_flow():
    """Блок-схема: распознавание фотографии."""
    c = Canvas(1400, 1560)
    x, w = 330, 560
    mid = x + w // 2
    c.box(x, 20, w, 70, "Начало", GREY, shape="oval")
    c.box(x, 130, w, 90, "Выбор теста и фотографии", shape="io")
    c.box(x, 260, w, 140, "Файл PNG или JPEG,\nразмер до 15 МБ?", "white", shape="diamond")
    c.box(x, 440, w, 100, "OpenCV: поиск листа, исправление\nперспективы, удаление теней")
    c.box(x, 580, w, 90, "Кнопка «Распознать ответы»\nнажата пользователем", shape="io")
    c.box(x, 710, w, 120, "API-ключ задан?", "white", shape="diamond")
    c.box(x, 870, w, 100, "Запрос к нейросети: фото, вопросы\nбез ключа, схема JSON", VIOLET)
    c.box(x, 1010, w, 140, "Получен ответ\nпо схеме?", "white", shape="diamond")
    c.box(x, 1190, w, 100, "Проверка полей: номер, текст,\nразборчивость, уверенность")
    c.box(x, 1330, w, 90, "Ответы показаны\nпреподавателю для правки", shape="io")
    c.box(x, 1465, w, 70, "Проверка ответов", GREY, shape="oval")
    for a, b in ((90, 130), (220, 260), (400, 440), (540, 580), (670, 710), (830, 870), (970, 1010), (1150, 1190),
                 (1290, 1330), (1420, 1465)):
        c.arrow((mid, a), (mid, b))
    for y in (420, 850, 1170):
        c.d.text((mid + 32, y), "да", font=face(24), fill=INK, anchor="mm")
    c.box(1010, 280, 360, 100, "Сообщение\nо причине отказа", GREY)
    c.box(1010, 715, 360, 110, "Подсказка: настроить ключ\nили ввести ответы вручную", GREY, 24)
    c.box(1010, 1020, 360, 120, "Сообщение об ошибке,\nданные не создаются", GREY)
    for y in (330, 770, 1080):
        c.arrow((x + w, y), (1010, y), label="нет", at=(924, y - 20))
    c.d.line([(1190, 825), (1190, 925), (975, 925), (975, 1375)], fill=LINE, width=4)
    c.arrow((975, 1375), (x + w - 14, 1375))
    c.save("ai_flow")


def check_flow():
    """Блок-схема: проверка одного ответа."""
    c = Canvas(1560, 1420)
    x, w = 90, 520
    mid = x + w // 2
    c.box(x, 20, w, 70, "Ответ на вопрос", GREY, shape="oval")
    c.box(x, 130, w, 130, "Разборчив или\nисправлен вручную?", "white", shape="diamond")
    c.box(x, 310, w, 120, "Ответ пустой?", "white", shape="diamond")
    c.box(x, 480, w, 130, "Вопрос с вариантами?", "white", shape="diamond")
    c.box(x, 660, w, 130, "Краткий ответ совпал\nс ключом?", "white", shape="diamond")
    c.box(x, 840, w, 110, "ИИ: вердикт по каждому\nкритерию преподавателя", VIOLET)
    c.box(x, 1000, w, 130, "Получен полный\nвердикт?", "white", shape="diamond")
    c.box(x, 1180, w, 110, "Балл = доля выполненных\nкритериев × балл вопроса")
    right = [(140, 110, "На ручную проверку,\nбалл не выставлен", "нет", 195), (315, 110, "0 баллов: нет ответа", "да", 370),
             (485, 120, "Сравнение букв с ключом,\nполный или частичный балл", "да", 545),
             (665, 120, "Полный балл", "да", 725), (1005, 120, "На ручную проверку,\nпричина в пояснении", "нет", 1065)]
    for y, h, text, tag, line in right:
        c.box(790, y, 460, h, text, GREY if "ручную" in text or "0 баллов" in text else BLUE)
        c.arrow((x + w, line), (790, line), label=tag, at=(700, line - 20))
        c.d.line((1250, line, 1380, line), fill=LINE, width=4)
    for a, b, tag in ((90, 130, ""), (260, 310, "да"), (430, 480, "нет"), (610, 660, "нет"), (790, 840, "нет"),
                      (950, 1000, ""), (1130, 1180, "да")):
        c.arrow((mid, a), (mid, b))
        if tag:
            c.d.text((mid + 36, (a + b) / 2 - 4), tag, font=face(24), fill=INK, anchor="mm")
    c.box(790, 1175, 700, 120, "Уверенность ниже порога →\nотметка «проверить». Сохранение в SQLite")
    c.d.line((1380, 195, 1380, 1120), fill=LINE, width=4)
    c.arrow((1380, 1120), (1380, 1175))
    c.arrow((x + w, 1235), (790, 1235))
    c.box(960, 1335, 360, 70, "Конец", GREY, shape="oval")
    c.arrow((1140, 1295), (1140, 1335))
    c.save("check_flow")


def build():
    for draw in (architecture, database, ai_flow, check_flow):
        draw()


if __name__ == "__main__":
    build()
