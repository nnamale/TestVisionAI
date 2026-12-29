"""Сквозная проверка настоящего окна: от фотографии до сохранённого результата."""
import ctypes
import time

import pytest

import config
from conftest import evaluation, recognition
from database.db import Database
from database.init_db import init_database
from database.models import AnswerOption, Question
from modules.ai_service import AIService
from modules.settings_manager import SettingsManager
from ui.widgets import set_text

SAMPLE = config.SAMPLES_DIR / "работа_1_аккуратная.jpg"
ANSWERS = ["Б", "В", "Б", "А, В", "def", "55", "Список можно менять, кортеж нельзя.", "Обработка ошибок."]


@pytest.fixture(scope="module")
def app(tmp_path_factory):
    from ui.app import App
    db = Database(tmp_path_factory.mktemp("ui") / "ui.db")
    init_database(db)
    window = App(db)
    window.errors = []
    window.report_callback_exception = lambda *args: window.errors.append(args[1])
    pump(window)
    yield window
    window.destroy()


@pytest.fixture(autouse=True)
def no_ui_errors(app):
    app.errors.clear()
    yield
    assert app.errors == []


def pump(app, seconds=0.3):
    end = time.time() + seconds
    while time.time() < end:
        app.update()
        time.sleep(0.005)


def wait(app, condition, limit=30):
    end = time.time() + limit
    while not condition():
        assert time.time() < end, "операция не завершилась вовремя"
        pump(app, 0.05)
    pump(app)


def use_api(app, api, monkeypatch, key="k"):
    monkeypatch.setattr(app, "ai", lambda: AIService("gemini", "gemini-helium", key, api.url, 0))


def open_checking(app):
    app.show("check")
    page = app.pages["check"]
    page.reset()
    name = next(n for n in page.tests if "Python" in n)
    page._select_test(name)
    page.student.insert(0, "Морозов Андрей")
    return page


def test_every_section_opens_in_both_themes(app):
    for mode in ("light", "dark"):
        app.set_theme(mode)
        for key in ("home", "tests", "check", "results", "stats", "settings"):
            app.show(key)
            pump(app, 0.15)
            assert app.pages[key].winfo_ismapped()


def test_photo_to_saved_result(app, api, monkeypatch):
    api.gemini(recognition(ANSWERS))
    api.gemini(evaluation(q7=["met", "met", "not_met"], q8=["met", "met"]))
    use_api(app, api, monkeypatch)
    page = open_checking(app)
    page.load_photo(SAMPLE)
    wait(app, lambda: not page.busy)
    assert page.image.sheet_found
    assert api.requests == []                       # без нажатия кнопки ничего не отправлено
    page.ai_btn.invoke()
    wait(app, lambda: not page.busy)
    assert [read() for _, _, read in page.rows] == ANSWERS
    page.check_btn.invoke()
    wait(app, lambda: not page.busy)
    row, answers = app.results.get_result(app.pages["results"].opened)
    assert (row["student_name"], row["score"], row["max_score"], row["grade"]) == ("Морозов Андрей", 12, 13, 5)
    assert row["image_path"] and "gemini-helium" in row["ai_model"]
    assert answers[6].method == "ai" and answers[6].points == 2


def test_correction_by_teacher_is_used(app, api, monkeypatch):
    data = recognition(["А", *ANSWERS[1:6], "", ""])
    data["answers"][0]["confidence"] = 0.4
    api.gemini(data)
    use_api(app, api, monkeypatch)
    page = open_checking(app)
    page.load_photo(SAMPLE)
    wait(app, lambda: not page.busy)
    page.recognize()
    wait(app, lambda: not page.busy)
    field = next(w for w in page.answers.winfo_children()[0].winfo_children()[-1].winfo_children()
                 if hasattr(w, "insert"))
    field.delete(0, "end")
    field.insert(0, "Б")
    page.check()
    wait(app, lambda: not page.busy)
    first = app.results.get_result(app.pages["results"].opened)[1][0]
    assert (first.recognized_text, first.answer_text, first.edited, first.status) == ("А", "Б", True, "correct")


