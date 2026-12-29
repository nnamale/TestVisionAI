"""Снимает скриншоты настоящего окна приложения для отчёта и презентации.

Работает с отдельной базой во временной папке, рабочие данные не меняет.
Если в файле .env есть API-ключ, дополнительно снимает настоящее распознавание
учебной фотографии нейросетью (расходует три запроса).
Запуск:  .venv\\Scripts\\python.exe tools\\make_screenshots.py
"""
import ctypes
import os
import sys
import tempfile
import time
import tkinter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
TEMP = Path(tempfile.mkdtemp(prefix="testvision_")) / "data"
os.environ["TESTVISION_DATA_DIR"] = str(TEMP)
os.environ["TESTVISION_ENV_FILE"] = str(TEMP / ".env")

from dotenv import dotenv_values  # noqa: E402
from PIL import Image  # noqa: E402

import config  # noqa: E402
from database.db import Database  # noqa: E402
from database.init_db import init_database  # noqa: E402

OUT = ROOT / "assets" / "screenshots"


class BitmapInfo(ctypes.Structure):
    _fields_ = [("size", ctypes.c_uint32), ("width", ctypes.c_int32), ("height", ctypes.c_int32),
                ("planes", ctypes.c_uint16), ("bits", ctypes.c_uint16), ("compression", ctypes.c_uint32),
                ("image_size", ctypes.c_uint32), ("ppm_x", ctypes.c_int32), ("ppm_y", ctypes.c_int32),
                ("used", ctypes.c_uint32), ("important", ctypes.c_uint32)]


def capture(window) -> Image.Image:
    """Снимок только одного окна через PrintWindow — чужие окна в кадр не попадают."""
    user, gdi = ctypes.windll.user32, ctypes.windll.gdi32
    for func in (user.GetWindowDC, gdi.CreateCompatibleDC, gdi.CreateCompatibleBitmap, user.GetParent,
                 gdi.SelectObject):
        func.restype = ctypes.c_void_p
    hwnd = ctypes.c_void_p(user.GetParent(window.winfo_id()))
    w, h = window.winfo_width(), window.winfo_height()
    dc = ctypes.c_void_p(user.GetWindowDC(hwnd))
    mem = ctypes.c_void_p(gdi.CreateCompatibleDC(dc))
    bmp = ctypes.c_void_p(gdi.CreateCompatibleBitmap(dc, w, h))
    gdi.SelectObject(mem, bmp)
    user.PrintWindow(hwnd, mem, 3)              # только клиентская область
    info = BitmapInfo(ctypes.sizeof(BitmapInfo), w, -h, 1, 32, 0)
    data = ctypes.create_string_buffer(w * h * 4)
    gdi.GetDIBits(mem, bmp, 0, h, data, ctypes.byref(info), 0)
    gdi.DeleteObject(bmp)
    gdi.DeleteDC(mem)
    user.ReleaseDC(hwnd, dc)
    return Image.frombuffer("RGB", (w, h), data, "raw", "BGRX", 0, 1)


def settle(app, seconds: float = 0.7) -> None:
    end = time.time() + seconds
    while time.time() < end:
        app.update()
        time.sleep(0.01)


def wait_idle(app, page, limit: float = 120) -> None:
    end = time.time() + limit
    while page.busy and time.time() < end:
        settle(app, 0.1)
    settle(app, 0.5)


def shot(app, name: str, window=None) -> None:
    settle(app)
    OUT.mkdir(parents=True, exist_ok=True)
    capture(window or app).save(OUT / f"{name}.png")
    print("Скриншот:", name)


def use_real_key(app) -> bool:
    """Берёт ключ из рабочего .env в память процесса: во временные файлы он не записывается."""
    keys = dotenv_values(ROOT / ".env")
    ready = [p for p, info in config.PROVIDERS.items() if (keys.get(info["env"]) or "").strip()]
    if not ready:
        return False
    provider = "groq" if "groq" in ready else ready[0]          # у Groq больше бесплатных запросов
    info = config.PROVIDERS[provider]
    os.environ[info["env"]] = keys[info["env"]]
    app.settings.save(provider=provider, model=info["models"][0])
    app.refresh_ai_state()
    return True


def shoot_real_ai(app) -> None:
    """Распознавание и оценка настоящей нейросетью."""
    app.show("check")
    page = app.pages["check"]
    page.student.insert(0, "Морозов Андрей")
    page.load_photo(config.SAMPLES_DIR / "работа_1_аккуратная.jpg")
    wait_idle(app, page)
    page.recognize()
    wait_idle(app, page)
    if not page.rows:
        print("Нейросеть не ответила:", page.status.cget("text"))
        return
    shot(app, "11_recognition")
    page.check()
    wait_idle(app, page)
    results = app.pages["results"]
    settle(app)
    area = results.detail_view.winfo_children()[-1]
    canvas = next(w for w in area.winfo_children() if type(w) is tkinter.Canvas)     # прокручиваемая часть
    canvas.yview_moveto(1.0)
    shot(app, "12_ai_result")


def main() -> None:
    from ui.app import App
    from ui.question_dialog import QuestionDialog
    db = Database()
    init_database(db)
    from modules.settings_manager import SettingsManager
    SettingsManager(db).save(teacher_name="Анна Сергеевна", theme="light")    # все снимки — в светлой теме
    app = App(db)
    has_key = use_real_key(app)
    settle(app, 1.2)
    app.show("home")
    shot(app, "01_dashboard")
    shot(app, "10_light")
    app.show("tests")
    shot(app, "02_tests")
    question = app.tests.get_questions(app.pages["tests"].selected)[6]
    dialog = QuestionDialog(app, app, app.pages["tests"].selected, question)
    dialog.place_window()
    shot(app, "03_question", dialog)
    dialog.destroy()

    # Тест из кода: вставка и просмотр. Окно закрывается без сохранения.
    from modules.test_import import EXAMPLE
    from ui.import_dialog import ImportDialog
    from ui.widgets import set_text
    dialog = ImportDialog(app, app)
    dialog.place_window()
    settle(app, 0.3)
    set_text(dialog.topic, "Основы Python")
    dialog.code.insert("1.0", EXAMPLE)
    shot(app, "13_import_code", dialog)
    dialog.preview()
    shot(app, "14_import_preview", dialog)
    dialog.destroy()

    # Проверка работы: ответы введены вручную; открытые оценит нейросеть, если есть ключ.
    app.show("check")
    page = app.pages["check"]
    page.student.insert(0, "Никитина Софья")
    page.group.insert(0, "П-21")
    page.load_photo(config.SAMPLES_DIR / "работа_2_с_ошибками.jpg")
    wait_idle(app, page)
    shot(app, "04_photo")
    page.enter_manually()
    typed = ["А", "В", "Г", "А, Б, В", "function", "55", "Кортеж нельзя менять, а список можно.",
             "Чтобы повторять код много раз."]
    settle(app, 0.3)
    for (q, _, _), box, text in zip(page.rows, page.answers.winfo_children(), typed):
        field = next(w for w in box.winfo_children()[-1].winfo_children() if hasattr(w, "insert"))
        field.insert("1.0" if q.type == "extended" else 0, text)
    shot(app, "05_answers")
    page.check()
    wait_idle(app, page)
    shot(app, "06_result")
    app.show("results")
    shot(app, "07_history")
    app.show("stats")
    shot(app, "08_statistics")
    app.show("settings")
    shot(app, "09_settings")
    if has_key:
        shoot_real_ai(app)
    else:
        print("API-ключа в .env нет: снимки распознавания пропущены.")
    app.destroy()


if __name__ == "__main__":
    main()
