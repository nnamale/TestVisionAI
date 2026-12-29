"""Создание теста из кода JSON, который преподаватель получил у любой нейросети или написал сам.

Модуль только разбирает код. Сомнительный ключ не угадывается: если правильный
ответ нельзя однозначно найти среди вариантов, вместо теста будет ошибка.
"""
import json
import re

from database.models import (EXTENDED, MULTIPLE, OPTION_LETTERS, SHORT, SINGLE, AnswerOption,
                             Question, Test)
from modules.test_manager import ValidationError, validate_question

MAX_CODE = 300_000              # символов
MAX_QUESTIONS = 100

TYPES = {
    "single": SINGLE, "один": SINGLE, "один правильный ответ": SINGLE,
    "multiple": MULTIPLE, "несколько": MULTIPLE, "несколько правильных ответов": MULTIPLE,
    "short": SHORT, "краткий": SHORT, "краткий текстовый ответ": SHORT,
    "extended": EXTENDED, "развернутый": EXTENDED, "развернутый текстовый ответ": EXTENDED,
}

EXAMPLE = """{
  "title": "Основы Python",
  "subject": "Программирование",
  "questions": [
    {"type": "single", "text": "Какой оператор завершает цикл?", "points": 1,
     "options": ["continue", "pass", "break", "return"], "correct": ["break"]},
    {"type": "multiple", "text": "Какие типы данных изменяемые?", "points": 2,
     "options": ["list", "tuple", "dict", "str"], "correct": ["list", "dict"]},
    {"type": "short", "text": "Каким словом объявляется функция?", "points": 1,
     "answer": ["def"]},
    {"type": "extended", "text": "Для чего нужен блок try / except?", "points": 3,
     "answer": "Блок обрабатывает исключения, поэтому программа не завершается аварийно.",
     "criteria": [{"text": "Названа обработка ошибок", "weight": 2},
                  {"text": "Сказано, что программа продолжает работу", "weight": 1}]}
  ]
}"""

PROMPT = """Составь тест для студентов на русском языке.
Тема: {topic}
Количество вопросов: {count}

Верни только код JSON без пояснений. Формат кода:
{example}

Правила:
1. Используй четыре типа вопросов: single — один правильный вариант, multiple — несколько правильных \
вариантов, short — ответ одним словом или числом, extended — развёрнутый ответ своими словами.
2. Большинство вопросов сделай с вариантами ответа, один или два — extended.
3. В options пиши от 2 до 8 разных вариантов без букв и номеров.
4. В correct повтори текст правильных вариантов точно так же, как в options. Не пиши букву или номер.
5. В answer для short перечисли все допустимые записи ответа.
6. В answer для extended напиши образец правильного ответа, в criteria — за что ставить баллы и вес каждого пункта.
7. Меняй место правильного варианта и проверь, что все правильные ответы действительно верны."""


def build_prompt(topic: str, count: str | int) -> str:
    """Запрос для нейросети: преподаватель вставляет его в любой чат."""
    topic = topic.strip()
    if not topic:
        raise ValidationError("Напишите тему теста.")
    try:
        number = int(str(count).strip())
    except ValueError:
        number = 0
    if not 1 <= number <= MAX_QUESTIONS:
        raise ValidationError(f"Количество вопросов — целое число от 1 до {MAX_QUESTIONS}.")
    return PROMPT.format(topic=topic, count=number, example=EXAMPLE)


def parse_test_code(code: str) -> Test:
    """Превращает код в тест с проверенными вопросами. Ошибка указывает на номер вопроса."""
    data = _load(code)
    if isinstance(data, list):
        data = {"questions": data}
    items = data.get("questions")
    if not isinstance(items, list) or not items:
        raise ValidationError("В коде нет списка вопросов questions.")
    if len(items) > MAX_QUESTIONS:
        raise ValidationError(f"Слишком много вопросов: {len(items)}. Допустимо до {MAX_QUESTIONS}.")
    questions = []
    for number, item in enumerate(items, 1):
        try:
            question = _question(item)
            validate_question(question)
        except ValidationError as exc:
            raise ValidationError(f"Вопрос {number}: {exc}") from exc
        question.position = number
        questions.append(question)
    return Test(_text(data.get("title")), _text(data.get("subject")), _text(data.get("description")),
                questions=questions, question_count=len(questions), max_score=sum(q.points for q in questions))


# ---------- чтение JSON ----------
def _load(code: str):
    if not code.strip():
        raise ValidationError("Вставьте код теста.")
    if len(code) > MAX_CODE:
        raise ValidationError("Код слишком длинный.")
    # Чаты часто добавляют к коду пояснения и рамку ```json — берём только сам код.
    fence = re.search(r"```[a-zA-Z]*\s*\n(?=\s*[\[{])", code)
    start = fence.end() if fence else 0
    if not code[start:].lstrip().startswith(("[", "{")):
        start = code.find("{")
        if start < 0:
            raise ValidationError("Это не код теста: в нём нет фигурных скобок. Скопируйте ответ нейросети целиком.")
    body = code[start:]
    skip = len(body) - len(body.lstrip())
    decoder = json.JSONDecoder(strict=False)
    try:
        return decoder.raw_decode(body, skip)[0]
    except (json.JSONDecodeError, RecursionError):
        pass
    try:
        # Частая ошибка нейросетей — запятая после последнего элемента. Текст в кавычках не меняется.
        fixed = re.sub(r'"(?:\\.|[^"\\])*"|,(?=\s*[}\]])', lambda m: "" if m[0] == "," else m[0], body)
        return decoder.raw_decode(fixed, skip)[0]
    except json.JSONDecodeError as exc:
        line = code[:start].count("\n") + exc.lineno
        if exc.pos >= len(fixed.rstrip()) - 1 or exc.msg.startswith("Unterminated string"):
            raise ValidationError("Код обрывается или в нём не закрыта кавычка. Скопируйте его целиком, "
                                  "до последней скобки.") from exc
        raise ValidationError(f"Ошибка в коде, строка {line}. Проверьте кавычки и запятые или попросите "
                              "нейросеть исправить JSON.") from exc
    except RecursionError as exc:
        raise ValidationError("В коде слишком много вложенных скобок.") from exc