def test_api_error_shows_message_and_creates_nothing(app, api, monkeypatch):
    api.reply(429, {"error": {"message": "quota"}})
    use_api(app, api, monkeypatch)
    before = len(app.results.list_results())
    page = open_checking(app)
    page.load_photo(SAMPLE)
    wait(app, lambda: not page.busy)
    page.recognize()
    wait(app, lambda: not page.busy)
    assert "лимит" in page.status.cget("text") and page.rows == []
    assert len(app.results.list_results()) == before


def test_work_without_api_key(app, monkeypatch):
    messages = []
    monkeypatch.setattr("ui.checking_page.show_error", lambda *args: messages.append(args[1]))
    page = open_checking(app)
    page.load_photo(SAMPLE)
    wait(app, lambda: not page.busy)
    page.recognize()
    assert "ключ не задан" in messages[0] and not page.busy
    page.enter_manually()
    pump(app)
    for (q, _, _), box, text in zip(page.rows, page.answers.winfo_children(), ANSWERS):
        field = next(w for w in box.winfo_children()[-1].winfo_children() if hasattr(w, "insert"))
        field.insert("1.0" if q.type == "extended" else 0, text)
    page.check()
    wait(app, lambda: not page.busy)
    row, answers = app.results.get_result(app.pages["results"].opened)
    assert row["score"] == 7 and row["review"] == 2
    assert answers[7].status == "review" and "нет API-ключа" in answers[7].explanation


def test_wrong_file_shows_message(app, tmp_path):
    bad = tmp_path / "doc.jpg"
    bad.write_text("не картинка", encoding="utf-8")
    page = open_checking(app)
    page.load_photo(bad)
    wait(app, lambda: not page.busy)
    assert "не является изображением" in page.status.cget("text") and page.image is None


def test_create_test_and_question_dialogs(app):
    from ui.question_dialog import QuestionDialog, TestDialog
    app.show("tests")
    dialog = TestDialog(app, app)
    dialog.save()
    assert "название" in dialog.error.cget("text")
    dialog.name.insert(0, "Новый тест из окна")
    dialog.save()
    test_id = dialog.result
    q = QuestionDialog(app, app, test_id)
    q.text.insert("1.0", "Сколько будет 2 + 2?")
    q.rows[0][1].insert(0, "3")
    q.rows[1][1].insert(0, "4")
    q.save()
    assert "ровно один" in q.error.cget("text")
    q.rows[1][0].invoke()
    q._change_kind("Несколько правильных ответов")          # введённое не теряется
    q._change_kind("Один правильный ответ")
    q.save()
    saved = app.tests.get_test(test_id).questions
    assert len(saved) == 1 and saved[0].correct_letters == ["Б"]
    app.pages["tests"].select(test_id)
    pump(app)


def test_empty_database_sections(app, tmp_path):
    for test in app.tests.list_tests():
        app.tests.delete_test(test.id)
    for row in app.results.list_results():
        app.results.delete(row["id"])
    for key in ("home", "tests", "check", "results", "stats"):
        app.show(key)
        pump(app, 0.15)
    assert app.pages["check"].check_btn.cget("state") == "disabled"


def test_settings_page_saves_values(app):
    app.show("settings")
    page = app.pages["settings"]
    set_text(page.grades["grade5"], "90")
    page.save_grading()
    assert SettingsManager(app.settings.db).get("grade5") == "90.0"
    set_text(page.grades["grade5"], "10")
    page.save_grading()
    assert "убывать" in page.grade_note.cget("text")
    app.show("settings")                            # повторное открытие не должно снимать маску ключа
    page.key.insert(0, "abc")
    assert page.key._entry.cget("show") == "•"
    page.save_ai()
    assert app.ai().has_key and "ИИ: Google Gemini" in app.ai_state.cget("text")
    set_text(page.key, "")
    page.save_ai()
    assert not app.ai().has_key


