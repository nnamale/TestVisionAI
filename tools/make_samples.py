"""Создаёт учебные «фотографии» работ для демонстрации распознавания.

Это не настоящие снимки: лист рисуется программно рукописным шрифтом Windows,
затем поворачивается, затемняется и зашумляется, как при съёмке телефоном.
Запуск:  .venv\\Scripts\\python.exe tools\\make_samples.py
"""
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import config  # noqa: E402

FONTS = Path("C:/Windows/Fonts")
INK, PRINT = (32, 44, 120), (40, 40, 44)
W, H = 1240, 1754                       # лист А4

WORKS = {
    "работа_1_аккуратная.jpg": {
        "student": "Морозов Андрей", "font": "segoepr.ttf", "blur": 0, "angle": 0.03, "seed": 1,
        "answers": ["Б", "В", "Б", "А, В", "def", "55",
                    ["Список можно изменять, например", "добавить элемент методом append.",
                     "Кортеж после создания менять нельзя."],
                    ["Чтобы обрабатывать ошибки.", "Программа не вылетает, а идёт дальше."]]},
    "работа_2_с_ошибками.jpg": {
        "student": "Никитина Софья", "font": "segoesc.ttf", "blur": 0.6, "angle": -0.05, "seed": 2,
        "answers": ["А", "В", "Г", "А, Б, В", "function", "55",
                    ["Кортеж нельзя менять, а список можно."],
                    ["Чтобы повторять код много раз."]]},
    "работа_3_неразборчивая.jpg": {
        "student": "Орлов Тимур", "font": "segoesc.ttf", "blur": 1.3, "angle": 0.06, "seed": 3,
        "smudge": {4, 7},
        "answers": ["Б", "В", "", "А", "def", "56",
                    ["В список можно добавлять элементы."],
                    ["Это обработка исключений."]]},
}


def draw_sheet(questions, work) -> Image.Image:
    rng = np.random.default_rng(work["seed"])
    sheet = Image.new("RGB", (W, H), (250, 249, 245))
    d = ImageDraw.Draw(sheet)
    bold, text = ImageFont.truetype(FONTS / "timesbd.ttf", 34), ImageFont.truetype(FONTS / "times.ttf", 27)
    hand = ImageFont.truetype(FONTS / work["font"], 32)
    d.text((90, 70), "Основы программирования на Python", font=bold, fill=PRINT)
    d.text((90, 128), "ФИО:", font=text, fill=PRINT)
    d.text((175, 112), work["student"], font=hand, fill=INK)
    d.text((760, 128), "Группа:", font=text, fill=PRINT)
    d.text((870, 112), "П-21", font=hand, fill=INK)
    y = 195
    for i, (q, answer) in enumerate(zip(questions, work["answers"]), 1):
        d.text((90, y), f"{i}. {q.text}", font=text, fill=PRINT)
        y += 40
        if q.options:
            d.text((120, y), "     ".join(f"{'АБВГД'[n]}) {o.text}" for n, o in enumerate(q.options)),
                   font=text, fill=PRINT)
            y += 40
        d.text((120, y + 10), "Ответ:", font=text, fill=PRINT)
        lines = answer if isinstance(answer, list) else [answer]
        for line in lines:
            shift = int(rng.integers(-4, 5))
            d.text((225 + shift, y - 4 + shift // 2), line, font=hand, fill=INK)
            d.line((215, y + 45, W - 90, y + 45), fill=(190, 190, 195), width=2)
            y += 58
        if i in work.get("smudge", ()):              # зачёркнутая и смазанная запись
            box = (215, y - 60, 215 + (150 if q.options else 560), y - 8)
            for _ in range(26):
                pts = [(int(rng.integers(box[0], box[2])), int(rng.integers(box[1], box[3]))) for _ in range(4)]
                d.line(pts, fill=INK, width=4)
            sheet.paste(sheet.crop(box).filter(ImageFilter.GaussianBlur(5)), box)
        y += 24
    return sheet


def photograph(sheet: Image.Image, work) -> np.ndarray:
    """Кладёт лист на «стол», добавляет наклон, тень, размытие и шум."""
    rng = np.random.default_rng(work["seed"])
    page = cv2.cvtColor(np.asarray(sheet), cv2.COLOR_RGB2BGR)
    out_w, out_h = 1500, 2000
    grain = cv2.GaussianBlur(rng.normal(0, 26, (out_h, out_w)).astype(np.float32), (0, 0), sigmaX=40, sigmaY=1.2)
    desk = np.clip(np.array([52, 74, 98], np.float32) + grain[..., None] * 3, 0, 255)
    k = work["angle"]
    dst = np.array([[120 + 900 * max(k, 0), 130], [1385, 130 + 900 * abs(k) * .6],
                    [1400 - 700 * abs(k), 1870], [100, 1880 - 500 * abs(k)]], np.float32)
    src = np.array([[0, 0], [W, 0], [W, H], [0, H]], np.float32)
    m = cv2.getPerspectiveTransform(src, dst)
    warped = cv2.warpPerspective(page, m, (out_w, out_h), flags=cv2.INTER_AREA).astype(np.float32)
    mask = cv2.warpPerspective(np.full((H, W), 255, np.uint8), m, (out_w, out_h)).astype(np.float32)[..., None] / 255
    photo = desk * (1 - mask) + warped * mask
    yy, xx = np.mgrid[0:out_h, 0:out_w]
    photo *= (1.0 - 0.38 * (xx / out_w * 0.6 + yy / out_h * 0.4))[..., None]      # тень к углу
    if work["blur"]:
        photo = cv2.GaussianBlur(photo, (0, 0), work["blur"])
    return np.clip(photo + rng.normal(0, 4, photo.shape), 0, 255).astype(np.uint8)


def main():
    from database.demo_data import python_test
    config.SAMPLES_DIR.mkdir(exist_ok=True)
    for name, work in WORKS.items():
        photo = photograph(draw_sheet(python_test(), work), work)
        ok, buf = cv2.imencode(".jpg", photo, [cv2.IMWRITE_JPEG_QUALITY, 90])
        assert ok
        (config.SAMPLES_DIR / name).write_bytes(buf.tobytes())
        print("Создан файл", name)


if __name__ == "__main__":
    main()
