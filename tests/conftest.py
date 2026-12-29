"""Общие заготовки автотестов. Рабочая база и файл .env не используются."""
import json
import os
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
# Настоящий ключ нужен только test_live_api.py: запоминаем, где лежит рабочий .env.
os.environ["TESTVISION_REAL_ENV"] = str(ROOT / ".env")
_temp = Path(tempfile.mkdtemp(prefix="testvision_tests_"))
os.environ["TESTVISION_DATA_DIR"] = str(_temp)
os.environ["TESTVISION_ENV_FILE"] = str(_temp / ".env")

import pytest  # noqa: E402

from database.db import Database  # noqa: E402
from database.demo_data import python_test  # noqa: E402
from database.init_db import init_database  # noqa: E402
from modules.result_manager import ResultManager  # noqa: E402
from modules.settings_manager import SettingsManager  # noqa: E402
from modules.test_manager import TestManager  # noqa: E402


@pytest.fixture(autouse=True)
def no_real_keys(monkeypatch):
    for name in ("GEMINI_API_KEY", "GROQ_API_KEY"):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def db(tmp_path):
    """Пустая база без демонстрационных данных."""
    database = Database(tmp_path / "test.db")
    init_database(database, with_demo=False)
    return database


@pytest.fixture
def tests(db):
    return TestManager(db)


@pytest.fixture
def results(db):
    return ResultManager(db, SettingsManager(db))


@pytest.fixture
def python_quiz(tests):
    """Тест из восьми вопросов всех четырёх типов."""
    test_id = tests.save_test("Основы программирования на Python")
    for q in python_test():
        tests.save_question(test_id, q)
    return tests.get_test(test_id)


class FakeApi:
    """Локальный HTTP-сервер вместо Gemini и Groq.

    Он нужен только автотестам: проверяет, какой запрос отправляет программа и
    как она разбирает заранее известный ответ. В самом приложении его нет.
    """

    def __init__(self):
        self.replies = []           # очередь (код, тело, заголовки)
        self.requests = []
        api = self

        class Handler(BaseHTTPRequestHandler):
            def _serve(self):
                size = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(size)) if size else None
                api.requests.append({"method": self.command, "path": self.path, "body": body,
                                     "headers": {k.lower(): v for k, v in self.headers.items()}})
                code, reply, headers = api.replies.pop(0) if len(api.replies) > 1 else api.replies[0]
                raw = reply if isinstance(reply, bytes) else json.dumps(reply).encode()
                self.send_response(code)
                for key, value in {"Content-Length": str(len(raw)), **headers}.items():
                    self.send_header(key, value)
                self.end_headers()
                self.wfile.write(raw)
            do_GET = do_POST = _serve

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def reply(self, code, body, **headers):
        self.replies.append((code, body, {k.replace("_", "-"): v for k, v in headers.items()}))

    def gemini(self, data):
        text = data if isinstance(data, str) else json.dumps(data, ensure_ascii=False)
        self.reply(200, {"status": "completed", "steps": [
            {"type": "thought", "content": [{"type": "text", "text": "размышления"}]},
            {"type": "model_output", "content": [{"type": "text", "text": text}]}]})

    def groq(self, data):
        self.reply(200, {"choices": [{"finish_reason": "stop", "message": {
            "content": json.dumps(data, ensure_ascii=False)}}]})


@pytest.fixture
def api():
    fake = FakeApi()
    yield fake
    fake.server.shutdown()
    fake.server.server_close()


def recognition(texts, confidence=0.95):
    """Ответ модели на задачу распознавания."""
    return {"answers": [{"number": i, "answer": text, "legible": True, "confidence": confidence, "note": ""}
                        for i, text in enumerate(texts, 1)]}


def evaluation(**verdicts):
    """evaluation(q7=["met", "partial"]) — вердикты по критериям вопроса 7."""
    return {"evaluations": [{"number": int(key[1:]), "confidence": 0.9, "criteria": [
        {"index": i, "verdict": v, "comment": "Пояснение."} for i, v in enumerate(items, 1)]}
        for key, items in verdicts.items()]}