@pytest.mark.parametrize("layout", ["00000409", "00000419"], ids=["английская", "русская"])
def test_ctrl_v_works_in_any_keyboard_layout(app, layout):
    user32 = ctypes.windll.user32
    user32.LoadKeyboardLayoutW.restype = user32.GetKeyboardLayout.restype = ctypes.c_void_p
    user32.ActivateKeyboardLayout.argtypes = [ctypes.c_void_p, ctypes.c_uint]
    before = user32.GetKeyboardLayout(0)
    # чтение буфера подменено, чтобы тест не трогал то, что скопировал пользователь
    app.tk.eval("rename ::tk::GetSelection ::tk::RealGetSelection")
    app.tk.eval("proc ::tk::GetSelection {w {sel PRIMARY}} {return AIza-test}")
    app.show("settings")
    key = app.pages["settings"].key
    try:
        user32.ActivateKeyboardLayout(user32.LoadKeyboardLayoutW(layout, 0), 0)
        set_text(key, "")
        key._entry.focus_force()
        pump(app)
        key._entry.event_generate("<Control-Key>", keycode=86)
        pump(app)
        assert key.get() == "AIza-test"             # вставлено, причём ровно один раз
        key._entry.event_generate("<Control-Key>", keycode=65)
        key._entry.event_generate("<Control-Key>", keycode=86)
        pump(app)
        assert key.get() == "AIza-test"             # Ctrl+A выделил старый текст, вставка его заменила
    finally:
        user32.ActivateKeyboardLayout(before, 0)
        app.tk.eval("rename ::tk::GetSelection {}")
        app.tk.eval("rename ::tk::RealGetSelection ::tk::GetSelection")
        set_text(key, "")


def test_paste_button_for_key(app, monkeypatch):
    app.show("settings")
    page = app.pages["settings"]
    set_text(page.key, "old")
    monkeypatch.setattr(page, "clipboard_get", lambda: "  AIza-new\n")
    page.paste_key()
    assert page.key.get() == "AIza-new" and page.key._entry.cget("show") == "•"
    monkeypatch.setattr(page, "clipboard_get", lambda: "просто текст")
    page.paste_key()
    assert page.key.get() == "AIza-new" and "не ключ" in page.ai_note.cget("text")
    set_text(page.key, "")


def test_import_dialog_creates_test(app, monkeypatch):
    from modules.test_import import EXAMPLE
    from ui.import_dialog import ImportDialog
    app.show("tests")
    dialog = ImportDialog(app, app)
    copied = []
    monkeypatch.setattr(dialog, "clipboard_clear", lambda: None)
    monkeypatch.setattr(dialog, "clipboard_append", copied.append)
    dialog.copy_prompt()
    assert "тему" in dialog.error.cget("text") and not copied
    set_text(dialog.topic, "Циклы")
    dialog.copy_prompt()
    assert "Тема: Циклы" in copied[0]
    monkeypatch.setattr(dialog, "clipboard_get", lambda: "не код")
    dialog.paste_code()
    dialog.preview()
    assert "не код теста" in dialog.error.cget("text")
    before = len(app.tests.list_tests())
    monkeypatch.setattr(dialog, "clipboard_get", lambda: f"Готово:\n```json\n{EXAMPLE}\n```")
    dialog.paste_code()
    dialog.preview()
    assert len(app.tests.list_tests()) == before        # до подтверждения ничего не записано
    dialog._build_code_step()                           # «Назад» не стирает введённое
    assert dialog.topic.get() == "Циклы" and "Основы Python" in dialog.code.get("1.0", "end")
    dialog.preview()
    set_text(dialog.name, "Из кода")
    dialog.save()
    assert app.tests.get_test(dialog.result).title == "Из кода"
    app.pages["tests"].select(dialog.result)
    pump(app)


def test_print_button_saves_sheet(app, monkeypatch, tmp_path):
    import os
    from ui import tests_page
    from database.demo_data import python_test
    test_id = app.tests.save_test("Печать: пример?")
    for q in python_test():
        app.tests.save_question(test_id, q)
    opened, asked = [], {}
    monkeypatch.setattr(tests_page.filedialog, "asksaveasfilename",
                        lambda **kw: asked.update(kw) or str(tmp_path / kw["initialfile"]))
    monkeypatch.setattr(os, "startfile", opened.append)
    app.show("tests")
    app.pages["tests"].select(test_id)
    app.pages["tests"].print_test()
    assert asked["initialfile"] == "Печать пример.docx"
    assert opened == [str(tmp_path / "Печать пример.docx")] and (tmp_path / "Печать пример.docx").stat().st_size > 5000
