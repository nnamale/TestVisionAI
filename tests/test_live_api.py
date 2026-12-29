"""Проверка с НАСТОЯЩЕЙ нейросетью. Без API-ключа в .env тесты пропускаются.

Запуск:  .venv\\Scripts\\python.exe -m pytest tests/test_live_api.py -v -s
Расходует два-три запроса из бесплатного лимита.
"""
import os

import pytest
from dotenv import dotenv_values

import config
from modules.ai_service import AIService
from modules.answer_checker import AnswerChecker, normalize, parse_letters
from modules.image_processor import process_image

KEYS = dotenv_values(os.environ["TESTVISION_REAL_ENV"])
EXPECTED = ["Б", "В", "Б", "А, В", "def", "55"]


@pytest.mark.parametrize("provider", list(config.PROVIDERS))
def test_real_recognition_and_grading(provider, python_quiz):
    info = config.PROVIDERS[provider]
    key = (KEYS.get(info["env"]) or "").strip()
    if not key:
        pytest.skip(f"нет ключа {info['env']} в файле .env")
    ai = AIService(provider, info["models"][0], key)
    ai.check_connection()
    photo = process_image(config.SAMPLES_DIR / "работа_1_аккуратная.jpg")
    answers = ai.recognize(photo.jpeg, python_quiz.questions)
    for q, a in zip(python_quiz.questions, answers):
        print(f"{q.position}. «{a.text}» уверенность {a.confidence:.0%}")
    for q, a, expected in zip(python_quiz.questions, answers, EXPECTED):
        if q.options:
            assert parse_letters(a.text, q) == parse_letters(expected, q)
        else:
            assert normalize(a.text) == normalize(expected)
    checked = AnswerChecker(config.DEFAULT_SETTINGS).check_work(python_quiz.questions, answers, ai)
    for item in checked[6:]:
        print(item.points, item.explanation)
        assert item.method == "ai" and item.points >= 2