def _text(value) -> str:
    """Строка без служебных символов, которые нельзя напечатать."""
    if value is None or isinstance(value, (list, dict)):
        return ""
    return re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", "", str(value).replace("\r\n", "\n")).strip()


def _list(value) -> list:
    return value if isinstance(value, list) else [] if value is None else [value]


# ---------- вопросы ----------
def _question(item) -> Question:
    if not isinstance(item, dict):
        raise ValidationError("ожидался вопрос в фигурных скобках.")
    options = [_text(o.get("text") if isinstance(o, dict) else o) for o in _list(item.get("options"))]
    kind = _kind(item, options)
    q = Question(kind, _text(item.get("text") or item.get("question")), _points(item.get("points", 1)))
    if kind in (SINGLE, MULTIPLE):
        options = _strip_labels(options)
        if len(set(options)) < len(options):
            raise ValidationError("Есть одинаковые варианты ответа.")
        right = _correct(item, options)
        q.options = [AnswerOption(o, i in right) for i, o in enumerate(options)]
    else:
        answers = [_text(a) for a in _list(item.get("answer", item.get("correct")))]
        q.reference_answer = "\n".join(a for a in answers if a)
    if kind == EXTENDED:
        q.criteria = "\n".join(_criterion(c) for c in _criteria_items(item.get("criteria")))
    return q


def _kind(item: dict, options: list[str]) -> str:
    name = _text(item.get("type")).lower().replace("ё", "е")
    if name:
        if name not in TYPES:
            raise ValidationError(f"Неизвестный тип «{name}». Нужен single, multiple, short или extended.")
        return TYPES[name]
    if options:
        return MULTIPLE if len(_list(item.get("correct"))) > 1 else SINGLE
    return EXTENDED if item.get("criteria") else SHORT


def _points(value) -> float:
    try:
        if isinstance(value, bool):
            raise ValueError
        return float(str(value).strip().replace(",", "."))
    except ValueError:
        raise ValidationError("Балл должен быть числом.") from None


def _strip_labels(options: list[str]) -> list[str]:
    """Убирает «А) », «Б) » из вариантов, если так подписаны все варианты по порядку."""
    for letters in (OPTION_LETTERS, "ABCDEFGH", "12345678"):
        found = [re.match(rf"{re.escape(letter)}\s*[).:]\s+(?=\S)", o, re.I) for letter, o in zip(letters, options)]
        if len(options) > 1 and len(found) == len(options) and all(found):
            return [o[m.end():] for o, m in zip(options, found)]
    return options


def _correct(item: dict, options: list[str]) -> set[int]:
    """Номера правильных вариантов. Сначала ищется текст варианта, затем русская буква."""
    marked = {i for i, o in enumerate(_list(item.get("options"))) if isinstance(o, dict) and o.get("correct") is True}
    values = [_text(v) for v in _list(item.get("correct"))]
    if not values:
        if marked:
            return marked
        raise ValidationError("Не указан правильный ответ correct.")
    right = set()
    for value in values:
        same = [i for i, o in enumerate(options) if o == value]
        same = same or [i for i, o in enumerate(options) if o.casefold() == value.casefold()]
        if not same:
            # Запись «Б» или «А, В». Латинские буквы не принимаются: B может значить и Б, и В.
            letters = [x for x in re.split(r"[\s,;]+", re.sub(r"[).]", " ", value.upper())) if x]
            allowed = OPTION_LETTERS[:len(options)]
            if letters and all(len(x) == 1 and x in allowed for x in letters):
                same = [allowed.index(x) for x in letters]
            else:
                labelled = _strip_labels_one(value)
                same = [i for i, o in enumerate(options) if o == labelled]
        elif len(same) > 1:
            raise ValidationError(f"Правильный ответ «{value}» подходит к нескольким вариантам.")
        if not same:
            raise ValidationError(f"Правильного ответа «{value}» нет среди вариантов. Укажите текст варианта "
                                  "или русскую букву.")
        right.update(same)
    return right


def _strip_labels_one(value: str) -> str:
    """«Б) float» -> «float»."""
    return re.sub(r"^\S\s*[).:]\s+", "", value)


def _criteria_items(value) -> list:
    return value.splitlines() if isinstance(value, str) else _list(value)


def _criterion(value) -> str:
    """Критерий в том виде, в котором его хранит программа: «текст | вес»."""
    if isinstance(value, dict):
        text, weight = _text(value.get("text")), _text(value.get("weight", 1))
        return f"{' '.join(text.split())} | {weight}"
    return " ".join(_text(value).split())
