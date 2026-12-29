"""Создание теста из кода и бланк для печати."""
import json

import pytest
from docx import Document

from conftest import evaluation, recognition
from modules.ai_service import AIService
from modules.answer_checker import AnswerChecker
from modules.test_import import EXAMPLE, build_prompt, parse_test_code
from modules.test_manager import ValidationError
from modules.test_printer import PrintError, estimate_pages, save_sheet


def one(**question):
    return parse_test_code(json.dumps({"title": "Т", "questions": [{"text": "Вопрос?", **question}]})).questions[0]


def test_example_from_prompt_becomes_test(tests):
    assert EXAMPLE in build_prompt("циклы", "10")
    test_id = tests.import_test(parse_test_code(EXAMPLE))
    saved = tests.get_test(test_id)
    assert (saved.title, saved.subject, saved.max_score) == ("Основы Python", "Программирование", 7)
    assert [q.type for q in saved.questions] == ["single", "multiple", "short", "extended"]
    assert [q.position for q in saved.questions] == [1, 2, 3, 4]
    assert [q.correct_letters for q in saved.questions[:2]] == [["В"], ["А", "В"]]
    assert saved.questions[2].accepted_answers == ["def"]
    assert saved.questions[3].criteria.splitlines()[0] == "Названа обработка ошибок | 2"


@pytest.mark.parametrize("wrap", [
    "```json\n{}\n```", "Вот ваш тест [готово]:\n\n```json\n{}\n```\nУдачи!", "Конечно! {}\nЕсли нужно, {{добавлю}} ещё.",
    "\ufeff  {}"])
def test_text_around_code_is_ignored(wrap):
    before, after = wrap.replace("{{", "<").replace("}}", ">").split("{}")
    assert parse_test_code(before + EXAMPLE + after).question_count == 4


def test_trailing_commas_are_fixed_but_text_is_kept():
    code = '{"title": "Т", "questions": [{"text": "Что выведет [1, 2,]?", "options": ["a,]", "b",], "correct": "a,]",},]}'
    q = parse_test_code(code).questions[0]
    assert q.text == "Что выведет [1, 2,]?" and q.options[0].text == "a,]" and q.correct_letters == ["А"]


@pytest.mark.parametrize("options, correct, letters", [
    (["int", "float"], "float", ["Б"]), (["int", "float"], "FLOAT", ["Б"]), (["int", "float"], "Б", ["Б"]),
    (["int", "float", "str"], "А, В", ["А", "В"]), (["int", "float", "str"], ["а", "в"], ["А", "В"]),
    (["А) int", "Б) float"], "Б) float", ["Б"]), (["A. int", "B. float"], "float", ["Б"]),
    ([3, 4], 4, ["Б"]), (["Б", "А"], "А", ["Б"]), (["List", "list"], "list", ["Б"]),
    ([{"text": "int"}, {"text": "float", "correct": True}], None, ["Б"])])
def test_correct_option_is_found(options, correct, letters):
    question = {"type": "multiple", "options": options}
    if correct is not None:
        question["correct"] = correct
    assert one(**question).correct_letters == letters


@pytest.mark.parametrize("question, message", [
    ({"options": ["int", "float"], "correct": "str"}, "нет среди вариантов"),
    ({"options": ["int", "float", "str"], "correct": "B"}, "нет среди вариантов"),      # латинская B: Б или В?
    ({"options": ["int", "float"], "correct": 1}, "нет среди вариантов"),
    ({"options": ["int", "float"], "correct": "Г"}, "нет среди вариантов"),
    ({"options": ["int", "float"]}, "Не указан правильный ответ"),
    ({"options": ["int", "int"], "correct": "int"}, "одинаковые"),
    ({"type": "single", "options": ["a", "b"], "correct": ["a", "b"]}, "ровно один"),
    ({"type": "short"}, "эталонный ответ"), ({"type": "extended", "answer": ""}, "эталонный ответ"),
    ({"type": "essay", "answer": "a"}, "Неизвестный тип"),
    ({"answer": "a", "points": "много"}, "числом"), ({"answer": "a", "points": 0}, "больше 0"),
    ({"answer": "a", "points": float("nan")}, "больше 0"),
    ({"type": "extended", "answer": "a", "criteria": [{"text": "k", "weight": "x"}]}, "записан неверно")])
