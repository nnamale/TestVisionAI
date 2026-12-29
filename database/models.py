"""Модели данных: обычные dataclass-ы, в которые превращаются строки таблиц."""
from dataclasses import dataclass, field

# Типы заданий
SINGLE, MULTIPLE, SHORT, EXTENDED = "single", "multiple", "short", "extended"
QUESTION_TYPES = {
    SINGLE: "Один правильный ответ",
    MULTIPLE: "Несколько правильных ответов",
    SHORT: "Краткий текстовый ответ",
    EXTENDED: "Развёрнутый текстовый ответ",
}

# Буквы вариантов ответа (Ё пропущена: на фото её не отличить от Е)
OPTION_LETTERS = "АБВГДЕЖЗ"

# Статусы проверенного ответа
CORRECT, PARTIAL, WRONG, EMPTY, REVIEW = "correct", "partial", "wrong", "empty", "review"
STATUS_TITLES = {
    CORRECT: "Верно",
    PARTIAL: "Частично",
    WRONG: "Неверно",
    EMPTY: "Нет ответа",
    REVIEW: "Ждёт проверки",
}

# Кто выставил балл
BY_KEY, BY_AI, BY_TEACHER, NOT_CHECKED = "key", "ai", "teacher", "none"
METHOD_TITLES = {
    BY_KEY: "Сравнение с ключом",
    BY_AI: "ИИ по критериям",
    BY_TEACHER: "Преподаватель",
    NOT_CHECKED: "Не проверено",
}


@dataclass
class AnswerOption:
    text: str
    is_correct: bool = False
    id: int | None = None


@dataclass
class Question:
    type: str
    text: str
    points: float = 1.0
    options: list[AnswerOption] = field(default_factory=list)
    reference_answer: str = ""      # эталон; для краткого ответа — по варианту в строке
    criteria: str = ""              # критерии, по одному в строке: «текст | вес»
    position: int = 0
    id: int | None = None
    test_id: int | None = None

    @property
    def correct_letters(self) -> list[str]:
        return [OPTION_LETTERS[i] for i, o in enumerate(self.options) if o.is_correct]

    @property
    def accepted_answers(self) -> list[str]:
        """Допустимые варианты краткого ответа."""
        return [line.strip() for line in self.reference_answer.splitlines() if line.strip()]

    def key_text(self) -> str:
        """Правильный ответ в виде, понятном человеку."""
        if self.type in (SINGLE, MULTIPLE):
            return "; ".join(f"{OPTION_LETTERS[i]}) {o.text}"
                             for i, o in enumerate(self.options) if o.is_correct)
        if self.type == SHORT:
            return " / ".join(self.accepted_answers)
        return self.reference_answer.strip()


@dataclass
class Test:
    title: str
    subject: str = ""
    description: str = ""
    id: int | None = None
    created_at: str = ""
    updated_at: str = ""
    questions: list[Question] = field(default_factory=list)
    question_count: int = 0
    max_score: float = 0.0
    works_count: int = 0

    __test__ = False                # чтобы pytest не принял класс за набор тестов


@dataclass
class RecognizedAnswer:
    """Ответ, прочитанный с фотографии (или введённый вручную)."""
    question_id: int
    text: str = ""
    confidence: float = 0.0
    legible: bool = True
    note: str = ""
    edited: bool = False            # преподаватель исправил или ввёл текст
    original: str = ""              # что прочитала нейросеть до исправления


@dataclass
class CheckedAnswer:
    """Результат проверки одного вопроса — строка таблицы submission_answers."""
    question_id: int | None
    position: int
    question_type: str
    question_text: str
    correct_answer: str
    recognized_text: str
    answer_text: str
    max_points: float
    points: float = 0.0
    status: str = WRONG
    method: str = BY_KEY
    explanation: str = ""
    confidence: float = 1.0
    legible: bool = True
    edited: bool = False
    needs_review: bool = False
    id: int | None = None
    submission_id: int | None = None


@dataclass
class ResultSummary:
    total: int
    correct: int
    partial: int
    wrong: int
    review: int
    score: float
    max_score: float
    percent: float
    grade: int
