"""База данных: создание, сохранность, связи, ошибки."""
import sqlite3

import pytest

from database.db import Database, DatabaseError
from database.init_db import init_database
from database.models import MULTIPLE, SHORT, SINGLE, AnswerOption, Question
from modules.settings_manager import SettingsManager
from modules.test_manager import TestManager, ValidationError


def test_first_run_creates_all_tables(db):
    names = {r["name"] for r in db.query("SELECT name FROM sqlite_master WHERE type = 'table'")}
    assert {"tests", "questions", "answer_options", "student_submissions", "submission_answers",
            "results", "settings"} <= names


def test_restart_keeps_data_and_does_not_repeat_demo(tmp_path):
    path = tmp_path / "app.db"
    assert init_database(Database(path)) is True
    before = Database(path).query_one("SELECT COUNT(*) AS n FROM results")["n"]
    TestManager(Database(path)).save_test("Мой тест")
    assert init_database(Database(path)) is False
    assert Database(path).query_one("SELECT COUNT(*) AS n FROM results")["n"] == before > 0
    assert "Мой тест" in [t.title for t in TestManager(Database(path)).list_tests()]


def test_test_and_questions_are_saved(tests):
    test_id = tests.save_test(" Циклы ", "Python")
    tests.save_question(test_id, Question(SINGLE, "2 + 2?", 1, [AnswerOption("3"), AnswerOption("4", True)]))
    tests.save_question(test_id, Question(SHORT, "Оператор выхода из цикла", 2, reference_answer="break"))
    saved = tests.get_test(test_id)
    assert saved.title == "Циклы"
    assert [q.position for q in saved.questions] == [1, 2]
    assert saved.questions[0].correct_letters == ["Б"]
    assert saved.max_score == 3


def test_edit_and_delete_question(tests):
    test_id = tests.save_test("Тест")
    for word in ("один", "два", "три"):
        tests.save_question(test_id, Question(SHORT, word, 1, reference_answer=word))
    first, second, _ = tests.get_questions(test_id)
    second.text = "изменён"
    tests.save_question(test_id, second)
    tests.delete_question(first.id)
    assert [(q.position, q.text) for q in tests.get_questions(test_id)] == [(1, "изменён"), (2, "три")]


@pytest.mark.parametrize("question", [
    Question(SHORT, "", 1, reference_answer="x"),
    Question(SHORT, "Вопрос", 1, reference_answer="  "),
    Question(SHORT, "Вопрос", 0, reference_answer="x"),
    Question(SINGLE, "Вопрос", 1, [AnswerOption("а", True)]),
    Question(SINGLE, "Вопрос", 1, [AnswerOption("а", True), AnswerOption("б", True)]),
    Question(MULTIPLE, "Вопрос", 1, [AnswerOption("а"), AnswerOption("б")]),
    Question(MULTIPLE, "Вопрос", 1, [AnswerOption("а", True), AnswerOption("")]),
    Question("extended", "Вопрос", 1, reference_answer="x", criteria="критерий | много"),
])
def test_invalid_questions_are_rejected(tests, question):
    test_id = tests.save_test("Тест")
    with pytest.raises(ValidationError):
        tests.save_question(test_id, question)
    assert tests.get_questions(test_id) == []


def test_foreign_keys_are_enforced(db):
    with pytest.raises(DatabaseError):
        db.execute("INSERT INTO questions(test_id, position, type, text, points) VALUES (999, 1, 'short', 'x', 1)")


def test_failed_transaction_is_rolled_back(db):
    with pytest.raises(DatabaseError):
        with db.connect() as conn:
            conn.execute("INSERT INTO tests(title) VALUES ('временный')")
            conn.execute("INSERT INTO no_such_table VALUES (1)")
    assert db.query("SELECT * FROM tests") == []


def test_damaged_file_gives_readable_error(tmp_path):
    path = tmp_path / "broken.db"
    path.write_bytes(b"not a database" * 100)
    with pytest.raises(DatabaseError, match="Ошибка базы данных"):
        init_database(Database(path))


def test_api_key_goes_to_env_file_not_database(db, tmp_path):
    import config
    settings = SettingsManager(db)
    settings.save_api_key("gemini", " test-value-123 ")
    assert settings.get_api_key("gemini") == "test-value-123"
    assert "test-value-123" in config.ENV_PATH.read_text(encoding="utf-8")
    with sqlite3.connect(db.path) as conn:
        assert "test-value-123" not in "".join(conn.iterdump())
    conn.close()
    settings.save_api_key("gemini", "")
    assert settings.get_api_key("gemini") == ""


def test_grade_limits_are_validated(db):
    settings = SettingsManager(db)
    with pytest.raises(ValueError):
        settings.save_grades(70, 85, 50)
    settings.save_grades(90, 75, 60)
    assert settings.get("grade5") == "90"
