"""Клиент нейросети: форма запроса, разбор ответа, ошибки.

Ответы сервера здесь заранее заданы (FakeApi). Качество распознавания эти тесты
не проверяют — для этого есть test_live_api.py с настоящим API.
"""
import base64

import pytest

from conftest import evaluation, recognition
from modules.ai_service import AIError, AIService, NoKeyError

ANSWERS = ["Б", "В", "Б", "А, В", "def", "55", "Список изменяемый", "Обработка ошибок"]


def service(api, provider="gemini", model="gemini-helium", key="k"):
    return AIService(provider, model, key, base_url=api.url, retry_delay=0)


def test_gemini_recognition_request_and_result(api, python_quiz):
    api.gemini(recognition(ANSWERS))
    result = service(api).recognize(b"\xff\xd8jpeg", python_quiz.questions)
    assert [a.text for a in result] == ANSWERS
    assert [a.question_id for a in result] == [q.id for q in python_quiz.questions]
    sent = api.requests[0]
    assert sent["path"] == "/interactions" and sent["headers"]["x-goog-api-key"] == "k"
    body = sent["body"]
    assert body["store"] is False and body["model"] == "gemini-helium"
    assert body["response_format"]["mime_type"] == "application/json"
    image = next(p for p in body["input"] if p["type"] == "image")
    assert base64.b64decode(image["data"]) == b"\xff\xd8jpeg"


def test_groq_recognition_request_and_result(api, python_quiz):
    api.groq(recognition(ANSWERS))
    result = service(api, "groq", "qwen/qwen3.8-27b").recognize(b"jpeg", python_quiz.questions)
    assert [a.text for a in result] == ANSWERS
    sent = api.requests[0]
    assert sent["path"] == "/chat/completions" and sent["headers"]["authorization"] == "Bearer k"
    assert sent["body"]["response_format"]["json_schema"]["strict"] is True
    assert sent["body"]["messages"][1]["content"][1]["image_url"]["url"].startswith("data:image/jpeg;base64,")


def test_answer_key_is_never_sent_for_recognition(api, python_quiz):
    api.gemini(recognition(ANSWERS))
    service(api).recognize(b"jpeg", python_quiz.questions)
    body = api.requests[0]["body"]
    text = body["system_instruction"] + body["input"][0]["text"]       # всё, кроме самой фотографии
    assert python_quiz.questions[0].text in text
    for q in python_quiz.questions:
        for secret in [*q.accepted_answers, *q.criteria.splitlines()]:
            assert f'"{secret}"' not in text and (len(secret) < 4 or secret not in text)
    assert "is_correct" not in text and "correct" not in text


def test_missing_and_odd_answers_become_illegible(api, python_quiz):
    api.gemini({"answers": [
        {"number": 1, "answer": "Б", "legible": True, "confidence": 7, "note": ""},
        {"number": 2, "answer": None, "legible": "да", "confidence": "высокая", "note": None},
        {"number": 99, "answer": "лишний", "legible": True, "confidence": 1, "note": ""}]})
    result = service(api).recognize(b"jpeg", python_quiz.questions)
    assert len(result) == 8
    assert (result[0].text, result[0].confidence) == ("Б", 1.0)
    assert (result[1].text, result[1].confidence, result[1].legible) == ("", 0.0, False)
    assert not result[5].legible and result[5].confidence == 0


@pytest.mark.parametrize("reply", ["это не JSON", "[1, 2]", '{"answers": "текст"}', '{"answers": []}'])
def test_broken_model_reply_is_an_error(api, python_quiz, reply):
    api.gemini(reply)
    with pytest.raises(AIError):
        service(api).recognize(b"jpeg", python_quiz.questions)


ITEMS = [{"number": 8, "question": "?", "reference": "эталон", "criteria": ["первый", "второй"],
          "student_answer": "ответ"}]


def test_evaluation(api):
    api.gemini(evaluation(q8=["met", "partial"]))
    result = service(api).evaluate(ITEMS)
    assert [c["verdict"] for c in result[8]["criteria"]] == ["met", "partial"]
    assert result[8]["confidence"] == 0.9


def test_incomplete_evaluation_is_dropped(api):
    api.gemini(evaluation(q8=["met"], q5=["met", "met"]))
    assert service(api).evaluate(ITEMS) == {}


def test_no_key_means_no_request(api, python_quiz):
    with pytest.raises(NoKeyError):
        service(api, key="  ").recognize(b"jpeg", python_quiz.questions)
    assert api.requests == []


@pytest.mark.parametrize("code, message, expected", [
    (400, "API key not valid. Please pass a valid API key.", "ключ неверный"),
    (401, "Invalid API Key", "ключ неверный"),
    (400, "User location is not supported for the API use.", "регион"),
    (403, "Permission denied", "Доступ запрещён"),
    (404, "models/x is not found", "не найдена"),
    (413, "Too large", "слишком большая"),
    (429, "Quota exceeded", "лимит"),
    (400, "Unknown field", "Unknown field")])
def test_http_errors_are_explained(api, code, message, expected):
    api.reply(code, {"error": {"message": message}})
    with pytest.raises(AIError, match=expected):
        service(api).evaluate(ITEMS)


def test_gemini_error_wrapped_in_list(api):
    api.reply(400, [{"error": {"message": "API key not valid."}}])
    with pytest.raises(AIError, match="ключ неверный"):
        service(api).evaluate(ITEMS)


def test_retry_after_is_shown(api):
    api.reply(429, {"error": {"message": "limit"}}, Retry_After="17")
    with pytest.raises(AIError, match="через 17 с"):
        service(api).evaluate(ITEMS)


def test_temporary_failure_is_retried_once(api):
    api.reply(503, {"error": {"message": "overloaded"}})
    api.gemini(evaluation(q8=["met", "met"]))
    assert 8 in service(api).evaluate(ITEMS)
    assert len(api.requests) == 2


def test_permanent_failure_stops_after_two_attempts(api):
    api.reply(500, b"oops")
    with pytest.raises(AIError, match="временно недоступен"):
        service(api).evaluate(ITEMS)
    assert len(api.requests) == 2


def test_no_connection():
    ai = AIService("gemini", "gemini-helium", "k", base_url="http://127.0.0.1:9", retry_delay=0)
    with pytest.raises(AIError, match="Нет связи"):
        ai.evaluate(ITEMS)


def test_key_with_russian_letters_does_not_crash(api):
    api.reply(200, {})
    with pytest.raises(AIError):
        service(api, key="ключ").evaluate(ITEMS)


def test_check_connection(api):
    api.reply(200, {"name": "models/gemini-helium"})
    assert "установлено" in service(api).check_connection()
    assert api.requests[0]["path"] == "/models/gemini-helium"


def test_check_connection_groq_model_missing(api):
    api.reply(200, {"data": [{"id": "другая"}]})
    with pytest.raises(AIError, match="недоступна"):
        service(api, "groq", "qwen/qwen3.8-27b").check_connection()
