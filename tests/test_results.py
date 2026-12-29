"""Сохранение результатов, история, ручная правка, статистика."""
import pytest

from database.models import RecognizedAnswer
from modules.ai_service import AIService
from modules.statistics import Statistics
from conftest import evaluation

TEXTS = ["Б", "В", "А", "А, В", "def", "55", "Список изменяемый", "Обработка ошибок"]


@pytest.fixture
def saved(results, python_quiz):
    """Работа, проверенная без ИИ: два развёрнутых ответа ждут преподавателя."""
    answers = [RecognizedAnswer(q.id, text, 1.0) for q, text in zip(python_quiz.questions, TEXTS)]
    checked = results._checker().check_work(python_quiz.questions, answers)
    return results.save(python_quiz, "Иванова Мария", "П-21", checked)


def test_saved_result_can_be_opened(results, saved):
    row, answers = results.get_result(saved)
    assert (row["student_name"], row["total"], row["correct"], row["wrong"], row["review"]) == (
        "Иванова Мария", 8, 5, 1, 2)
    assert (row["score"], row["max_score"], row["percent"], row["grade"]) == (6, 13, 46.2, 2)
    assert [a.answer_text for a in answers] == TEXTS


def test_teacher_points_change_total(results, saved):
    answers = results.get_result(saved)[1]
    results.set_points(answers[6].id, 2.5, "Нет примера")
    results.set_points(answers[7].id, 3)
    row, answers = results.get_result(saved)
    assert (row["score"], row["review"], row["grade"]) == (11.5, 0, 5)
    assert answers[6].method == "teacher" and "Нет примера" in answers[6].explanation


def test_teacher_points_are_limited(results, saved):
    answer = results.get_result(saved)[1][6]
    for value in (-1, 3.5):
        with pytest.raises(ValueError):
            results.set_points(answer.id, value)
    with pytest.raises(ValueError):
        results.confirm_points(answer.id)


def test_retry_ai_grades_pending_answers(results, saved, python_quiz, api):
    api.gemini(evaluation(q7=["met", "met", "not_met"], q8=["met", "met"]))
    ai = AIService("gemini", "gemini-helium", "k", base_url=api.url, retry_delay=0)
    assert results.retry_ai(saved, python_quiz.questions, ai) == 2
    row, answers = results.get_result(saved)
    assert (answers[6].points, answers[7].points, row["review"]) == (2, 3, 0)


def test_results_survive_test_deletion(results, tests, saved, python_quiz):
    tests.delete_test(python_quiz.id)
    row, answers = results.get_result(saved)
    assert row["test_title"] == python_quiz.title and row["test_id"] is None
    assert len(answers) == 8 and answers[0].question_text


def test_search_ignores_russian_case(results, saved):
    assert len(results.list_results(search="ИВАНОВА")) == 1
    assert len(results.list_results(search="п-21", only_review=True)) == 1
    assert results.list_results(search="Петров") == []


def test_delete_removes_answers(db, results, saved):
    results.delete(saved)
    assert results.list_results() == []
    assert db.query("SELECT * FROM submission_answers") == []


def test_name_is_required(results, python_quiz):
    with pytest.raises(ValueError, match="ФИО"):
        results.save(python_quiz, "  ", "", [object()])


def test_statistics(db, results, saved):
    stats = Statistics(db)
    s = stats.summary()
    assert (s["works"], s["average"], s["average_grade"], s["passed"], s["review"]) == (1, 46.2, 2, 0, 1)
    assert stats.grade_distribution() == {2: 1, 3: 0, 4: 0, 5: 0}
    assert stats.by_test() == [("Основы программирования на Python", 46.2, 1)]
    assert [value for _, value in stats.dynamics()] == [46.2]
    assert stats.summary("другой тест")["works"] == 0


def test_statistics_of_empty_database(db):
    stats = Statistics(db)
    assert stats.summary()["average"] is None
    assert stats.dynamics() == [] and stats.by_test() == []
