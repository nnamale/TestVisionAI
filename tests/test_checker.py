"""Сравнение с ключом, расчёт баллов, поведение без ИИ."""
import pytest

import config
from database.models import (MULTIPLE, SHORT, SINGLE, AnswerOption, Question, RecognizedAnswer)
from modules.ai_service import AIError
from modules.answer_checker import AnswerChecker, normalize, parse_criteria, parse_letters, round_points

CHECKER = AnswerChecker(config.DEFAULT_SETTINGS)


def choice(kind, correct, points=1.0, n=4):
    return Question(kind, "Вопрос", points, [AnswerOption(f"вариант {i}", i in correct) for i in range(n)],
                    position=1, id=1)


def check(q, text, ai=None, checker=CHECKER, **kw):
    kw.setdefault("confidence", 1.0)
    return checker.check_work([q], [RecognizedAnswer(q.id, text, **kw)], ai)[0]


class StubAI:
    """Подставной ИИ для проверки формулы баллов."""
    has_key = True

    def __init__(self, verdicts=None, confidence=0.9, error=None):
        self.verdicts, self.confidence, self.error, self.items = verdicts, confidence, error, None

    def evaluate(self, items):
        self.items = items
        if self.error:
            raise AIError(self.error)
        if self.verdicts is None:
            return {}
        return {items[0]["number"]: {"confidence": self.confidence, "criteria": [
            {"verdict": v, "comment": "Пояснение."} for v in self.verdicts]}}


@pytest.mark.parametrize("text, expected", [
    ("А, В", {"А", "В"}), ("а в", {"А", "В"}), ("АВ", {"А", "В"}), ("а и в", {"А", "В"}),
    ("A, B", {"А", "В"}),                       # латинские двойники
    ("Б) вариант 1", {"Б"}), ("вариант 2", {"В"}),
    ("А) вариант 3", None), ("Ж", None), ("не знаю", None), ("1", None),
])
def test_parse_letters(text, expected):
    assert parse_letters(text, choice(MULTIPLE, {0, 2})) == expected


@pytest.mark.parametrize("text, points, status", [("Б", 1, "correct"), ("А", 0, "wrong"), ("А, Б", 0, "wrong"),
                                                  ("", 0, "empty")])
def test_single_choice(text, points, status):
    item = check(choice(SINGLE, {1}), text)
    assert (item.points, item.status, item.method) == (points, status, "key")


@pytest.mark.parametrize("text, points, status", [
    ("В, А", 2, "correct"), ("А", 1, "partial"), ("А, Б, В", 1, "partial"),
    ("А, Б", 0, "wrong"), ("А, Б, В, Г", 0, "wrong"), ("Б, Г", 0, "wrong")])
def test_multiple_choice_partial_credit(text, points, status):
    item = check(choice(MULTIPLE, {0, 2}, 2), text)
    assert (item.points, item.status) == (points, status)


def test_partial_credit_can_be_disabled():
    strict = AnswerChecker({**config.DEFAULT_SETTINGS, "partial_credit": "0"})
    assert check(choice(MULTIPLE, {0, 2}, 2), "А", checker=strict).points == 0
    assert check(choice(MULTIPLE, {0, 2}, 2), "А, В", checker=strict).points == 2


def test_unknown_mark_is_sent_to_teacher():
    item = check(choice(SINGLE, {1}), "что-то")
    assert item.status == "review" and item.needs_review and item.points == 0


@pytest.mark.parametrize("answer", ["Словарь", " словарь. ", "DICT", "«словарь»"])
def test_short_answer_matches_key_without_ai(answer):
    q = Question(SHORT, "Тип «ключ — значение»?", 1, reference_answer="словарь\ndict", position=1, id=1)
    assert check(q, answer).status == "correct"


def test_normalize_numbers_and_yo():
    assert normalize("3,14") == normalize("3.14")
    assert normalize("Счётчик") == normalize("счетчик")


@pytest.mark.parametrize("share, maximum, expected", [
    (1, 3, 3), (2 / 3, 3, 2), (0.5, 3, 1.5), (5 / 6, 1, 0.5), (0.95, 3, 2.5), (0.1, 1, 0), (0, 3, 0), (0.9, 0.3, 0)])
def test_round_points(share, maximum, expected):
    assert round_points(share, maximum) == pytest.approx(expected)


OPEN = Question("extended", "Зачем нужен try / except?", 3, reference_answer="Обработка исключений.",
                criteria="Названа обработка ошибок | 2\nПрограмма продолжает работу | 1", position=8, id=8)


@pytest.mark.parametrize("verdicts, points, status", [
    (["met", "met"], 3, "correct"), (["met", "not_met"], 2, "partial"), (["partial", "not_met"], 1, "partial"),
    (["not_met", "met"], 1, "partial"), (["not_met", "not_met"], 0, "wrong")])
def test_extended_answer_points_follow_criteria_weights(verdicts, points, status):
    item = check(OPEN, "Чтобы ловить ошибки", StubAI(verdicts))
    assert (item.points, item.status, item.method) == (points, status, "ai")
    assert "Названа обработка ошибок" in item.explanation


def test_ai_receives_reference_and_criteria_of_teacher():
    ai = StubAI(["met", "met"])
    check(OPEN, "ответ", ai)
    assert ai.items[0]["reference"] == "Обработка исключений."
    assert ai.items[0]["criteria"] == ["Названа обработка ошибок", "Программа продолжает работу"]


@pytest.mark.parametrize("ai, reason", [
    (None, "нет API-ключа"), (StubAI(error="Исчерпан бесплатный лимит запросов."), "лимит"),
    (StubAI(None), "неполную оценку")])
def test_no_points_are_invented_when_ai_fails(ai, reason):
    item = check(OPEN, "Чтобы ловить ошибки", ai)
    assert (item.points, item.status, item.method, item.needs_review) == (0, "review", "none", True)
    assert reason in item.explanation


def test_unsure_ai_grade_needs_review_but_keeps_points():
    item = check(OPEN, "ответ", StubAI(["met", "met"], confidence=0.4))
    assert item.points == 3 and item.needs_review


def test_low_recognition_confidence_needs_review():
    assert check(choice(SINGLE, {1}), "Б", confidence=0.5).needs_review
    assert not check(choice(SINGLE, {1}), "Б", confidence=0.5, edited=True).needs_review


def test_illegible_answer_is_not_graded():
    item = check(choice(SINGLE, {1}), "Б", legible=False)
    assert item.status == "review" and item.points == 0 and "неразборчив" in item.explanation
    assert check(choice(SINGLE, {1}), "Б", legible=False, edited=True).status == "correct"


def test_criteria_weights():
    assert parse_criteria(OPEN) == [("Названа обработка ошибок", 2), ("Программа продолжает работу", 1)]
    assert len(parse_criteria(Question("extended", "?", 1, reference_answer="x"))) == 1


@pytest.mark.parametrize("percent, grade", [(100, 5), (85, 5), (84.9, 4), (70, 4), (50, 3), (49.9, 2), (0, 2)])
def test_grades(percent, grade):
    assert CHECKER.grade_for(percent) == grade


def test_summary():
    q1, q2 = choice(SINGLE, {1}), choice(MULTIPLE, {0, 2}, 2)
    q2.id = 2
    answers = CHECKER.check_work([q1, q2], [RecognizedAnswer(1, "Б", 1), RecognizedAnswer(2, "А", 1)])
    s = CHECKER.summarize(answers)
    assert (s.total, s.correct, s.partial, s.wrong, s.score, s.max_score, s.percent, s.grade) == (
        2, 1, 1, 0, 2, 3, 66.7, 3)