def test_doubtful_question_is_an_error_with_number(question, message):
    with pytest.raises(ValidationError, match="Вопрос 1: ") as error:
        one(**question)
    assert message in str(error.value)


@pytest.mark.parametrize("code, message", [
    ("", "Вставьте код"), ("просто текст", "не код теста"), ('{"title": "Т"}', "нет списка вопросов"),
    (EXAMPLE[:300], "обрывается"), (EXAMPLE.replace('"points": 1,', '"points" 1,', 1), "строка 5"),
    ("[" * 200_000, "Код|вложенных"), ('{"questions": [5]}', "Вопрос 1")])
def test_broken_code_is_explained(code, message):
    with pytest.raises(ValidationError, match=message):
        parse_test_code(code)


@pytest.mark.parametrize("topic, count", [("", 5), ("Циклы", 0), ("Циклы", "много"), ("Циклы", 1000)])
def test_prompt_needs_topic_and_count(topic, count):
    with pytest.raises(ValidationError):
        build_prompt(topic, count)


def test_import_is_all_or_nothing(tests, monkeypatch):
    test = parse_test_code(EXAMPLE)
    test.title = " "
    with pytest.raises(ValidationError, match="название"):
        tests.import_test(test)
    test.title = "Т"
    write = tests._write_question

    def fail_on_last(conn, test_id, q):
        if q.type == "extended":
            raise RuntimeError("сбой")
        write(conn, test_id, q)
    monkeypatch.setattr(tests, "_write_question", fail_on_last)
    with pytest.raises(RuntimeError):
        tests.import_test(test)
    assert tests.list_tests() == []


def test_imported_test_is_checked_with_ai(tests, api):
    quiz = tests.get_test(tests.import_test(parse_test_code(EXAMPLE)))
    ai = AIService("gemini", "gemini-helium", "k", api.url, 0)
    api.gemini(recognition(["В", "А, В", "def", "Чтобы ловить ошибки."]))
    api.gemini(evaluation(q4=["met", "not_met"]))
    checked = AnswerChecker({"confidence_threshold": "0.7", "partial_credit": "1", "grade5": "85", "grade4": "70",
                             "grade3": "50"}).check_work(quiz.questions, ai.recognize(b"jpeg", quiz.questions), ai)
    assert [a.points for a in checked] == [1, 2, 1, 2]
    assert "Блок обрабатывает исключения" in json.dumps(api.requests[1]["body"], ensure_ascii=False)


# ---------- бланк ----------
def test_sheet_has_questions_but_no_key(tests, tmp_path):
    quiz = parse_test_code(EXAMPLE)
    text = "\n".join(p.text for p in Document(save_sheet(quiz, tmp_path / "Бланк.docx")).paragraphs)
    for part in ("Основы Python", "ФИО:", "Группа:", "1. Какой оператор завершает цикл? (1 б.)", "В) break",
                 "выберите несколько"):
        assert part in text
    for secret in ("def", "исключения", "Названа обработка", "верно"):
        assert secret not in text
    assert text.count("Ответ:") == 4


def test_sheet_errors_and_length(tmp_path):
    quiz = parse_test_code(EXAMPLE)
    assert estimate_pages(quiz) == 1
    closed, extended = quiz.questions[0], quiz.questions[3]
    quiz.questions = [closed] * 8 + [extended] * 2        # Word размещает такой бланк на одной странице
    assert estimate_pages(quiz) == 1
    quiz.questions = quiz.questions * 6
    assert estimate_pages(quiz) > 1
    with pytest.raises(PrintError, match="закройте"):
        save_sheet(quiz, tmp_path)                  # вместо файла указана папка
